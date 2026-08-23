"""The phone's own hardware: battery, torch, volume, clipboard, location."""

from . import skill, termux, termux_json


@skill("battery", "Report the phone's battery level and charging state")
def battery() -> str:
    info = termux_json("battery-status") or {}
    percent = info.get("percentage", "?")
    status = {"CHARGING": "charge ho rahi hai", "DISCHARGING": "use ho rahi hai",
              "FULL": "full hai", "NOT_CHARGING": "charge nahi ho rahi"}.get(
                  info.get("status", ""), info.get("status", ""))
    temp = info.get("temperature")
    answer = f"Phone battery {percent}% — {status}"
    if isinstance(temp, (int, float)):
        answer += f", {temp:.0f}°C"
    return answer + "."


@skill("torch", "Turn the phone's flashlight on or off",
       {"on": "true to switch on, false to switch off"})
def torch(on=True) -> str:
    wanted = str(on).lower() not in ("false", "0", "no", "off", "band")
    termux("torch", "on" if wanted else "off")
    return "Torch on kar di." if wanted else "Torch band kar di."


@skill("set_volume", "Set a volume level on the phone",
       {"stream": "music, ring, notification, alarm or call", "level": "0 to 15"})
def set_volume(stream="music", level=8) -> str:
    stream = str(stream).lower()
    if stream not in ("music", "ring", "notification", "alarm", "call", "system"):
        stream = "music"
    level = max(0, min(15, int(level)))
    termux("volume", stream, str(level))
    return f"{stream} volume {level} kar diya."


@skill("vibrate", "Make the phone vibrate", {"ms": "how long in milliseconds"})
def vibrate(ms=500) -> str:
    termux("vibrate", "-d", str(max(50, min(5000, int(ms)))))
    return "Vibrate kar diya."


@skill("notify_phone", "Show a notification on the phone",
       {"title": "notification title", "message": "notification body"})
def notify_phone(title="Assistant", message="") -> str:
    termux("notification", "-t", str(title), "-c", str(message))
    return "Notification dikha diya."


@skill("speak", "Say something out loud through the phone's speaker",
       {"text": "what to say"})
def speak(text="") -> str:
    text = str(text).strip()
    if not text:
        raise ValueError("kya bolna hai?")
    termux("tts-speak", text, timeout=60)
    return f"Bol diya: \"{text}\""


@skill("read_clipboard", "Read the phone's clipboard")
def read_clipboard() -> str:
    return termux("clipboard-get") or "Clipboard khaali hai."


@skill("copy_to_clipboard", "Put text on the phone's clipboard",
       {"text": "text to copy"})
def copy_to_clipboard(text="") -> str:
    termux("clipboard-set", str(text))
    return "Clipboard pe copy ho gaya."


@skill("location", "Get the phone's current location")
def location() -> str:
    # GPS can take a while outdoors and forever indoors, so fall back to the
    # coarse network fix rather than sitting at a timeout.
    try:
        fix = termux_json("location", "-p", "gps", timeout=45)
    except RuntimeError:
        fix = None
    if not fix:
        fix = termux_json("location", "-p", "network", timeout=30)
    if not fix:
        return "Location nahi mili. GPS on hai?"
    lat, lon = fix.get("latitude"), fix.get("longitude")
    return f"Location: {lat}, {lon}\nhttps://maps.google.com/?q={lat},{lon}"


@skill("wifi_info", "Report which wifi network the phone is on")
def wifi_info() -> str:
    info = termux_json("wifi-connectioninfo") or {}
    ssid = (info.get("ssid") or "").strip('"')
    if not ssid or ssid == "<unknown ssid>":
        return "Wifi se connected nahi hai."
    return f"Wifi: {ssid} ({info.get('ip', 'no ip')})"
