"""Files on the phone: search, list, download, delete.

Termux's own home directory is private to the app, so everything the owner
actually cares about lives under ~/storage, which `termux-setup-storage` links
to shared storage. Only those linked folders are reachable -- the same sandbox
idea as on the Mac, for the same reason.
"""

import os
import shutil
from pathlib import Path

from . import skill, termux

HOME = Path.home()
SHARED = HOME / "storage"

# termux-setup-storage creates these symlinks into Android shared storage.
FOLDERS = {
    "downloads": SHARED / "downloads",
    "download": SHARED / "downloads",
    "music": SHARED / "music",
    "movies": SHARED / "movies",
    "videos": SHARED / "movies",
    "pictures": SHARED / "pictures",
    "photos": SHARED / "dcim",
    "camera": SHARED / "dcim",
    "dcim": SHARED / "dcim",
    "documents": SHARED / "shared" / "Documents",
    "shared": SHARED / "shared",
}

ALLOWED_ROOTS = [SHARED]


def _resolve(raw: str) -> Path:
    text = str(raw).strip()
    if not text:
        raise ValueError("koi path nahi diya")

    known = FOLDERS.get(text.lower().strip("~/ "))
    path = known if known else Path(os.path.expanduser(text))
    if not path.is_absolute():
        path = SHARED / path

    path = path.resolve()
    for root in ALLOWED_ROOTS:
        resolved_root = root.resolve() if root.exists() else root
        if path == resolved_root or resolved_root in path.parents:
            return path
    raise PermissionError(
        f"'{path}' allowed folders ke bahar hai. "
        f"(Storage setup nahi hua ho to Termux mein chalao: termux-setup-storage)"
    )


def _search_media(query: str, extensions: set[str], limit: int = 20) -> list[Path]:
    """Find files under shared storage whose name contains `query`."""
    if not SHARED.exists():
        raise RuntimeError(
            "Shared storage nahi mila. Termux mein ek baar chalao: termux-setup-storage"
        )
    needle = query.casefold()
    hits: list[Path] = []
    for folder in (SHARED / "music", SHARED / "downloads", SHARED / "movies", SHARED / "dcim"):
        if not folder.exists():
            continue
        for path in folder.rglob("*"):
            if path.suffix.lower() in extensions and needle in path.stem.casefold():
                hits.append(path)
                if len(hits) >= limit:
                    return hits
    return hits


def _human(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


@skill("list_files", "List what is inside a folder on the phone",
       {"folder": "folder name, e.g. downloads or music"})
def list_files(folder="downloads") -> str:
    path = _resolve(folder)
    if not path.is_dir():
        raise NotADirectoryError(f"'{path.name}' folder nahi hai")
    entries = sorted((e for e in path.iterdir() if not e.name.startswith(".")),
                     key=lambda p: p.name.lower())
    if not entries:
        return f"{path.name} khaali hai."
    lines = [f"  {e.name}/" if e.is_dir() else f"  {e.name}  ({_human(e.stat().st_size)})"
             for e in entries[:30]]
    more = f"\n  ...aur {len(entries) - 30} aur" if len(entries) > 30 else ""
    return f"{path.name} mein {len(entries)} cheezein:\n" + "\n".join(lines) + more


@skill("search_files", "Find a file on the phone by name",
       {"query": "part of the file name"})
def search_files(query="") -> str:
    query = str(query).strip()
    if not query:
        raise ValueError("kya dhoondhna hai?")
    if not SHARED.exists():
        raise RuntimeError("Termux mein ek baar chalao: termux-setup-storage")
    needle = query.casefold()
    hits = [p for p in SHARED.rglob("*")
            if p.is_file() and needle in p.name.casefold()][:20]
    if not hits:
        return f"'{query}' naam ka kuch nahi mila."
    return f"{len(hits)} mile:\n" + "\n".join(f"  {p.name}  ({p.parent.name})" for p in hits)


@skill("download_file", "Download a file from a link onto the phone",
       {"url": "the http or https link"})
def download_file(url="") -> str:
    url = str(url).strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("sirf http ya https link chalega")
    # Android's own download manager handles this, so it survives Termux being
    # backgrounded and shows up in the notification shade like any download.
    termux("download", url, timeout=60)
    return "Download shuru ho gaya. Notification mein dikh jayega."


@skill("delete_file", "Move a file on the phone to a trash folder",
       {"path": "the file to delete"}, dangerous=True)
def delete_file(path="") -> str:
    target = _resolve(path)
    if not target.exists():
        raise FileNotFoundError(f"'{target.name}' hai hi nahi")
    if target.is_dir():
        raise IsADirectoryError(f"'{target.name}' ek folder hai, file nahi")

    # Android has no Trash, so keep one of our own -- a wrong delete should
    # still be recoverable.
    trash = SHARED / "downloads" / ".assistant-trash"
    trash.mkdir(parents=True, exist_ok=True)
    dest = trash / target.name
    stem, suffix, n = dest.stem, dest.suffix, 1
    while dest.exists():
        dest = trash / f"{stem}-{n}{suffix}"
        n += 1
    shutil.move(str(target), str(dest))
    return f"{target.name} hata diya (downloads/.assistant-trash mein recover ho sakti hai)."
