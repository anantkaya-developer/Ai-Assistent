"""Launching, closing and inspecting Mac applications."""

import subprocess

from . import skill

# Things the owner will say vs. what the app is actually called on disk.
ALIASES = {
    "chrome": "Google Chrome",
    "vscode": "Visual Studio Code",
    "vs code": "Visual Studio Code",
    "code": "Visual Studio Code",
    "whatsapp": "WhatsApp",
    "terminal": "Terminal",
    "browser": "Safari",
    "music": "Music",
    "settings": "System Settings",
    "xcode": "Xcode",
    "android studio": "Android Studio",
}

# Quitting these would kill the assistant's own session.
PROTECTED = {"terminal", "iterm", "iterm2", "finder"}


def _app_name(raw: str) -> str:
    name = str(raw).strip()
    if not name:
        raise ValueError("kaunsa app?")
    return ALIASES.get(name.lower(), name)


@skill("open_app", "Open a Mac application", {"name": "the app name, e.g. Chrome"})
def open_app(name="") -> str:
    app = _app_name(name)
    result = subprocess.run(["open", "-a", app], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"'{app}' naam ka app nahi mila")
    return f"{app} khol diya."


@skill("close_app", "Quit a running Mac application", {"name": "the app to quit"})
def close_app(name="") -> str:
    app = _app_name(name)
    if app.lower() in PROTECTED:
        raise PermissionError(f"{app} band nahi kar sakta, assistant usi mein chal raha hai")
    safe = app.replace('"', "'")
    result = subprocess.run(
        ["osascript", "-e", f'tell application "{safe}" to quit'],
        capture_output=True, text=True, timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(f"{app} band nahi hua")
    return f"{app} band kar diya."


@skill("running_apps", "List the applications currently open")
def running_apps() -> str:
    out = subprocess.run(
        ["osascript", "-e",
         'tell application "System Events" to get name of every process whose background only is false'],
        capture_output=True, text=True, timeout=15,
    ).stdout.strip()
    apps = sorted(a.strip() for a in out.split(",") if a.strip())
    return f"{len(apps)} apps khule hain:\n" + "\n".join(f"  {a}" for a in apps)
