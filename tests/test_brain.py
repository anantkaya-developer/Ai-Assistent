"""Tests for the planning layer, without needing a model.

The fabrication guard is the piece worth pinning down: it exists because the
model intermittently answers device questions out of its own head, and a
regression here would put confident wrong numbers back in front of the owner.
"""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.brain import Brain, _describe, _extract_json

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


# ---- the fact detector ------------------------------------------------
for reply, is_fact in [
    ("Battery 85% hai aur charging me hai.", True),
    ("Downloads mein 24 files hain.", True),
    ("Volume 30 set hai.", True),
    ("Kis device ki battery chahiye?", False),
    ("Kaunsi file delete karni hai?", False),
    ("Ye main nahi kar sakta.", False),
]:
    check(f"fact detector: {reply[:32]!r}", Brain._asserts_a_fact(reply) == is_fact)


# ---- the retry path ---------------------------------------------------
class FakeBrain(Brain):
    """A Brain whose model answers from a scripted list."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.asked = []

    async def _ask(self, message, catalog, history=None, correction=None,
                   facts=""):
        self.asked.append(correction)
        return self.answers.pop(0)


def plan_of(reply, skill=""):
    return {"reply": reply, "skill": skill, "device_id": "d", "args": {}}


# A clean answer must pass through untouched, with no second call.
b = FakeBrain([plan_of("Chal raha hai", skill="play_music")])
out = asyncio.run(b.plan("gaana chalao", []))
check("a skill plan is returned as-is", out["skill"] == "play_music")
check("a good plan costs one model call", len(b.asked) == 1)

# A fabricated fact must be re-asked with a correction, and the retry accepted.
b = FakeBrain([plan_of("Battery 85% hai"), plan_of("ok", skill="battery")])
out = asyncio.run(b.plan("battery kitni hai", []))
check("a fabricated fact triggers a retry", len(b.asked) == 2)
check("the retry carries a correction", b.asked[1] is not None and "invented" in b.asked[1])
check("the corrected plan is used", out["skill"] == "battery")

# Fabricating twice must not reach the owner.
b = FakeBrain([plan_of("Battery 85% hai"), plan_of("Battery 90% hai")])
out = asyncio.run(b.plan("battery kitni hai", []))
check("fabricating twice is refused", not Brain._asserts_a_fact(out["reply"]), out["reply"])
check("the refusal runs no skill", out["skill"] == "")

# A harmless question must not be mistaken for a fact.
b = FakeBrain([plan_of("Kis device ki battery chahiye?")])
out = asyncio.run(b.plan("battery", []))
check("a clarifying question is not retried", len(b.asked) == 1)


# ---- catalog rendering ------------------------------------------------
catalog = [
    {"name": "battery", "description": "mac battery", "args": {}, "dangerous": False,
     "device_id": "mac-1", "device_name": "Mac"},
    {"name": "battery", "description": "phone battery", "args": {}, "dangerous": False,
     "device_id": "and-1", "device_name": "Phone"},
    {"name": "call", "description": "call someone", "args": {"who": "name"},
     "dangerous": True, "device_id": "and-1", "device_name": "Phone"},
]
rendered = _describe(catalog)
check("catalog groups by device", rendered.count("DEVICE") == 2, rendered)
check("catalog shows each device id", "mac-1" in rendered and "and-1" in rendered)
check("catalog flags dangerous skills", "needs the owner to confirm" in rendered)
check("empty catalog is stated plainly", "no devices connected" in _describe([]))


# ---- response parsing -------------------------------------------------
check("plain json parses", _extract_json('{"skill":"a"}')["skill"] == "a")
check("thinking tags are stripped",
      _extract_json('<think>hmm</think>{"skill":"b"}')["skill"] == "b")
check("json wrapped in prose is recovered",
      _extract_json('Sure! {"skill":"c"} hope that helps')["skill"] == "c")
check("garbage returns None", _extract_json("no json here") is None)


# ---- a number on the owner's machine is never answered from memory ------
#
# This one cost the owner an afternoon. "volume kitna hai" was classified as a
# question, went to the chat model, and came back "50%" while the volume was
# 90; asked again it said 40. Nothing had touched the volume -- but from the
# outside it looked exactly like the assistant resetting it every few minutes,
# including after the owner set it by hand in System Settings.
from server.main import _asks_for_a_reading, _is_complaint

for text in ("volume kitna hai", "battery kitni hai", "brightness kitni hai",
             "kitni storage bachi hai", "wifi ka naam kya hai",
             "memory kitni use ho rahi hai", "screen pe kya hai"):
    check(f"{text!r} needs a reading", _asks_for_a_reading(text))

for text in ("mera naam kya hai", "aaj ka mausam kaisa hai",
             "python mein decorator kya hota hai",
             "duniya ka sabse ameer aadmi kaun hai"):
    check(f"{text!r} does not", not _asks_for_a_reading(text))

# A complaint names a reading and is still a complaint: going and reading the
# volume is not an answer to "why does it keep going down".
grumble = "volume baar baar kam kyu ho jata hai"
check("a complaint about a reading is still a complaint", _is_complaint(grumble))

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
