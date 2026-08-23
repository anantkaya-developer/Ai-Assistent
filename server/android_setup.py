"""Serves a single shell command that installs the Android agent in Termux.

Typing a multi-step install into a phone keyboard is where this whole project
would realistically die, so the server packs the agent into one self-contained
script: dependencies, storage permission, the source files, and the pairing
call, in one paste.
"""

import base64
import io
import tarfile
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent.parent / "agents" / "android"

SCRIPT = """#!/data/data/com.termux/files/usr/bin/sh
# Personal assistant -- Android agent installer
set -e

SERVER="{server}"
CODE="{code}"
DEST="$HOME/assistant-agent"

echo "==> Zaroori packages install kar raha hoon..."
pkg install -y python termux-api >/dev/null 2>&1 || pkg install -y python termux-api
pip install --quiet --upgrade websockets

echo "==> Storage permission maang raha hoon (Allow dabao)..."
termux-setup-storage || true
sleep 2

echo "==> Agent files unpack kar raha hoon..."
rm -rf "$DEST"
mkdir -p "$DEST"
printf '%s' '{payload}' | base64 -d | tar -xz -C "$DEST"

echo "==> Phone ko Mac se pair kar raha hoon..."
cd "$DEST"
python agent.py --server "$SERVER" --pair "$CODE"

cat <<'DONE'

==========================================================
  Ho gaya. Agent chalane ke liye:

      cd ~/assistant-agent && python agent.py

  Ise chalta chhod do. Termux band mat karo.
==========================================================
DONE
"""


def _packed_agent() -> str:
    """The agent source as a base64 tar.gz, small enough to inline."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path in sorted(AGENT_DIR.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            tar.add(path, arcname=str(path.relative_to(AGENT_DIR)))
    return base64.b64encode(buffer.getvalue()).decode()


def build(server_url: str, pair_code: str) -> str:
    return SCRIPT.format(server=server_url, code=pair_code, payload=_packed_agent())
