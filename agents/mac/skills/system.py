"""Volume, battery, clipboard, screen -- the small system knobs."""

import os
import subprocess
import time

from . import skill


def _osa(script: str) -> str:
    """Run AppleScript and return its output."""
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "AppleScript failed")
    return result.stdout.strip()


def _current_volume() -> int:
    """The Mac's output volume right now, 0-100."""
    return int(_osa("output volume of (get volume settings)"))


# How much one "thoda aur" is worth. Ten steps is small enough that a wrong
# guess costs nothing and large enough to be heard.
VOLUME_STEP = 10


@skill("set_volume",
       "Set the Mac's system volume to an exact level the owner named out "
       "loud. Only when they said a number. If they just said louder or "
       "softer, use volume_up or volume_down instead.",
       {"level": "0 to 100"})
def set_volume(level=None) -> str:
    """Set the volume, or ask for a number rather than inventing one.

    This used to default to 50. Speech recognition loses the number far more
    often than the owner leaves it out -- "volume increase karo 75%" came
    through as "volume increase karo hain maa" -- and the default then set a
    volume nobody had asked for. On a Mac already at 75 that reads as the
    volume dropping on its own, which is exactly what it was reported as.
    """
    if level is None or str(level).strip() == "":
        return (f"Kitne pe karu? Abhi {_current_volume()}% hai -- "
                f"0 se 100 ke beech number bol do.")
    try:
        level = int(float(str(level).strip().rstrip("%")))
    except ValueError:
        return "Volume ka number samajh nahi aaya. 0 se 100 ke beech bolo."
    level = max(0, min(100, level))
    _osa(f"set volume output volume {level}")
    return f"Volume {level}% set kar diya."


@skill("volume_up",
       "Make the Mac louder without being told an exact number -- "
       "\"volume badhao\", \"thoda aur\", \"awaaz tez karo\".",
       {"by": "how many points louder, 10 if not said"})
def volume_up(by=VOLUME_STEP) -> str:
    return _nudge(abs(_step(by)))


@skill("volume_down",
       "Make the Mac quieter without being told an exact number -- "
       "\"volume kam karo\", \"awaaz halki karo\".",
       {"by": "how many points quieter, 10 if not said"})
def volume_down(by=VOLUME_STEP) -> str:
    return _nudge(-abs(_step(by)))


def _step(by) -> int:
    try:
        return int(float(str(by).strip().rstrip("%"))) or VOLUME_STEP
    except (ValueError, TypeError):
        return VOLUME_STEP


def _nudge(delta: int) -> str:
    """Move the volume relative to wherever it actually is.

    Read first, then set: the owner may have used the keyboard keys since the
    last time this ran, and a remembered number would undo that.
    """
    before = _current_volume()
    after = max(0, min(100, before + delta))
    if after == before:
        return f"Volume already {before}% pe hai."
    _osa(f"set volume output volume {after}")
    return f"Volume {before}% se {after}% kar diya."


@skill("mute", "Mute or unmute the Mac", {"on": "true to mute, false to unmute"})
def mute(on=True) -> str:
    flag = "true" if str(on).lower() not in ("false", "0", "no") else "false"
    _osa(f"set volume output muted {flag}")
    return "Mute kar diya." if flag == "true" else "Unmute kar diya."


@skill("battery", "Report the Mac's battery level and charging state")
def battery() -> str:
    # pmset prints one dense line per battery; pull out just the three fields
    # a person actually asked for rather than echoing the raw output.
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    line = next((l for l in out.splitlines() if "%" in l), None)
    if line is None:
        return "Battery info nahi mili."

    fields = [f.strip() for f in line.split(";")]
    percent = fields[0].split("\t")[-1].strip()
    state = fields[1] if len(fields) > 1 else ""
    remaining = fields[2] if len(fields) > 2 else ""

    hindi = {"charging": "charge ho rahi hai",
             "discharging": "use ho rahi hai",
             "charged": "full charge hai",
             "AC attached": "plug lagaa hai",
             "finishing charge": "charge poori hone wali hai"}
    answer = f"Battery {percent} — {hindi.get(state, state)}"
    if ":" in remaining and "no estimate" not in remaining:
        clock = remaining.split()[0]
        answer += f", {clock} baaki"
    return answer + "."


@skill("copy_to_clipboard", "Put text on the Mac clipboard", {"text": "text to copy"})
def copy_to_clipboard(text="") -> str:
    subprocess.run(["pbcopy"], input=str(text), text=True, check=True)
    return "Clipboard pe copy ho gaya."


@skill("read_clipboard", "Read whatever is currently on the Mac clipboard")
def read_clipboard() -> str:
    out = subprocess.run(["pbpaste"], capture_output=True, text=True).stdout
    return out.strip() or "Clipboard khaali hai."


@skill("lock_screen", "Lock the Mac screen")
def lock_screen() -> str:
    _osa('tell application "System Events" to keystroke "q" using {control down, command down}')
    return "Screen lock kar diya."


@skill("notify", "Show a notification on the Mac",
       {"title": "notification title", "message": "notification body"})
def notify(title="Assistant", message="") -> str:
    safe_t = str(title).replace('"', "'")
    safe_m = str(message).replace('"', "'")
    _osa(f'display notification "{safe_m}" with title "{safe_t}"')
    return "Notification bhej diya."


@skill("sleep_mac", "Put the Mac to sleep")
def sleep_mac() -> str:
    subprocess.run(["pmset", "sleepnow"], check=True)
    return "So raha hoon."


# ------------------------------------------------------------ dashboard feed

def _battery_pair() -> tuple[int | None, str]:
    """(percent, state) straight from pmset, or (None, "") on a desktop Mac."""
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    line = next((l for l in out.splitlines() if "%" in l), None)
    if line is None:
        return None, ""
    fields = [f.strip() for f in line.split(";")]
    try:
        percent = int(fields[0].split("\t")[-1].strip().rstrip("%"))
    except ValueError:
        return None, ""
    return percent, (fields[1] if len(fields) > 1 else "")


def _cpu() -> int | None:
    """Roughly how hard this Mac is working, 0-100.

    Load average rather than a sample of `top`: it is already maintained by
    the kernel, so reading it costs nothing and cannot block, and the
    dashboard asks for it on a timer.
    """
    try:
        one_minute = os.getloadavg()[0]
    except OSError:
        return None
    cores = os.cpu_count() or 1
    return min(100, round(one_minute / cores * 100))


def _memory() -> dict:
    """How much RAM is actually spoken for.

    "Free" is the wrong number on macOS -- the kernel deliberately keeps very
    little free. What matters is the pressure: wired, active and compressed
    pages are the ones that cannot simply be handed back.

    The page size and the total both come from sysconf rather than from
    vm_stat's header. Parsing that header got the page size wrong on Apple
    silicon -- 4K instead of 16K -- and quietly reported a 16GB Mac as having
    3.8GB, which looks like a plausible number rather than a bug.
    """
    try:
        page = os.sysconf("SC_PAGE_SIZE")
        total_bytes = page * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError):
        return {}

    try:
        out = subprocess.run(["vm_stat"], capture_output=True, text=True,
                             timeout=5).stdout
    except (subprocess.SubprocessError, OSError):
        return {}

    counts = {}
    for line in out.splitlines():
        name, sep, value = line.partition(":")
        if not sep:
            continue
        try:
            counts[name.strip()] = int(value.strip().rstrip("."))
        except ValueError:
            continue

    spoken_for = sum(counts.get(k, 0) for k in
                     ("Pages wired down", "Pages active",
                      "Pages occupied by compressor"))
    if not spoken_for:
        return {}
    used_bytes = spoken_for * page
    return {"used_gb": round(used_bytes / 1073741824, 1),
            "total_gb": round(total_bytes / 1073741824, 1),
            "percent": min(100, round(used_bytes / total_bytes * 100))}


def _disk() -> dict:
    # -k keeps the units predictable; the 1-block-per-KB maths below is exact.
    out = subprocess.run(["df", "-k", "/System/Volumes/Data"],
                         capture_output=True, text=True).stdout.splitlines()
    if len(out) < 2:
        return {}
    cols = out[1].split()
    total_gb = int(cols[1]) / 1048576
    used_gb = int(cols[2]) / 1048576
    return {"used_gb": round(used_gb, 1), "total_gb": round(total_gb, 1),
            "percent": round(used_gb / total_gb * 100) if total_gb else 0}


# The dashboard asks for this on a timer, and every call shells out to
# osascript, df, ipconfig and uptime. None of those numbers move meaningfully
# inside a few seconds, so a poll that arrives sooner than that gets the
# previous answer instead of five more subprocesses.
_CACHE: dict = {"at": 0.0, "value": None}
_CACHE_SECONDS = 4.0


@skill("system_stats", "Report battery, volume, storage, wifi and uptime together")
def system_stats() -> dict:
    now = time.monotonic()
    if _CACHE["value"] is not None and now - _CACHE["at"] < _CACHE_SECONDS:
        return _CACHE["value"]
    value = _read_stats()
    _CACHE.update(at=now, value=value)
    return value


def _read_stats() -> dict:
    """Everything the dashboard shows, in one round trip.

    Returns a dict rather than a sentence because the dashboard polls this
    every few seconds and wants numbers to draw, not prose to read. The
    "summary" key is what gets spoken when the owner asks out loud instead.
    """
    percent, state = _battery_pair()

    # One osascript launch instead of two: starting the interpreter costs far
    # more than either property does to read.
    volume, muted = None, False
    try:
        raw = _osa("set s to (get volume settings)\n"
                   "return (output volume of s as text) & \",\" "
                   "& (output muted of s as text)")
        level, flag = raw.split(",")
        volume, muted = int(level), flag.strip() == "true"
    except (RuntimeError, ValueError):
        pass

    # macOS 14 and later redact the SSID name unless the calling binary holds
    # Location permission, which a terminal-launched agent will never have.
    # The address is not redacted, so report reachability instead of a name.
    wifi = ""
    try:
        ip = subprocess.run(["ipconfig", "getifaddr", "en0"],
                            capture_output=True, text=True, timeout=5).stdout.strip()
        wifi = ip
    except (subprocess.SubprocessError, OSError):
        wifi = ""

    disk = _disk()
    cpu = _cpu()
    memory = _memory()

    try:
        up = subprocess.run(["uptime"], capture_output=True, text=True).stdout
        uptime = up.split(" up ")[1].split(", ")[0].strip() if " up " in up else ""
    except (subprocess.SubprocessError, IndexError):
        uptime = ""

    bits = []
    if percent is not None:
        bits.append(f"battery {percent}%")
    if volume is not None:
        bits.append("mute" if muted else f"volume {volume}%")
    if disk:
        bits.append(f"disk {disk['percent']}% bhara")
    if wifi:
        bits.append("wifi juda hua")

    return {
        "cpu": cpu,
        "memory": memory,
        "battery": percent,
        "charging": "charging" in state.lower() or "AC" in state,
        "volume": volume,
        "muted": muted,
        "wifi": wifi,
        "disk": disk,
        "uptime": uptime,
        "summary": ", ".join(bits).capitalize() + "." if bits else "Kuch pata nahi chala.",
    }
