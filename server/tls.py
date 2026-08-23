"""Optional HTTPS, so the phone can use its microphone.

Browsers only hand out the mic in a "secure context". On the Mac that includes
http://127.0.0.1, but a phone reaching the server at http://192.168.x.x is not
a secure context and the mic is refused before the page can even ask -- so
voice on the phone needs TLS, even on a private LAN.

The certificate is self-signed and covers this machine's LAN address. Browsers
will warn once on first visit; accepting it is the whole setup.
"""

import datetime
import ipaddress
import logging
import subprocess
from pathlib import Path

from . import config, owner

log = logging.getLogger("tls")

CERT = config.DATA_DIR / "server.crt"
KEY = config.DATA_DIR / "server.key"


def exists() -> bool:
    return CERT.exists() and KEY.exists()


def generate(days: int = 825) -> tuple[Path, Path]:
    """Create a self-signed certificate for this machine's LAN address.

    Uses the openssl that ships with macOS rather than pulling in a crypto
    library, since this runs once and never in the request path.
    """
    ip = owner.lan_ip()
    # Browsers ignore the legacy CN and require the address in subjectAltName.
    alt = f"IP:{ip},IP:127.0.0.1,DNS:localhost"
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        alt = "IP:127.0.0.1,DNS:localhost"

    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
         "-keyout", str(KEY), "-out", str(CERT),
         "-days", str(days), "-subj", f"/CN=Assistant ({ip})",
         "-addext", f"subjectAltName={alt}",
         # Marked as a CA so iOS lists it under Certificate Trust Settings.
         # A plain self-signed leaf installs as a profile but never becomes
         # trustable there, which leaves Shortcuts refusing the connection
         # with no way for the owner to fix it.
         "-addext", "basicConstraints=critical,CA:true",
         "-addext", "keyUsage=critical,digitalSignature,keyEncipherment,keyCertSign",
         "-addext", "extendedKeyUsage=serverAuth"],
        check=True, capture_output=True,
    )
    KEY.chmod(0o600)
    expiry = datetime.date.today() + datetime.timedelta(days=days)
    log.info("certificate for %s written, valid until %s", ip, expiry)
    return CERT, KEY
