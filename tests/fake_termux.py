"""Build a throwaway Termux environment so the Android agent can be tested
on a laptop.

Every capability the agent uses is a `termux-*` binary it finds on PATH, which
makes the whole Android surface mockable: drop stub scripts in a temp dir,
point PATH and HOME at it, and the real agent code runs unchanged. What this
proves is the agent's own logic -- contact matching, the storage sandbox, the
protocol, error handling. What it cannot prove is that Android grants the
permissions; only a real phone shows that.
"""

import json
import os
import stat
import tempfile
from pathlib import Path

CONTACTS = [
    {"name": "Mummy", "number": "+91 98765 43210"},
    {"name": "Papa", "number": "+91 98765 43211"},
    {"name": "Rahul Sharma", "number": "+91 90000 11111"},
    {"name": "Rohit Sharma", "number": "+91 90000 22222"},
]

INBOX = [
    {"sender": "Mummy", "received": "2026-08-21 10:15:00", "body": "Khana kha liya?"},
    {"sender": "HDFCBK", "received": "2026-08-21 09:02:00", "body": "Rs 500 debited"},
]

# command name -> what the stub prints. "" means it just succeeds silently.
STUBS = {
    "contact-list": json.dumps(CONTACTS),
    "sms-list": json.dumps(INBOX),
    "sms-send": "",
    "telephony-call": "",
    "battery-status": json.dumps({"percentage": 64, "status": "CHARGING",
                                  "temperature": 31.4}),
    "torch": "",
    "volume": "",
    "vibrate": "",
    "notification": "",
    "tts-speak": "",
    "clipboard-get": "kuch copied text",
    "clipboard-set": "",
    "location": json.dumps({"latitude": 17.385, "longitude": 78.4867}),
    "wifi-connectioninfo": json.dumps({"ssid": '"JioFiber-2G"', "ip": "192.168.31.44"}),
    "media-player": "Track: test-song.mp3\nState: Playing",
    "download": "",
    "open": "",
    "open-url": "",
    "wake-lock": "",
}


def build() -> tuple[Path, Path]:
    """Create the fake environment. Returns (bin_dir, fake_home)."""
    root = Path(tempfile.mkdtemp(prefix="fake-termux-"))
    bin_dir, home = root / "bin", root / "home"
    bin_dir.mkdir()
    home.mkdir()

    # Every stub logs its own invocation, so a test can assert that a skill
    # really reached the phone layer instead of being answered some other way.
    calls = home / "calls.log"
    for name, output in STUBS.items():
        script = bin_dir / f"termux-{name}"
        script.write_text(
            "#!/bin/sh\n"
            f'printf "%s" "termux-{name}" >> "{calls}"\n'
            'for a in "$@"; do printf " %s" "$a" >> "' + str(calls) + '"; done\n'
            f'printf "\\n" >> "{calls}"\n'
            + (f"cat <<'EOF'\n{output}\nEOF\n" if output else "exit 0\n")
        )
        script.chmod(script.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

    # The shared-storage layout termux-setup-storage would have created.
    shared = home / "storage"
    for folder in ("music", "downloads", "movies", "dcim", "pictures"):
        (shared / folder).mkdir(parents=True)
    (shared / "music" / "Tum Hi Ho - Arijit Singh.mp3").write_bytes(b"fake audio")
    (shared / "music" / "Kesariya - Arijit Singh.mp3").write_bytes(b"fake audio")
    (shared / "movies" / "holiday-clip.mp4").write_bytes(b"fake video")
    (shared / "downloads" / "invoice.pdf").write_bytes(b"fake pdf")

    return bin_dir, home


def env_for(bin_dir: Path, home: Path, extra: dict | None = None) -> dict:
    return {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HOME": str(home),
        **(extra or {}),
    }
