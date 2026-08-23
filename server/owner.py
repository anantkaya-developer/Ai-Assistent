"""The owner's own key.

Devices authenticate with pairing tokens, but the chat surface needs its own
gate: the server listens on the LAN so the phone can reach it, and without this
anyone on the same wifi could POST a sentence and drive the Mac. The key is
minted once, stored next to the device registry, and required on every request
that can cause something to happen.
"""

import hmac
import secrets
import socket

from . import config

KEY_FILE = config.DATA_DIR / "owner.key"


def load_or_create() -> str:
    if KEY_FILE.exists():
        key = KEY_FILE.read_text().strip()
        if key:
            return key
    key = secrets.token_urlsafe(24)
    KEY_FILE.write_text(key)
    KEY_FILE.chmod(0o600)
    return key


def matches(candidate: str | None, key: str) -> bool:
    return bool(candidate) and hmac.compare_digest(candidate, key)


def lan_ip() -> str:
    """This machine's address on the local network, for the phone to dial."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No packet is actually sent; this just asks the routing table which
        # local interface would be used to reach the outside world.
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()
