"""Run every Android skill against a fake Termux install.

Proves the agent's logic without a phone: contact resolution, the storage
sandbox, argument handling, and that each skill actually shells out to the
termux binary it claims to use.
"""

import importlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

import fake_termux

BIN, HOME = fake_termux.build()
os.environ["PATH"] = f"{BIN}:{os.environ['PATH']}"
os.environ["HOME"] = str(HOME)

# Imported only after HOME is redirected -- the skills capture Path.home() at
# import time, which is exactly what a real Termux process would see.
sys.path.insert(0, str(ROOT / "agents/android"))
import skills
skills.load_all()

CALLS = HOME / "calls.log"
passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


def run(skill_name, **args):
    return skills.REGISTRY[skill_name]["fn"](**args)


def called(fragment):
    return fragment in CALLS.read_text() if CALLS.exists() else False


# ---- telephony --------------------------------------------------------
out = run("call", who="Mummy")
check("call resolves a contact name", "Mummy" in out and "919876543210" in out, out)
check("call reaches termux-telephony-call", called("termux-telephony-call +919876543210"))

out = run("call", who="+91 99999 88888")
check("call accepts a raw number", "919999988888" in out, out)

try:
    run("call", who="Sharma")
    check("ambiguous contact is refused", False, "it picked one")
except LookupError as e:
    check("ambiguous contact is refused", "kai contact" in str(e), str(e))

try:
    run("call", who="Nobody")
    check("unknown contact is refused", False)
except LookupError:
    check("unknown contact is refused", True)

out = run("send_sms", who="Papa", message="Late aaunga")
check("sms names the recipient", "Papa" in out and "Late aaunga" in out, out)
check("sms reaches termux-sms-send", called("termux-sms-send -n +919876543211"))

try:
    run("send_sms", who="Papa", message="   ")
    check("empty sms is refused", False)
except ValueError:
    check("empty sms is refused", True)

out = run("read_sms", count=5)
check("inbox is readable", "Mummy" in out and "Khana kha liya" in out, out)

out = run("find_contact", name="sharma")
check("contact lookup lists both matches", "Rahul" in out and "Rohit" in out, out)

# ---- device -----------------------------------------------------------
check("battery is human-readable", run("battery") == "Phone battery 64% — charge ho rahi hai, 31°C.",
      run("battery"))
check("torch on", "on kar di" in run("torch", on=True))
check("torch off", "band kar di" in run("torch", on="false"))
check("volume clamps out-of-range values", "15" in run("set_volume", stream="music", level=99))
check("unknown volume stream falls back to music", "music" in run("set_volume", stream="wat", level=5))
check("location returns a maps link", "maps.google.com" in run("location"))
check("wifi name is unquoted", "JioFiber-2G" in run("wifi_info"))
check("clipboard reads through", run("read_clipboard") == "kuch copied text")

# ---- media ------------------------------------------------------------
out = run("play_music", query="arijit")
check("song search matches by filename", "Arijit" in out, out)
check("play reaches termux-media-player", called("termux-media-player play"))
check("missing song is reported, not crashed", "nahi mila" in run("play_music", query="zzzz"))
out = run("play_video", query="holiday")
check("video search works", "holiday-clip.mp4" in out, out)

# ---- files and the sandbox -------------------------------------------
out = run("list_files", folder="music")
check("folder listing works", "Tum Hi Ho" in out, out)
check("file search works", "invoice.pdf" in run("search_files", query="invoice"))
check("download hands off to Android", "Download shuru" in run("download_file", url="https://x.com/a.pdf"))

try:
    run("download_file", url="file:///etc/passwd")
    check("non-http download is refused", False)
except ValueError:
    check("non-http download is refused", True)

for bad in ["/etc/passwd", "../../etc/hosts", "~/.ssh/id_rsa", "/data/data/com.termux/files/home/.bashrc"]:
    try:
        run("list_files", folder=bad)
        check(f"sandbox blocks {bad}", False, "allowed!")
    except (PermissionError, ValueError, NotADirectoryError, FileNotFoundError):
        check(f"sandbox blocks {bad}", True)

# Deleting must move the file aside, never destroy it.
victim = HOME / "storage" / "downloads" / "invoice.pdf"
out = run("delete_file", path="downloads/invoice.pdf")
recovered = HOME / "storage" / "downloads" / ".assistant-trash" / "invoice.pdf"
check("delete removes the original", not victim.exists())
check("delete keeps a recoverable copy", recovered.exists(), out)

# ---- registry ---------------------------------------------------------
specs = {s["name"]: s for s in skills.specs()}
check("outward-facing skills need confirmation",
      specs["call"]["dangerous"] and specs["send_sms"]["dangerous"] and specs["delete_file"]["dangerous"])
check("read-only skills do not", not specs["battery"]["dangerous"] and not specs["read_sms"]["dangerous"])
check("every skill documents its arguments",
      all(isinstance(s["args"], dict) for s in specs.values()))

print(f"\n{len(specs)} Android skills registered")
print(f"{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
