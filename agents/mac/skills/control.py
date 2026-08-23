"""Driving the Mac the way a person does: mouse, keyboard, eyes.

Every other skill in this folder is a door that had to be built in advance --
someone wrote open_app, so apps can be opened. That model has a ceiling. The
owner uses Jira, Figma, Xcode and a dozen sites that will never have a skill
written for them, and each one is a wall the assistant simply cannot cross.

These five functions are the door that fits every room. A screenshot goes up
to a vision model, it says where to click, the click happens, and the loop
repeats. Slow and expensive compared to a purpose-built skill, and worth it
precisely when no purpose-built skill exists.

Two permissions are needed, both once, both in System Settings: Screen
Recording to see, and Accessibility to touch. macOS grants neither quietly --
without Accessibility the events are posted and simply do nothing, which looks
exactly like the model clicking the wrong place, so it is checked up front.
"""

import base64
import os
import subprocess
import tempfile

from . import skill

ACCESS_HELP = (
    "Mouse/keyboard control ki ijaazat nahi hai. System Settings > Privacy & "
    "Security > Accessibility mein jaake Python (ya Terminal) ko on karo, phir "
    "./launchd/restart.sh chalao."
)
SCREEN_HELP = (
    "Screen dekhne ki ijaazat nahi hai. System Settings > Privacy & Security "
    "> Screen & System Audio Recording mein Python ko on karo, phir "
    "./launchd/restart.sh chalao."
)

# A retina screenshot is 3024 pixels wide and costs roughly four times what
# this does to send, for no extra accuracy -- a button legible at 1512 was
# already legible. Wider than this and the bill grows; narrower and small
# menu text stops being readable, which defeats the whole point.
MAX_WIDTH = 1512

_MODIFIERS = {
    "cmd": 1 << 20, "command": 1 << 20, "meta": 1 << 20,
    "shift": 1 << 17,
    "opt": 1 << 19, "option": 1 << 19, "alt": 1 << 19,
    "ctrl": 1 << 18, "control": 1 << 18,
}

# Only the keys a plan actually reaches for. Anything typed as text goes
# through type_text instead, which needs no table at all.
_KEYS = {
    "return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51,
    "backspace": 51, "escape": 53, "esc": 53,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7,
    "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15,
    "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22,
    "5": 23, "9": 25, "7": 26, "8": 28, "0": 29, "o": 31, "u": 32,
    "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f11": 103,
    "f12": 111,
}


def _quartz():
    try:
        import Quartz
    except ImportError as exc:  # pragma: no cover - depends on the machine
        raise RuntimeError(
            "Quartz bindings missing hain. `pip install pyobjc-framework-Quartz` chalao."
        ) from exc
    return Quartz


def _check_access() -> None:
    """Refuse loudly rather than clicking into the void.

    Without Accessibility, CGEventPost returns success and nothing moves. That
    failure is indistinguishable from a bad guess by the model, and debugging
    it once cost an afternoon -- so it is checked before the first event.
    """
    Quartz = _quartz()
    trusted = getattr(Quartz, "AXIsProcessTrusted", None)
    if trusted is not None and not trusted():
        raise PermissionError(ACCESS_HELP)


def screen_size() -> tuple[int, int]:
    """The screen in points -- the coordinate space clicks are posted in."""
    Quartz = _quartz()
    frame = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
    return int(frame.size.width), int(frame.size.height)


def _shrink(path: str) -> tuple[int, int]:
    """Scale a screenshot down in place. Returns its new pixel size."""
    subprocess.run(["sips", "-Z", str(MAX_WIDTH), path],
                   capture_output=True, text=True, timeout=30)
    out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", path],
                         capture_output=True, text=True, timeout=15).stdout
    numbers = [int(line.split(":")[-1]) for line in out.splitlines() if ":" in line
               and line.split(":")[-1].strip().isdigit()]
    return (numbers[0], numbers[1]) if len(numbers) >= 2 else (MAX_WIDTH, 0)


@skill("see_screen",
       "Take a picture of the Mac's screen and hand it back so a vision model "
       "can look at it. Use this when the assistant needs to SEE the screen "
       "rather than read text off it -- to find a button, a menu, an icon, or "
       "to check whether a click worked.")
def see_screen() -> dict:
    handle, path = tempfile.mkstemp(suffix=".png", prefix="assistant-eye-")
    os.close(handle)
    try:
        shot = subprocess.run(["screencapture", "-x", path],
                              capture_output=True, text=True, timeout=25)
        if shot.returncode != 0 or os.path.getsize(path) == 0:
            raise PermissionError(SCREEN_HELP)
        width, height = _shrink(path)
        with open(path, "rb") as handle:
            encoded = base64.b64encode(handle.read()).decode()
    finally:
        if os.path.exists(path):
            os.unlink(path)

    points = screen_size()
    return {
        "summary": f"Screenshot liya ({width}x{height}).",
        "image": encoded,
        "width": width, "height": height,
        "screen_width": points[0], "screen_height": points[1],
    }


def _post_mouse(x: float, y: float, kind: str, clicks: int = 1) -> None:
    Quartz = _quartz()
    _check_access()
    point = Quartz.CGPointMake(float(x), float(y))
    downs = {"left": Quartz.kCGEventLeftMouseDown,
             "right": Quartz.kCGEventRightMouseDown}[kind]
    ups = {"left": Quartz.kCGEventLeftMouseUp,
           "right": Quartz.kCGEventRightMouseUp}[kind]
    button = Quartz.kCGMouseButtonLeft if kind == "left" else Quartz.kCGMouseButtonRight

    # Move first and separately. Some apps only reveal a hover target once the
    # pointer is actually over it, and a click posted at a place the cursor has
    # never been lands on whatever was underneath before.
    move = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, point, button)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, move)

    for index in range(clicks):
        down = Quartz.CGEventCreateMouseEvent(None, downs, point, button)
        # Without the click-count field a second event is treated as another
        # single click, and no app anywhere sees a double click.
        Quartz.CGEventSetIntegerValueField(down, Quartz.kCGMouseEventClickState, index + 1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, down)
        up = Quartz.CGEventCreateMouseEvent(None, ups, point, button)
        Quartz.CGEventSetIntegerValueField(up, Quartz.kCGMouseEventClickState, index + 1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, up)


@skill("click",
       "Click somewhere on the Mac's screen. Coordinates are in screen points, "
       "top-left is 0,0. Use after see_screen has shown where the target is.",
       {"x": "horizontal position in screen points",
        "y": "vertical position in screen points",
        "button": "'left' or 'right', default left",
        "clicks": "1 for a single click, 2 for a double click"})
def click(x, y, button: str = "left", clicks: str = "1") -> str:
    kind = "right" if str(button).lower().startswith("r") else "left"
    count = 2 if str(clicks).strip() == "2" else 1
    _post_mouse(float(x), float(y), kind, count)
    return f"{kind} click {'x2 ' if count == 2 else ''}at {int(float(x))},{int(float(y))}"


@skill("type_text",
       "Type text on the Mac, as if from the keyboard, into whatever is "
       "focused right now.",
       {"text": "the text to type"})
def type_text(text: str) -> str:
    Quartz = _quartz()
    _check_access()
    body = str(text)
    # Unicode strings go in whole rather than key by key: it handles every
    # character with no keycode table, and it is the only way emoji or a Hindi
    # word could ever be typed. Chunked because the event field has a limit.
    for start in range(0, len(body), 20):
        chunk = body[start:start + 20]
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventKeyboardSetUnicodeString(event, len(chunk), chunk)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    return f"Type kar diya ({len(body)} characters)."


@skill("press_key",
       "Press a key or a keyboard shortcut on the Mac. Examples: 'enter', "
       "'escape', 'tab', 'cmd+t', 'cmd+shift+4', 'down'.",
       {"keys": "the key or combination, joined with +"})
def press_key(keys: str) -> str:
    Quartz = _quartz()
    _check_access()
    parts = [p.strip().lower() for p in str(keys).split("+") if p.strip()]
    if not parts:
        raise ValueError("kaunsi key dabani hai?")

    flags = 0
    for part in parts[:-1]:
        if part not in _MODIFIERS:
            raise ValueError(f"'{part}' modifier samajh nahi aaya")
        flags |= _MODIFIERS[part]

    name = parts[-1]
    if name not in _KEYS:
        raise ValueError(f"'{name}' key ka code nahi pata -- text ke liye type_text use karo")
    code = _KEYS[name]

    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        if flags:
            Quartz.CGEventSetFlags(event, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    return f"Press kiya: {'+'.join(parts)}"


@skill("scroll",
       "Scroll the Mac's screen up or down where the pointer is.",
       {"amount": "how many lines; negative scrolls down, positive scrolls up",
        "x": "optional pointer position before scrolling",
        "y": "optional pointer position before scrolling"})
def scroll(amount="-5", x=None, y=None) -> str:
    Quartz = _quartz()
    _check_access()
    if x is not None and y is not None:
        point = Quartz.CGPointMake(float(x), float(y))
        move = Quartz.CGEventCreateMouseEvent(
            None, Quartz.kCGEventMouseMoved, point, Quartz.kCGMouseButtonLeft)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, move)

    lines = int(float(amount))
    event = Quartz.CGEventCreateScrollWheelEvent(
        None, Quartz.kCGScrollEventUnitLine, 1, lines)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    return f"Scroll kiya ({lines} lines)."
