#!/usr/bin/env python3
"""Bake server/assets/office/*.jpg into ui.office.src.html -> ui.office.html.

The office UI is one self-contained page: the artwork lives as data: URIs so the
same file works served from the Mac and published as a standalone artifact.
Edit ui.office.src.html, then run this.
"""
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "server" / "ui.office.src.html"
DST = ROOT / "server" / "ui.office.html"
ART = ROOT / "server" / "assets" / "office"

TOKENS = {
    "__IMG_OFFICE__": "office.jpg",
    "__IMG_OVERVIEW__": "overview.jpg",
    "__IMG_FLOORVIEW__": "floorview.jpg",
    "__IMG_WORKING__": "working.jpg",
    "__IMG_FAILED__": "failed.jpg",
    "__IMG_DEV_MAC__": "dev_mac.jpg",
    "__IMG_DEV_PHONE__": "dev_phone.jpg",
    "__IMG_DEV_POD__": "dev_pod.jpg",
}


def main() -> None:
    page = SRC.read_text()
    for token, name in TOKENS.items():
        blob = (ART / name).read_bytes()
        uri = "data:image/jpeg;base64," + base64.b64encode(blob).decode()
        page = page.replace(token, uri)
    DST.write_text(page)
    print(f"{DST.relative_to(ROOT)} — {len(page)/1024:.0f} KB")


if __name__ == "__main__":
    main()
