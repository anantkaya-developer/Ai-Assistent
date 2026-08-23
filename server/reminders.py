"""Things the owner asked to be told later.

Everything else in this assistant happens because the owner just spoke. A
reminder is the one thing that has to happen because a clock said so, which
makes it the first piece that talks without being talked to.

Times arrive as the owner said them -- "10 minute baad", "shaam 6 baje", "kal
subah 8 baje" -- and are turned into a timestamp here rather than by the model.
An 8B model does not reliably know what time it is, and telling it costs a
changed prompt on every single turn; a parser is both cheaper and exact.
"""

import json
import logging
import re
import time
from datetime import datetime, timedelta

from . import config

log = logging.getLogger("reminders")

FILE = config.DATA_DIR / "reminders.json"

# Words that pin a bare hour to half the day. "6 baje" alone is ambiguous and
# is resolved by the clock instead -- see _at_hour.
MORNING = ("subah", "savere", "morning", "am")
EVENING = ("shaam", "sham", "raat", "evening", "night", "pm", "dopahar", "afternoon")
TOMORROW = ("kal", "tomorrow", "agle din")

# The trailing "s" is not optional decoration: without it "3 hours" fails to
# match here, falls through to the clock parser, and is silently read as three
# o'clock -- a reminder twelve hours off with nothing to show anything went
# wrong. Longest alternatives first so "min" cannot swallow "minute".
_IN = re.compile(r"(\d+)\s*(minutes|minute|minut|mins|min|ghante|ghanta|"
                 r"hours|hour|hrs|hr|h|m)\b", re.I)
_AT = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(?:baje|bje|bajey|o'?clock|:00)?", re.I)
_HOURS = ("ghante", "ghanta", "hours", "hour", "hrs", "hr", "h")


def _at_hour(hour: int, minute: int, text: str, now: datetime) -> datetime:
    """Turn a spoken hour into the next time that hour actually occurs."""
    low = text.lower()
    if hour < 12 and any(w in low for w in EVENING):
        hour += 12
    elif hour == 12 and any(w in low for w in MORNING):
        hour = 0

    when = now.replace(hour=hour % 24, minute=minute, second=0, microsecond=0)
    if any(w in low for w in TOMORROW):
        return when + timedelta(days=1)
    if when <= now:
        # "6 baje" said at seven in the evening means six tomorrow morning --
        # unless it was the afternoon, in which case they meant this evening.
        if hour < 12 and not any(w in low for w in MORNING + EVENING):
            evening = when + timedelta(hours=12)
            if evening > now:
                return evening
        return when + timedelta(days=1)
    return when


def parse_when(text: str, now: datetime | None = None) -> float:
    """Seconds-since-epoch for a spoken time. Raises if it cannot be read."""
    now = now or datetime.now()
    text = str(text).strip()
    if not text:
        raise ValueError("kab yaad dilau?")

    relative = _IN.search(text)
    if relative:
        amount = int(relative.group(1))
        unit = relative.group(2).lower()
        delta = (timedelta(hours=amount) if unit in _HOURS
                 else timedelta(minutes=amount))
        if delta <= timedelta(0):
            raise ValueError("wo to abhi hai")
        return (now + delta).timestamp()

    absolute = _AT.search(text)
    if absolute and absolute.group(1):
        hour = int(absolute.group(1))
        minute = int(absolute.group(2) or 0)
        if hour > 23 or minute > 59:
            raise ValueError(f"'{text}' samajh nahi aaya")
        return _at_hour(hour, minute, text, now).timestamp()

    raise ValueError(f"'{text}' se time samajh nahi aaya. "
                     "'10 minute baad' ya 'shaam 6 baje' bolo.")


def spoken(at: float, now: datetime | None = None) -> str:
    """How far away a reminder is, in words the owner would use."""
    now = now or datetime.now()
    when = datetime.fromtimestamp(at)
    minutes = round((when - now).total_seconds() / 60)
    if minutes < 1:
        return "abhi"
    if minutes < 60:
        return f"{minutes} minute baad"
    if when.date() == now.date():
        return f"aaj {when.strftime('%I:%M %p').lstrip('0')}"
    if when.date() == (now + timedelta(days=1)).date():
        return f"kal {when.strftime('%I:%M %p').lstrip('0')}"
    return when.strftime("%d %b, %I:%M %p")


# The planner hands over whatever the owner said, time phrase and all, so
# "2 minute baad yaad dilana chai peeni hai" arrives as the thing to be
# reminded about. Read back at the appointed minute that becomes "yaad dila
# raha hoon: 2 minute baad yaad dilana chai peeni hai", which is nonsense.
_FILLER = re.compile(
    r"\b(yaad\s+dila\s*(?:dena|do|dijiye|deejiye)?|yaad\s+dilana|yaad\s+dilaana|"
    r"yaad\s+karana|remind\s+me(?:\s+to)?|reminder\s+(?:set\s+)?(?:karo|kar\s+do)|"
    r"mujhe|ki|please)\b", re.I)


def _just_the_thing(what: str, when: str) -> str:
    """Strip the time phrase and the asking-words off the reminder itself."""
    text = what
    if when and when.lower() in text.lower():
        start = text.lower().index(when.lower())
        text = text[:start] + text[start + len(when):]
    text = _FILLER.sub(" ", text)
    # Whatever the time expression matched inside the sentence goes too --
    # "2 minute baad" is not part of "chai peeni hai".
    text = _IN.sub(" ", text)
    text = re.sub(r"\b(baad|me|mein|par|pe|baje|bje|subah|shaam|raat|kal)\b", " ", text, flags=re.I)
    text = " ".join(text.split()).strip(" ,.-")
    return text or what


class Reminders:
    """The pending list, on disk so a restart does not drop them."""

    def __init__(self):
        self._items: list[dict] = []
        try:
            stored = json.loads(FILE.read_text()) if FILE.exists() else []
            self._items = [r for r in stored
                           if isinstance(r, dict) and r.get("what") and r.get("at")]
        except (json.JSONDecodeError, OSError) as exc:
            log.warning("could not read reminders: %s -- starting empty", exc)
        if self._items:
            log.info("picked up %d pending reminder(s)", len(self._items))

    def add(self, what: str, when: str) -> str:
        what = " ".join(str(what).split())
        if not what:
            raise ValueError("kya yaad dilau?")
        at = parse_when(when)
        what = _just_the_thing(what, str(when))
        # The splitter occasionally cuts one instruction in two and both
        # halves become the same reminder, so the owner would be told twice.
        for existing in self._items:
            if existing["what"].lower() == what.lower() and abs(existing["at"] - at) < 60:
                return f"Ye pehle se set hai: {spoken(at)} — {what}"

        self._items.append({"what": what, "at": at, "made": time.time()})
        self._items.sort(key=lambda r: r["at"])
        self._save()
        return f"Theek hai, {spoken(at)} yaad dila dunga: {what}"

    def listing(self) -> str:
        if not self._items:
            return "Koi reminder set nahi hai."
        lines = "\n".join(f"  {spoken(r['at'])} — {r['what']}" for r in self._items)
        count = len(self._items)
        return f"{count} reminder{'' if count == 1 else 's'}:\n{lines}"

    def cancel(self, about: str) -> str:
        about = " ".join(str(about).split()).lower()
        if not about:
            raise ValueError("kaunsa reminder cancel karu?")
        keep = [r for r in self._items if about not in r["what"].lower()]
        dropped = len(self._items) - len(keep)
        if not dropped:
            return f"'{about}' jaisa koi reminder nahi tha."
        self._items = keep
        self._save()
        return f"Cancel kar diya ({dropped})."

    def due(self, now: float | None = None) -> list[dict]:
        """Everything whose time has come, removed from the list as it goes."""
        now = now if now is not None else time.time()
        ready = [r for r in self._items if r["at"] <= now]
        if ready:
            self._items = [r for r in self._items if r["at"] > now]
            self._save()
        return ready

    def _save(self) -> None:
        tmp = FILE.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self._items, ensure_ascii=False, indent=2))
            tmp.replace(FILE)
            FILE.chmod(0o600)
        except OSError as exc:
            log.warning("could not save reminders: %s", exc)
