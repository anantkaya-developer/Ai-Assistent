"""What the assistant knows about its owner, and what was just said.

Two different kinds of remembering live here, and they are stored apart
because they expire differently.

  Facts    - "mera naam Anant hai", "meri behen Surat mein rehti hai". Said
             once, true for years, and worth putting in front of the model on
             every single turn. Small, hand-sized, and only ever added or
             removed by the owner asking for it.
  History  - the last dozen turns of conversation, so "uska headquarter kahan
             hai" still knows what "uska" was. Worthless after a while but
             essential for a minute, and until now it lived only in RAM: every
             restart -- every time a skill was added -- wiped it.

Both are plain JSON on disk. Neither leaves the machine.
"""

import json
import logging
import re
import time
from typing import Any

from . import config

log = logging.getLogger("memory")

FACTS_FILE = config.DATA_DIR / "memory.json"
HISTORY_FILE = config.DATA_DIR / "history.json"

# Facts ride along in the prompt on every turn, so the ceiling is a latency
# budget as much as a storage one: past this, the owner pays for the reminder
# on every single thing they say.
MAX_FACTS = 40
MAX_FACT_CHARS = 240


def _read(path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("could not read %s: %s -- starting fresh", path.name, exc)
        return default


def _write(path, value: Any) -> None:
    # Written through a temporary file: a crash mid-save leaves the previous
    # memory intact rather than a truncated one that will not parse.
    tmp = path.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
        tmp.replace(path)
        path.chmod(0o600)
    except OSError as exc:
        log.warning("could not save %s: %s", path.name, exc)


# The owner states facts about themselves in the first person -- "mera naam
# Anant hai". Handed to the model unchanged, it repeats the sentence straight
# back: "tera naam Anant hai". Telling an 8B model to flip the pronouns does
# not stick, but flipping them here always does, so the stored fact keeps the
# owner's words and everything downstream sees them addressed to the owner.
_SECOND_PERSON = {
    "mera": "aapka", "meri": "aapki", "mere": "aapke",
    "mujhe": "aapko", "mujhko": "aapko", "mujhse": "aapse", "mujh": "aap",
    "maine": "aapne", "main": "aap", "mai": "aap", "hoon": "hain",
    "my": "your", "mine": "yours", "me": "you", "i": "you",
}


# "Yaad rakho meri behen ka naam Priya hai" is an instruction wrapped round a
# fact. The model hands the whole sentence over, so the wrapper comes off here
# -- otherwise the memory reads back the command every time.
_COMMAND_PREFIXES = (
    "yaad rakho", "yaad rakhna", "yaad rakh lo", "yaad rakhlo", "yaad rakh",
    "note karo", "note kar lo", "remember that", "remember this", "remember",
    "please remember", "ye yaad rakho", "ye note karo",
)


def _strip_command(text: str) -> str:
    lowered = text.lower()
    for prefix in sorted(_COMMAND_PREFIXES, key=len, reverse=True):
        if lowered.startswith(prefix):
            # The longest prefix that matches is the right one, and it settles
            # the question either way. Falling through to a shorter one turned
            # a bare "yaad rakho" into the fact "o".
            return text[len(prefix):].lstrip(" ,:-") or text
    return text


def _addressed_to_owner(text: str) -> str:
    """Rewrite a fact from the owner's words into words spoken back to them."""
    out = []
    for word in text.split():
        # Keep whatever punctuation trails the word, match on the rest.
        core = word.rstrip(",.!?;:")
        tail = word[len(core):]
        swap = _SECOND_PERSON.get(core.lower())
        out.append((swap + tail) if swap else word)
    sentence = " ".join(out)
    return sentence[:1].upper() + sentence[1:] if sentence else sentence


class Facts:
    """The long-lived things the owner has asked to be remembered."""

    def __init__(self):
        self._facts: list[dict] = _read(FACTS_FILE, [])

    def all(self) -> list[dict]:
        return list(self._facts)

    def add(self, text: str) -> str:
        text = _strip_command(" ".join(str(text).split()))[:MAX_FACT_CHARS]
        if not text:
            raise ValueError("kya yaad rakhna hai?")

        # Saying the same thing twice should refresh it, not duplicate it.
        lowered = text.lower()
        for fact in self._facts:
            if fact["text"].lower() == lowered:
                fact["at"] = time.time()
                self._save()
                return f"Ye to pehle se yaad hai: {text}"

        self._facts.append({"text": text, "at": time.time()})
        # Oldest out first. Forty is already more than an 8B model reads
        # carefully, and the newest thing said is the likeliest to matter.
        del self._facts[:-MAX_FACTS]
        self._save()
        return f"Yaad rakh liya: {text}"

    def forget(self, query: str) -> str:
        query = " ".join(str(query).split()).lower()
        if not query:
            raise ValueError("kya bhoolna hai?")

        keep = [f for f in self._facts if query not in f["text"].lower()]
        dropped = len(self._facts) - len(keep)
        if not dropped:
            return f"'{query}' jaisa kuch yaad hi nahi tha."
        self._facts = keep
        self._save()
        return f"Bhool gaya ({dropped} cheez{'' if dropped == 1 else 'ein'})."

    def listing(self) -> str:
        if not self._facts:
            return "Abhi tak kuch yaad nahi rakha. 'Ye yaad rakho ...' bolo."
        lines = "\n".join(f"  {_addressed_to_owner(f['text'])}" for f in self._facts)
        count = len(self._facts)
        noun = "cheez" if count == 1 else "cheezein"
        return f"{count} {noun} yaad {'hai' if count == 1 else 'hain'}:\n{lines}"

    def owner_name(self) -> str:
        """The owner's name, if they ever mentioned it. Empty if not."""
        for fact in reversed(self._facts):
            match = re.search(
                r"\b(?:mera|meri|my)\s+naam\s+(\S+)|\bmy\s+name\s+is\s+(\S+)",
                fact["text"], re.I)
            if match:
                name = (match.group(1) or match.group(2)).strip(" ,.!?")
                # "mera naam kya hai" stored by mistake would give "kya".
                if name.lower() not in ("kya", "what", "hai", "is"):
                    return name.capitalize()
        return ""

    def as_prompt(self) -> str:
        """The block that goes in front of the model on every turn."""
        if not self._facts:
            return ""
        lines = "\n".join(f"- {_addressed_to_owner(f['text'])}" for f in self._facts)
        return ("\n\nWhat you know about the owner, because they told you and "
                "asked you to remember it. Each line is already written the way "
                "you should say it back. Use them when relevant and do not "
                "mention them when they are not:\n" + lines)

    def _save(self) -> None:
        _write(FACTS_FILE, self._facts)


class History:
    """The rolling conversation, kept across restarts.

    A plain list would do while the process is alive. It is written to disk
    because restarting the server is a normal part of using this thing -- the
    launchd agents restart on every code change -- and losing the thread of a
    conversation to that is a bug the owner feels immediately.
    """

    def __init__(self, turns: int):
        self.turns = turns
        stored = _read(HISTORY_FILE, [])
        self._turns: list[dict] = [
            t for t in stored
            if isinstance(t, dict) and t.get("role") and t.get("content")
        ][-turns:]
        if self._turns:
            log.info("picked up %d turns of conversation", len(self._turns))

    def add(self, role: str, content: str) -> None:
        self._turns.append({"role": role, "content": content})
        del self._turns[:-self.turns]
        _write(HISTORY_FILE, self._turns)

    def recent(self) -> list[dict]:
        return list(self._turns)

    def clear(self) -> str:
        self._turns.clear()
        _write(HISTORY_FILE, self._turns)
        return "Baat-cheet bhula di. Naye sire se shuru."
