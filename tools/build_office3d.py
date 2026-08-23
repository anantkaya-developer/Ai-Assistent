#!/usr/bin/env python3
"""Inline three.js into ui.office3d.src.html -> ui.office3d.html.

The demo has to be one self-contained file: an artifact can't reach a CDN.
Edit the .src.html, then run this.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "server" / "ui.office3d.src.html"
DST = ROOT / "server" / "ui.office3d.html"
LIB = ROOT / "server" / "assets" / "lib" / "three.min.js"


def main() -> None:
    page = SRC.read_text().replace("__THREE__", LIB.read_text())
    DST.write_text(page)
    print(f"{DST.relative_to(ROOT)} — {len(page)/1024:.0f} KB")


if __name__ == "__main__":
    main()
