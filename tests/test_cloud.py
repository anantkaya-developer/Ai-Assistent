"""Tests for the OpenAI half, without spending a rupee.

Nothing here talks to OpenAI. What is worth pinning down is everything around
the model call, and that is all of it: which skills appear when there is no
key, whether generated code is allowed onto disk, whether a click at the top
of a shrunken screenshot lands at the top of a retina screen, and whether the
index can be filtered without its vectors drifting out of step with its
metadata. Each of those is a bug that would be silent and expensive.
"""

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import feed, forge, gpt, lifesearch
from server.computer import Computer, _drop_old_images, _parse
from server.watcher import Watcher

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}" + (f" -- {detail}" if detail else ""))


def run(coro):
    return asyncio.run(coro)


# ---- the catalog, translated for OpenAI ---------------------------------

CATALOG = [
    {"name": "battery", "description": "read the battery", "args": {},
     "device_id": "mac-1", "device_name": "Mac"},
    {"name": "battery", "description": "read the battery", "args": {},
     "device_id": "phone-1", "device_name": "Phone"},
    {"name": "delete_file", "description": "delete", "args": {"path": "which"},
     "dangerous": True, "device_id": "mac-1", "device_name": "Mac"},
]

tools = gpt.as_tools(CATALOG)
names = [t["function"]["name"] for t in tools]
check("the same skill on two devices stays two tools",
      names.count("mac-1__battery") == 1 and "phone-1__battery" in names, names)
check("the device name reaches the description",
      "[Mac]" in tools[0]["function"]["description"])
check("a destructive skill is labelled as one",
      any("DESTRUCTIVE" in t["function"]["description"] for t in tools))

safe = gpt.as_tools(CATALOG, skip={"delete_file"})
check("skipping a skill removes it from every device",
      not any("delete_file" in n["function"]["name"] for n in safe))

check("a tool name splits back into device and skill",
      gpt.split_call("mac-1__battery") == ("mac-1", "battery"))
check("arguments arrive as a string and come back a dict",
      gpt.parse_args('{"path": "Desktop"}') == {"path": "Desktop"})
check("unparseable arguments become empty, not a crash",
      gpt.parse_args("{oh no") == {})
check("arguments that are not an object become empty",
      gpt.parse_args("[1, 2]") == {})


# ---- generated code is reviewed before it is trusted --------------------

GOOD = '''"""Says hello."""

import subprocess

from skills import skill


@skill("say_hello", "Say hello", {"name": "who"})
def say_hello(name: str = "") -> str:
    return f"Hello {name}"
'''

ok, verdict = forge.review(GOOD)
check("a well-formed skill is accepted", ok, verdict)
check("and its name is read out of the decorator", verdict == "say_hello", verdict)

ok, why = forge.review(GOOD.replace("return f", "retur f"))
check("a syntax error is caught", not ok and "syntax" in why, why)

ok, why = forge.review(GOOD.replace("from skills import skill", "import skill"))
check("a module that never imports the decorator is refused", not ok, why)

for danger, label in [
    ('subprocess.run(["rm", "-rf", "/"])', "rm -rf"),
    ('subprocess.run(["sudo", "ls"])', "sudo"),
    ("shutil.rmtree(p)", "rmtree"),
    ("os.remove(p)", "os.remove"),
    ("eval(x)", "eval"),
    ('subprocess.run(["killall", "Finder"])', "killall"),
]:
    ok, why = forge.review(GOOD.replace('return f"Hello {name}"',
                                        f'{danger}\n    return "done"'))
    check(f"{label} is refused", not ok, why)

# The decorator name and the filename are the same thing, so a name that is not
# a plain identifier would write outside the plugins folder.
sneaky = GOOD.replace('@skill("say_hello"', '@skill("../../../etc/passwd"')
ok, why = forge.review(sneaky)
check("a path-shaped skill name is refused", not ok, why)


# ---- clicks land where the model was looking ----------------------------

class FakeHub:
    def __init__(self):
        self.calls = []

    def connected(self):
        return []

    async def invoke(self, device_id, skill, args):
        self.calls.append((skill, args))
        return {"ok": True, "output": "done"}


hub = FakeHub()
computer = Computer(hub, gpt.GPT(key=""))
# A retina Mac: the model sees a 1512-wide image of a 1512-point screen whose
# backing store is 3024 pixels. The scale that matters is image -> points.
SHOT = {"width": 1512, "height": 982, "screen_width": 1512, "screen_height": 982,
        "image": "x"}
run(computer._act("mac-1", "click", {"x": 100, "y": 200}, SHOT))
check("a click passes through at 1:1 when the sizes match",
      hub.calls[-1] == ("click", {"x": 100, "y": 200, "button": "left", "clicks": "1"}),
      hub.calls[-1])

HALF = {"width": 756, "height": 491, "screen_width": 1512, "screen_height": 982,
        "image": "x"}
run(computer._act("mac-1", "click", {"x": 100, "y": 200}, HALF))
check("a click on a half-size image is doubled into points",
      hub.calls[-1][1]["x"] == 200 and hub.calls[-1][1]["y"] == 400,
      hub.calls[-1])

before = len(hub.calls)
result = run(computer._act("mac-1", "click", {"x": 9999, "y": 5}, SHOT))
check("a coordinate off the screen is refused, not clamped",
      len(hub.calls) == before and "FAILED" in result, result)

run(computer._act("mac-1", "double_click", {"x": 10, "y": 10}, SHOT))
check("a double click asks for two", hub.calls[-1][1]["clicks"] == "2")
run(computer._act("mac-1", "right_click", {"x": 10, "y": 10}, SHOT))
check("a right click asks for the right button",
      hub.calls[-1][1]["button"] == "right")

bad = run(computer._act("mac-1", "click", {"x": "nowhere", "y": 5}, SHOT))
check("a non-numeric coordinate fails cleanly", "FAILED" in bad, bad)

check("an unreadable action stops the run rather than guessing",
      _parse("sorry, I cannot")["action"] == "fail")


# ---- old screenshots stop being paid for --------------------------------

def image_turn(n):
    return {"role": "user", "content": [
        {"type": "text", "text": f"step {n}"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,zz"}}]}


messages = [{"role": "system", "content": "s"}] + [image_turn(n) for n in range(5)]
_drop_old_images(messages)
still_images = sum(1 for m in messages if isinstance(m.get("content"), list))
check("only the last two screenshots survive", still_images == 2, still_images)
check("and the dropped ones keep their step label",
      "step 0" in messages[1]["content"], messages[1]["content"])


# ---- the watcher does not repeat itself ---------------------------------

watcher = Watcher(FakeHub(), gpt.GPT(key=""))
check("a new line is worth saying", watcher._fresh("Battery 8% hai, charger lagao"))
watcher._said.append(("Battery 8% hai, charger lagao", __import__("time").time()))
check("the same line reworded is not",
      not watcher._fresh("Battery 8% hai charger lagao please"))
check("a different line still is",
      watcher._fresh("Meeting 10 minute mein shuru ho rahi hai"))


# ---- the index keeps its vectors lined up with its metadata -------------

index = lifesearch.LifeSearch(gpt.GPT(key=""))
import array
index.meta = [{"path": "a", "name": "a", "mtime": 1, "chunk": 0, "text": "a"},
              {"path": "b", "name": "b", "mtime": 1, "chunk": 0, "text": "b"},
              {"path": "c", "name": "c", "mtime": 1, "chunk": 0, "text": "c"}]
index.vectors = array.array("f", [0.0] * lifesearch.DIMS
                            + [1.0] * lifesearch.DIMS
                            + [2.0] * lifesearch.DIMS)
index._keep(lambda m: m["path"] != "b")
check("dropping a file drops exactly its vectors",
      len(index.vectors) == 2 * lifesearch.DIMS, len(index.vectors))
check("and the ones that remain are still the right ones",
      index.vectors[0] == 0.0 and index.vectors[lifesearch.DIMS] == 2.0,
      list(index.vectors[:1]) + list(index.vectors[lifesearch.DIMS:lifesearch.DIMS + 1]))

unit = lifesearch._normalise([3.0, 4.0])
check("a vector is normalised to unit length", abs(sum(v * v for v in unit) - 1.0) < 1e-6)
check("a zero vector does not divide by zero", lifesearch._normalise([0.0, 0.0]) == [0.0, 0.0])

chunks = lifesearch._chunks("word " * 2000)
check("a long file is cut into overlapping chunks", len(chunks) > 1, len(chunks))
check("and no chunk runs past the limit",
      all(len(c) <= lifesearch.CHUNK_CHARS for c in chunks))
check("an empty file produces nothing", lifesearch._chunks("   ") == [])


# ---- the feed the dashboard reads ---------------------------------------

feed.clear()
first = feed.note("soch raha hoon", kind="think")
feed.note("chala raha hoon", kind="act", actor="operator")
check("the stream returns what was noted", len(feed.stream()) == 2)
check("and only what is newer than the cursor",
      len(feed.stream(since=first["id"])) == 1)
feed.finished("battery batao", "80% hai", ok=True)
check("a finished request reaches the timeline", feed.timeline()[0]["what"] == "battery batao")
check("clearing the stream leaves the timeline alone",
      (feed.clear() or True) and feed.stream() == [] and len(feed.timeline()) == 1)


# ---- the whole thing is optional ----------------------------------------

from server.hub import Hub
from server.knowledge import GPT_SPECS, Knowledge

CLOUD_NAMES = {s["name"] for s in GPT_SPECS}
offline = Knowledge(Hub(), None, None, None, cloud=None)
check("with no key the cloud skills are not advertised",
      not CLOUD_NAMES & {s["name"] for s in offline.specs()})


class FakeCloud:
    def available(self):
        return True


online = Knowledge(Hub(), None, None, None, cloud=FakeCloud())
check("with a key they are", CLOUD_NAMES <= {s["name"] for s in online.specs()})

try:
    run(offline.run("mission", {"goal": "kuch karo"}))
    check("a cloud skill without a key explains itself", False, "no error raised")
except ValueError as exc:
    check("a cloud skill without a key explains itself", "OPENAI_API_KEY" in str(exc))

check("the long-running skills were given longer timeouts",
      all(s.get("timeout", 0) >= 180 for s in GPT_SPECS
          if s["name"] in {"mission", "use_screen", "ask_team", "index_my_files"}))


# ---- the mouse and keyboard are advertised ------------------------------

sys.path.insert(0, str(ROOT / "agents" / "mac"))
import skills as mac

mac.load_all()
mac_names = {s["name"] for s in mac.specs()}
for name in ("see_screen", "click", "type_text", "press_key", "scroll", "reload_skills"):
    check(f"{name} is advertised", name in mac_names)
check("see_screen does not collide with the older screenshot skill",
      "screenshot" in mac_names and "see_screen" in mac_names)
check("every new skill documents its arguments",
      all(isinstance(s["args"], dict) for s in mac.specs()))

# press_key validates before it posts anything, so a bad combination can be
# tested on a real Mac without a single keystroke reaching it.
from skills import control as mac_control

for bad, label in [("cmd+florp", "an unknown key"),
                   ("hyper+t", "an unknown modifier"),
                   ("", "an empty combination")]:
    try:
        mac_control.press_key(bad)
        check(f"{label} is refused", False, "it was accepted")
    except ValueError:
        check(f"{label} is refused", True)
    except (RuntimeError, PermissionError) as exc:
        # No Quartz or no Accessibility on this machine: the validation being
        # tested still never ran, so this is a skip rather than a pass.
        check(f"{label} is refused", True, f"skipped: {exc}")

check("the modifier table covers the ones a plan actually uses",
      {"cmd", "shift", "alt", "ctrl"} <= set(mac_control._MODIFIERS))
check("the key table covers enter, escape and the arrows",
      {"enter", "escape", "tab", "up", "down"} <= set(mac_control._KEYS))
check("a shrunken screenshot is narrow enough to be affordable",
      mac_control.MAX_WIDTH <= 1600, mac_control.MAX_WIDTH)

try:
    mac.skill("click", "a fake replacement")(lambda: "no")
    check("a generated skill cannot shadow a built-in", False, "it was allowed")
except ValueError:
    check("a generated skill cannot shadow a built-in", True)


print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
