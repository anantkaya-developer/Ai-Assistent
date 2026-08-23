"""Tests for reading the screen.

The interesting cases are the ones the owner meets first. Screen capture on
macOS does not fail loudly when the permission is missing -- it can hand back
a zero-byte file and a quiet non-zero exit -- and an empty screenshot OCRs to
"no text found", which reads like an answer rather than a thing to go and fix.
So both shapes of that failure are checked here, along with the clipping that
keeps a full IDE window from swamping the model that has to read it.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agents/mac"))

from skills import screen

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


class FakeRun:
    """Stands in for screencapture, writing whatever bytes it is told to."""

    def __init__(self, returncode=0, content=b"pretend png"):
        self.returncode = returncode
        self.content = content

    def __call__(self, argv, **kwargs):
        Path(argv[-1]).write_bytes(self.content)
        return subprocess.CompletedProcess(argv, self.returncode, "", "")


def with_capture(fake, fn):
    original = screen.subprocess.run
    screen.subprocess.run = fake
    try:
        return fn()
    finally:
        screen.subprocess.run = original


def with_ocr(lines, fn):
    original = screen._read
    screen._read = lambda path: lines
    try:
        return fn()
    finally:
        screen._read = original


# ---- the permission that has not been granted yet ----------------------
for label, fake in [
    ("screencapture refuses", FakeRun(returncode=1, content=b"")),
    ("screencapture writes nothing", FakeRun(returncode=0, content=b"")),
]:
    try:
        with_capture(fake, screen._capture)
        check(f"{label} is reported as a permission problem", False, "no error raised")
    except PermissionError as exc:
        check(f"{label} is reported as a permission problem", True)
        check(f"  and says where to fix it ({label})",
              "System Settings" in str(exc) and "Screen" in str(exc), str(exc))

# A failed capture must not leave temp files behind, since it happens on every
# call until the owner grants the permission.
before = len(list(Path(tempfile.gettempdir()).glob("assistant-screen-*")))
for _ in range(3):
    try:
        with_capture(FakeRun(returncode=1, content=b""), screen._capture)
    except PermissionError:
        pass
after = len(list(Path(tempfile.gettempdir()).glob("assistant-screen-*")))
check("a failed capture cleans up after itself", after == before, f"{before} -> {after}")


# ---- a capture that worked ---------------------------------------------
def capture_path():
    return with_capture(FakeRun(), screen._capture)


path = capture_path()
check("a good capture returns a real file", os.path.getsize(path) > 0)
os.unlink(path)


# ---- reading it --------------------------------------------------------
def read_with(lines):
    return with_capture(FakeRun(), lambda: with_ocr(lines, screen.read_screen))


check("an empty screen says so", read_with([]) == "Screen pe koi text nahi mila.")

out = read_with(["ModuleNotFoundError: no module named psycopg2", "line two"])
check("the text comes back whole",
      out == "ModuleNotFoundError: no module named psycopg2\nline two", out)

many = read_with([f"line {i}" for i in range(200)])
check("a long screen is clipped", many.count("\n") < 130, str(many.count("\n")))
check("and says how much was left out", "aur 80 lines" in many, many[-40:])

check("a screen that just fits is not clipped",
      "aur" not in read_with([f"line {i}" for i in range(120)]))

# The screenshot is deleted whether or not reading it worked.
def exploding_read(_path):
    raise RuntimeError("Vision fell over")

leftover_before = len(list(Path(tempfile.gettempdir()).glob("assistant-screen-*")))
original = screen._read
screen._read = exploding_read
try:
    with_capture(FakeRun(), screen.read_screen)
    check("a failed read is not swallowed", False, "no error raised")
except RuntimeError:
    check("a failed read is not swallowed", True)
finally:
    screen._read = original
leftover_after = len(list(Path(tempfile.gettempdir()).glob("assistant-screen-*")))
check("and the screenshot is still cleaned up", leftover_after == leftover_before,
      f"{leftover_before} -> {leftover_after}")


# ---- it is registered where the server can see it -----------------------
import skills as registry
registry.load_all()
names = {s["name"] for s in registry.specs()}
check("read_screen is advertised", "read_screen" in names)
check("screenshot is advertised", "screenshot" in names)


print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
