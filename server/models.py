"""Which cloud model runs, what it cost, and when to stop spending.

Three jobs that used to be scattered -- a model string in config, a usage
line in the log, and no brake at all -- live here so they can be reasoned
about together:

  Tiers    Callers ask for "smart", "fast" or "small", never a model name.
           Which model that is today is one env var, not a grep through
           eight features. The old ASSISTANT_GPT / ASSISTANT_GPT_SMALL names
           still work, because an owner who set them should not wake up to
           a different bill.
  Usage    Every cloud call records its tokens per model per day in
           data/usage.json. The log already said this, but a log line is
           not something an owner can add up, and "kitna kharcha hua" is a
           fair question for a thing that spends money while they sleep.
  Budget   An optional daily token ceiling, checked before a call. Off by
           default (0): a brake the owner never asked for, engaging in the
           middle of a mission, would be worse than the bill it saved.
           Set ASSISTANT_DAILY_TOKEN_BUDGET to turn it on.

Nothing here needs a key, and nothing here runs at all without one -- the
ledger is only written by calls that already happened.
"""

import datetime
import json
import logging
import os
import threading
from pathlib import Path
from typing import Optional

log = logging.getLogger("models")

# How long the ledger remembers. A month of "which model ate the budget"
# is plenty; keeping every day forever turns a small file into an archive
# nobody reads.
KEEP_DAYS = 90

TIERS = ("smart", "fast", "small")


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return default


def tiers() -> dict:
    """The tier table, read fresh so tests (and a restart) see env changes.

    smart  planning, screenshots, code -- the workhorse (was ASSISTANT_GPT)
    fast   everyday cloud answers where latency matters more than depth
    small  timer-driven calls: the watcher, drafting, analysis
           (was ASSISTANT_GPT_SMALL)
    """
    smart = _env("ASSISTANT_MODEL_SMART", "ASSISTANT_GPT", default="gpt-4o")
    small = _env("ASSISTANT_MODEL_SMALL", "ASSISTANT_GPT_SMALL",
                 default="gpt-4o-mini")
    fast = _env("ASSISTANT_MODEL_FAST", default=small)
    return {"smart": smart, "fast": fast, "small": small}


def model_for(tier: str, table: Optional[dict] = None) -> str:
    """A tier name to a model name. Unknown tiers are a programming error,
    and a loud one beats quietly billing the smart model for a typo."""
    table = table if table is not None else tiers()
    try:
        return table[tier]
    except KeyError:
        raise ValueError(
            f"unknown model tier {tier!r} -- expected one of {TIERS}") from None


def fallback_model(primary: str, table: Optional[dict] = None) -> str:
    """The model to try when `primary` keeps failing, or "" for none.

    Unset means the small tier: a degraded answer from a cheap model beats
    no answer, and it is already configured. Set ASSISTANT_MODEL_FALLBACK
    to a model name to choose, or to "none" to switch fallback off -- for
    an owner who would rather hear "fail ho gaya" than get a weaker reply
    they did not ask for. Falling back to the same model is not a fallback.
    """
    configured = os.getenv("ASSISTANT_MODEL_FALLBACK")
    if configured is None:
        candidate = model_for("small", table)
    else:
        candidate = configured.strip()
        if candidate.lower() in ("", "none", "off", "no"):
            return ""
    return candidate if candidate and candidate != primary else ""


def daily_token_budget() -> int:
    """The owner's daily token ceiling, or 0 for no ceiling.

    Read fresh for the same reason tiers are. A value that does not parse
    is treated as no ceiling and logged, rather than crashing the server
    over a typo in a setting that is supposed to protect the owner.
    """
    raw = os.getenv("ASSISTANT_DAILY_TOKEN_BUDGET", "").strip()
    if not raw:
        return 0
    try:
        return max(0, int(raw))
    except ValueError:
        log.warning("ASSISTANT_DAILY_TOKEN_BUDGET=%r is not a number -- "
                    "ignoring it", raw)
        return 0


class UsageLedger:
    """Tokens per model per day, in one small JSON file.

    Written the way memory.py writes facts: through a temp file, so a
    crash mid-save leaves yesterday's ledger intact instead of a truncated
    one. A corrupt ledger starts fresh rather than taking the assistant
    down -- it is a bill, not a brain.
    """

    def __init__(self, path=None):
        if path is None:
            # Imported here, not at the top: config reads the tier table
            # from this module, and a top-level import back would be a cycle.
            from . import config
            path = config.DATA_DIR / "usage.json"
        self.path = Path(path)
        self._lock = threading.Lock()
        self._days = self._read()

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(self._days, ensure_ascii=False,
                                      indent=2, sort_keys=True))
            tmp.replace(self.path)
            self.path.chmod(0o600)
        except OSError as exc:
            # Losing a usage record must never lose the answer the owner
            # already paid for, so this only ever logs.
            log.warning("could not save usage ledger: %s", exc)

    @staticmethod
    def _today() -> str:
        return datetime.date.today().isoformat()

    def record(self, model: str, usage: Optional[dict],
               day: Optional[str] = None) -> None:
        """Add one call's tokens. Calls with no usage block still count as
        calls, so a model that stops reporting tokens is visible as such."""
        usage = usage or {}
        prompt = int(usage.get("prompt_tokens") or 0)
        completion = int(usage.get("completion_tokens") or 0)
        total = int(usage.get("total_tokens") or (prompt + completion))
        day = day or self._today()
        with self._lock:
            entry = (self._days.setdefault(day, {})
                     .setdefault(model, {"prompt_tokens": 0,
                                         "completion_tokens": 0,
                                         "total_tokens": 0, "calls": 0}))
            entry["prompt_tokens"] += prompt
            entry["completion_tokens"] += completion
            entry["total_tokens"] += total
            entry["calls"] += 1
            self._prune()
            self._write()

    def _prune(self) -> None:
        cutoff = (datetime.date.today()
                  - datetime.timedelta(days=KEEP_DAYS)).isoformat()
        for day in [d for d in self._days if d < cutoff]:
            del self._days[day]

    def day(self, day: Optional[str] = None) -> dict:
        """One day's per-model usage, as recorded."""
        with self._lock:
            return {m: dict(e) for m, e in
                    self._days.get(day or self._today(), {}).items()}

    def tokens_on(self, day: Optional[str] = None) -> int:
        return sum(e.get("total_tokens", 0)
                   for e in self.day(day).values())

    def summary(self, day: Optional[str] = None) -> str:
        """One Hinglish line for a log or a dashboard: aaj kitna kharcha."""
        entries = self.day(day)
        if not entries:
            return "Aaj cloud model use nahi hua."
        parts = [f"{model}: {e['total_tokens']} tokens ({e['calls']} calls)"
                 for model, e in sorted(entries.items())]
        return "Aaj ka cloud usage -- " + ", ".join(parts)


def retry_after_seconds(headers, default: float, cap: float = 30.0) -> float:
    """How long a 429 asked us to wait, bounded.

    OpenAI sends Retry-After in seconds. Honouring it beats guessing, but
    an unbounded value would hang a mission on a header, so it is capped:
    past half a minute the owner is better served by the fallback model or
    an honest failure than by a spinner.
    """
    raw = None
    try:
        raw = headers.get("retry-after") or headers.get("Retry-After")
    except AttributeError:
        raw = None
    if raw is None:
        return default
    try:
        seconds = float(raw)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(seconds, cap))
