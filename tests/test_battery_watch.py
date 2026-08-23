"""Tests for the one thing the Mac agent says without being asked.

Getting a low-battery warning right is mostly about getting it wrong quietly:
warn once per threshold, not once a minute; start warning again after the
machine has been charged; and never warn at all on a Mac with no battery.
None of that is visible until it misbehaves in front of the owner, and by
then it is a notification every sixty seconds.
"""

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agents/mac"))

import agent

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


class FakeSocket:
    def __init__(self):
        self.sent = []

    async def send(self, raw):
        self.sent.append(json.loads(raw))

    def levels(self):
        return [m["data"]["level"] for m in self.sent if m.get("name") == "battery_low"]


def run_readings(readings):
    """Drive the watcher through a fixed sequence of battery readings."""
    ws = FakeSocket()
    feed = iter(readings)

    async def no_wait(_seconds):
        return None

    def next_reading():
        try:
            reading = next(feed)
        except StopIteration:
            # Out of readings: end the otherwise-endless watch.
            raise asyncio.CancelledError
        if isinstance(reading, Exception):
            raise reading
        return reading

    original_sleep, original_registry = asyncio.sleep, agent.skills.REGISTRY
    asyncio.sleep = no_wait
    agent.skills.REGISTRY = {**original_registry,
                             "system_stats": {"fn": next_reading}}
    try:
        asyncio.run(_drive(ws))
    finally:
        asyncio.sleep = original_sleep
        agent.skills.REGISTRY = original_registry
    return ws


async def _drive(ws):
    try:
        await agent.watch_battery(ws)
    except asyncio.CancelledError:
        pass


def falling(level, charging=False):
    return {"battery": level, "charging": charging}


# Nothing is said while there is plenty left.
ws = run_readings([falling(90), falling(60), falling(35), falling(25)])
check("a healthy battery is left alone", ws.levels() == [], str(ws.levels()))

# Each threshold is crossed once and warned about once, however many readings
# happen in between.
ws = run_readings([falling(22), falling(19), falling(18), falling(15),
                   falling(11), falling(9), falling(8), falling(4)])
check("each step warns exactly once", ws.levels() == [19, 9, 4], str(ws.levels()))

# Plugging in and unplugging again is a fresh run down.
ws = run_readings([falling(15), falling(15), falling(80, charging=True),
                   falling(15)])
check("charging resets the warnings", ws.levels() == [15, 15], str(ws.levels()))

# A desktop Mac reports no battery at all, and the watcher should stop rather
# than ask again every minute forever.
ws = run_readings([{"battery": None, "charging": False},
                   falling(5), falling(5)])
check("no battery means nothing to watch", ws.levels() == [], str(ws.levels()))

# A reading that throws must not kill the loop -- pmset does go missing.
ws = run_readings([RuntimeError("pmset went away"), falling(9)])
check("a failed reading does not stop the watch", ws.levels() == [9], str(ws.levels()))


print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
