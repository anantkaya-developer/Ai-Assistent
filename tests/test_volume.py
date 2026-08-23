"""Tests for the volume knobs, and for not touching them uninvited.

Every case here comes from the same reported bug: the volume kept dropping on
its own. It was two things doing it. set_volume defaulted to 50 whenever the
number went missing -- and speech recognition loses the number often, "volume
increase karo 75%" arriving as "volume increase karo hain maa" -- so a Mac at
75 quietly went to 50. Then complaining about it made it worse, because
"volume baar baar kam ho jata hai" was read as an instruction and the planner
saw "kam" and turned it down again.

The AppleScript is stubbed out: what is being checked is which number gets
decided on, not whether macOS accepts it.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agents/mac"))
sys.path.insert(0, str(ROOT))

from skills import system

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


# ---- stub AppleScript, remembering what it was told ---------------------
sent: list[str] = []
level = {"value": 75}


def fake_osa(script: str) -> str:
    sent.append(script)
    if script.startswith("set volume output volume"):
        level["value"] = int(script.split()[-1])
        return ""
    if "output volume of" in script:
        return str(level["value"])
    return ""


system._osa = fake_osa


def reset(start=75):
    sent.clear()
    level["value"] = start


# ---- a missing number is asked for, never invented ----------------------
reset()
reply = system.set_volume()
check("no number means no change", level["value"] == 75, f"became {level['value']}")
check("and it asks for one", "?" in reply and "75%" in reply, reply)

reset()
system.set_volume("")
check("an empty number changes nothing too", level["value"] == 75)

reset()
reply = system.set_volume("hain maa")
check("a mangled number changes nothing", level["value"] == 75, f"became {level['value']}")
check("and says it did not understand", "samajh nahi aaya" in reply.lower(), reply)


# ---- a number that is there is honoured --------------------------------
reset()
system.set_volume(60)
check("a plain number is set", level["value"] == 60)

reset()
system.set_volume("75%")
check("a spoken percent is set", level["value"] == 75)

reset()
system.set_volume(140)
check("out of range clamps up", level["value"] == 100)
reset()
system.set_volume(-5)
check("out of range clamps down", level["value"] == 0)


# ---- louder and quieter work from where the volume actually is ----------
reset(75)
reply = system.volume_up()
check("up is a step from the real level", level["value"] == 85, f"became {level['value']}")
check("and says where it moved from", "75" in reply and "85" in reply, reply)

reset(75)
system.volume_down()
check("down is a step the other way", level["value"] == 65)

reset(75)
system.volume_down(25)
check("a named step is used", level["value"] == 50)

reset(75)
system.volume_down("bakwaas")
check("an unusable step falls back to ten", level["value"] == 65)

# The keyboard keys are the other thing that moves this. Reading first is what
# keeps a remembered number from undoing them.
reset(30)
system.volume_up()
check("it reads before it writes", level["value"] == 40, f"became {level['value']}")

reset(95)
system.volume_up()
check("up cannot go past 100", level["value"] == 100)
reset(5)
system.volume_down()
check("down cannot go below 0", level["value"] == 0)

reset(100)
reply = system.volume_up()
check("nothing to do is said plainly", "already" in reply.lower(), reply)


# ---- all three are advertised to the server -----------------------------
import skills as registry
registry.load_all()
names = {s["name"] for s in registry.specs()}
for name in ("set_volume", "volume_up", "volume_down"):
    check(f"{name} is advertised", name in names)


# ---- the number the owner said decides, not the skill the model liked ---

import importlib
main_src_for_routing = (ROOT / "server/main.py").read_text()
start = main_src_for_routing.index("_LEVEL_MARKED = re.compile")
end = main_src_for_routing.index("def _locate(")
routing: dict = {}
exec(main_src_for_routing[start:end],
     {"re": re, "log": type("L", (), {"info": staticmethod(lambda *a: None)})()},
     routing)
honour = routing["_honour_said_level"]


def routed(said, picked, args=None):
    plan = {"skill": picked, "args": dict(args or {})}
    honour(said, plan)
    return plan["skill"], plan["args"]


# The one that started it: the planner picked a step for an exact level.
check("'volume 10% karo' is a level, not a step",
      routed("Volume 10% karo", "volume_down", {"by": 10}) == ("set_volume", {"level": 10}),
      routed("Volume 10% karo", "volume_down", {"by": 10}))
check("'volume 80 pe kar do' is a level",
      routed("volume 80 pe kar do", "volume_up") == ("set_volume", {"level": 80}))
check("a bare number is a level",
      routed("volume 75 karo", "volume_up") == ("set_volume", {"level": 75}))
check("'volume 10 kam karo' is a step",
      routed("volume 10 kam karo", "set_volume", {"level": 10}) == ("volume_down", {"by": 10}),
      routed("volume 10 kam karo", "set_volume", {"level": 10}))
check("'awaaz badhao' stays a step",
      routed("awaaz badhao", "volume_up") == ("volume_up", {}))
check("'thoda kam karo' goes down even if the model said up",
      routed("thoda kam karo", "volume_up") == ("volume_down", {}))
check("'volume tez karo 80 pe' is still a level",
      routed("volume tez karo 80 pe", "volume_up") == ("set_volume", {"level": 80}))
check("out of range is clamped before it leaves",
      routed("volume 140 karo", "set_volume") == ("set_volume", {"level": 100}))
check("a plan that is not about volume is left alone",
      routed("chrome kholo", "open_app", {"name": "Chrome"}) == ("open_app", {"name": "Chrome"}))
check("mute is not a volume level",
      routed("mute karo", "mute") == ("mute", {}))


# ---- complaining about the volume is not an order to change it ----------
main_src = (ROOT / "server/main.py").read_text()
scope: dict = {}
exec(main_src[main_src.index("_COMPLAINT = re.compile"):
              main_src.index("def _is_complaint")], {"re": re}, scope)
complaint = scope["_COMPLAINT"].search

for said in ["volume baar baar kam ho jata hai",
             "volume kyu kam ho raha hai",
             "maine bola tha volume mat girao",
             "abhi bhi wahi ho raha hai",
             "volume kam nahi hona chahiye"]:
    check(f"complaint: {said!r}", bool(complaint(said)))

# The other half matters more: a real instruction must still get through.
for said in ["volume 75 karo", "volume kam kar do", "awaaz badhao",
             "chrome kholo", "battery kitni hai", "gaana chalao",
             "6 baje yaad dilana kyunki dawai leni hai"]:
    check(f"instruction: {said!r}", not complaint(said))


print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
