"""Tests for reminders -- the one thing here that happens without being asked.

The time parser is the piece that earns tests: "6 baje" said at three in the
afternoon and at seven in the evening mean two different days, and getting
that wrong means a reminder that arrives twelve hours late or not at all.
"""

import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["ASSISTANT_DATA"] = tempfile.mkdtemp(prefix="assistant-reminders-test-")

from server.reminders import (Reminders, _just_the_thing, parse_when, spoken)

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


AFTERNOON = datetime(2026, 8, 21, 15, 0)    # a Friday, 3pm
EVENING = datetime(2026, 8, 21, 19, 0)      # the same day, 7pm


def at(text, now=AFTERNOON):
    return datetime.fromtimestamp(parse_when(text, now))


# ---- relative times ----------------------------------------------------
check("minutes", at("10 minute baad") == AFTERNOON + timedelta(minutes=10))
check("short minutes", at("30 min") == AFTERNOON + timedelta(minutes=30))
check("hours", at("2 ghante baad") == AFTERNOON + timedelta(hours=2))
check("english hours", at("3 hours") == AFTERNOON + timedelta(hours=3))


# ---- clock times -------------------------------------------------------
check("a bare hour takes the nearer half of the day",
      at("6 baje") == AFTERNOON.replace(hour=18), str(at("6 baje")))
check("morning is said explicitly",
      at("subah 7 baje") == (AFTERNOON + timedelta(days=1)).replace(hour=7),
      str(at("subah 7 baje")))
check("evening is said explicitly", at("shaam 6 baje") == AFTERNOON.replace(hour=18))
check("tomorrow is honoured",
      at("kal 9 baje") == (AFTERNOON + timedelta(days=1)).replace(hour=9))
check("minutes past the hour survive",
      at("6:30 baje") == AFTERNOON.replace(hour=18, minute=30))

# An hour that has already gone by today belongs to tomorrow.
check("a time already past rolls over to tomorrow",
      at("6 baje", EVENING) == (EVENING + timedelta(days=1)).replace(hour=6),
      str(at("6 baje", EVENING)))

for junk in ["", "kabhi bhi", "99 baje"]:
    try:
        parse_when(junk, AFTERNOON)
        check(f"unreadable time is refused: {junk!r}", False)
    except ValueError:
        check(f"unreadable time is refused: {junk!r}", True)


# ---- the reminder text -------------------------------------------------
for said, when, thing in [
    ("2 minute baad yaad dilana chai peeni hai", "2 minute baad", "chai peeni hai"),
    ("shaam 6 baje yaad dilana mummy ko call karna hai", "shaam 6 baje",
     "mummy ko call karna hai"),
    ("remind me to call the bank", "30 min", "call the bank"),
    # Already clean: nothing to strip, and nothing lost.
    ("chai peeni hai", "10 minute baad", "chai peeni hai"),
]:
    check(f"strips the asking: {said[:32]!r}",
          _just_the_thing(said, when) == thing, _just_the_thing(said, when))


# ---- the list ----------------------------------------------------------
r = Reminders()
first = r.add("chai peeni hai", "10 minute baad")
check("a reminder is set", "yaad dila dunga" in first, first)
check("and says when", "10 minute baad" in first, first)

same = r.add("chai peeni hai", "10 minute baad")
check("the same reminder twice is not set twice", "pehle se set" in same, same)
check("so the list still has one", r.listing().startswith("1 reminder"), r.listing())

r.add("mummy ko call karna hai", "2 ghante baad")
check("a second, different one is set", r.listing().startswith("2 reminders"))

check("cancelling drops it", "Cancel kar diya" in r.cancel("mummy"))
check("and it is gone", r.listing().startswith("1 reminder"))
check("cancelling nothing says so", "koi reminder nahi" in r.cancel("hathi"))

try:
    r.add("", "10 minute baad")
    check("an empty reminder is refused", False)
except ValueError:
    check("an empty reminder is refused", True)


# ---- firing ------------------------------------------------------------
import time as _time
r.add("abhi wala", "1 minute baad")
check("nothing is due yet", r.due(_time.time()) == [])
ready = r.due(_time.time() + 3600)
check("a reminder past its time comes due", len(ready) == 2, str(ready))
check("and is taken off the list", "Koi reminder set nahi" in r.listing())

check("reminders survive a restart", "Koi reminder set nahi" in Reminders().listing())


# ---- how it is read back ------------------------------------------------
check("soon is counted in minutes",
      spoken((AFTERNOON + timedelta(minutes=5)).timestamp(), AFTERNOON) == "5 minute baad")
check("later today names the time",
      spoken((AFTERNOON + timedelta(hours=3)).timestamp(), AFTERNOON).startswith("aaj"))
check("tomorrow says so",
      spoken((AFTERNOON + timedelta(days=1)).timestamp(), AFTERNOON).startswith("kal"))


print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
