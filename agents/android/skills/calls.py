"""Calls: who rang, who was missed, and what to do about it.

One honest limit up front, because the feature is easy to oversell. Android
does not let an app answer a call on the owner's behalf, and Termux:API offers
no way to record one either -- those are platform restrictions, not gaps in
this code. Nobody is going to have their phone picked up for them.

What is actually possible is the part that matters most in practice: knowing
immediately that a call was missed, knowing who it was, and getting a reply
out to them without the owner having to stop what they are doing. The phone
watches its own call log, the server hears about a miss the moment it happens,
and the reply goes out over SMS, which is a road that already exists in
telephony.py.
"""

import time

from . import skill, termux_json


def _log(limit: int = 12) -> list[dict]:
    entries = termux_json("call-log", "-l", str(limit)) or []
    return [e for e in entries if isinstance(e, dict)]


def _when(entry: dict) -> str:
    stamp = str(entry.get("date") or "")
    # termux-call-log gives "2026-08-22 18:14:03"; the clock time is the only
    # part anybody reads out loud.
    return stamp.split(" ")[-1][:5] if " " in stamp else stamp[:16]


def _who(entry: dict) -> str:
    name = str(entry.get("name") or "").strip()
    number = str(entry.get("phone_number") or "").strip()
    if name and name.lower() != "unknown":
        return name
    return number or "unknown number"


@skill("call_log", "Read the phone's recent call history: who called, who was "
                   "missed, who the owner rang.",
       {"count": "how many calls to list, default 8"})
def call_log(count=8) -> str:
    try:
        limit = max(1, min(30, int(count)))
    except (TypeError, ValueError):
        limit = 8
    entries = _log(limit)
    if not entries:
        return "Call log khaali hai."

    lines = []
    for entry in entries:
        kind = str(entry.get("type") or "").upper()
        label = {"MISSED": "missed", "INCOMING": "aayi", "OUTGOING": "ki gayi",
                 "REJECTED": "reject", "BLOCKED": "blocked"}.get(kind, kind.lower())
        duration = entry.get("duration") or ""
        tail = f", {duration}" if duration and label == "aayi" else ""
        lines.append(f"  {_when(entry)}  {_who(entry)} — {label}{tail}")
    return f"Pichli {len(lines)} call:\n" + "\n".join(lines)


@skill("missed_calls", "Who called and did not get through. Use when the owner "
                       "asks whether they missed anything or who has been trying "
                       "to reach them.",
       {"hours": "how far back to look, default 12"})
def missed_calls(hours=12) -> str:
    try:
        window = max(1, min(72, int(hours))) * 3600
    except (TypeError, ValueError):
        window = 12 * 3600

    cutoff = time.time() - window
    missed = []
    for entry in _log(30):
        if str(entry.get("type") or "").upper() != "MISSED":
            continue
        stamp = _epoch(entry)
        if stamp and stamp < cutoff:
            continue
        missed.append(entry)

    if not missed:
        return f"Pichle {window // 3600} ghante mein koi missed call nahi."

    # Three calls from one person is one thing to tell the owner, not three.
    counted: dict[str, list[dict]] = {}
    for entry in missed:
        counted.setdefault(_who(entry), []).append(entry)

    lines = []
    for who, entries in counted.items():
        times = _when(entries[0])
        extra = f" ({len(entries)} baar)" if len(entries) > 1 else ""
        lines.append(f"  {who}{extra} — {times}")
    return f"{len(counted)} logon ki missed call:\n" + "\n".join(lines)


def _epoch(entry: dict) -> float:
    stamp = str(entry.get("date") or "")
    for shape in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return time.mktime(time.strptime(stamp, shape))
        except ValueError:
            continue
    return 0.0


def newest_missed() -> dict | None:
    """The most recent missed call, for the agent's watcher."""
    for entry in _log(5):
        if str(entry.get("type") or "").upper() == "MISSED":
            return {"who": _who(entry), "number": str(entry.get("phone_number") or ""),
                    "at": _epoch(entry), "when": _when(entry)}
    return None
