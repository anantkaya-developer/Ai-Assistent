"""File search, listing, download and deletion.

The owner asked for the whole machine, so a path is no longer confined to a
short list of home folders -- whatever this macOS account can read, the
assistant can read. What replaces the old fence is a narrower, sharper rule:
deletion is the only thing that can lose data, so deletion is the only thing
that is still fenced. The directories macOS itself needs, and the owner's own
top-level folders, can never be deleted; everything else can, but only after a
spoken confirmation, and only into the Trash.
"""

import os
import shutil
import subprocess
from pathlib import Path

from . import skill

HOME = Path.home()

# Human names the owner is likely to say, mapped to real folders.
FOLDERS = {
    "desktop": HOME / "Desktop",
    "documents": HOME / "Documents",
    "downloads": HOME / "Downloads",
    "movies": HOME / "Movies",
    "music": HOME / "Music",
    "pictures": HOME / "Pictures",
    "developer": HOME / "Developer",
    "applications": Path("/Applications"),
    "apps": Path("/Applications"),
    "home": HOME,
    "trash": HOME / ".Trash",
    "library": HOME / "Library",
}

# Deleting anything under one of these breaks the operating system, and macOS
# would refuse most of it anyway -- say so plainly instead of surfacing a raw
# permission error from the kernel.
SYSTEM_ROOTS = [
    Path("/System"), Path("/Library"), Path("/usr"), Path("/bin"),
    Path("/sbin"), Path("/etc"), Path("/var"), Path("/private"),
    Path("/opt"), Path("/cores"), Path("/dev"),
]

# Individually undeletable: the roots a single careless sentence could
# otherwise wipe in one call.
UNDELETABLE = {
    Path("/"), Path("/Applications"), Path("/Users"), Path("/Volumes"),
    HOME, HOME / ".ssh", HOME / "Library", HOME / ".Trash",
    HOME / "Desktop", HOME / "Documents", HOME / "Downloads",
    HOME / "Movies", HOME / "Music", HOME / "Pictures", HOME / "Developer",
}


def _resolve(raw: str) -> Path:
    """Turn whatever the model produced into a real absolute path."""
    text = str(raw).strip()
    if not text:
        raise ValueError("koi path nahi diya")

    known = FOLDERS.get(text.lower().strip("~/ "))
    path = known if known else Path(os.path.expanduser(text))

    # The model does not know the real account name and will happily invent
    # one ("/Users/owner/Desktop/x"). Rewrite any other user's home onto this
    # one -- the owner only ever means their own account.
    parts = path.parts
    if len(parts) > 2 and parts[0] == "/" and parts[1] == "Users" and parts[2] != HOME.name:
        path = HOME.joinpath(*parts[3:])

    # A bare name like "Screenshot.png" means the owner's home, not the
    # process's working directory, which is wherever the agent happened to start.
    if not path.is_absolute():
        path = HOME / path

    return path.resolve()


def _protected(target: Path) -> str | None:
    """Why this path must not be deleted, or None if deleting it is fine."""
    if target in UNDELETABLE:
        return f"'{target}' poora folder delete nahi kar sakta"
    for root in SYSTEM_ROOTS:
        if target == root or root in target.parents:
            return f"'{target}' system ka hissa hai, ise delete karna Mac tod dega"
    return None


def _human(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


@skill("list_files", "List what is inside any folder on the Mac",
       {"folder": "folder name or full path, e.g. Downloads or /Applications"})
def list_files(folder="Downloads") -> str:
    path = _resolve(folder)
    if not path.exists():
        raise FileNotFoundError(f"'{path}' hai hi nahi")
    if not path.is_dir():
        raise NotADirectoryError(f"'{path.name}' folder nahi hai")
    try:
        entries = sorted(path.iterdir(), key=lambda p: p.name.lower())
    except PermissionError:
        raise PermissionError(f"'{path.name}' ko kholne ki ijaazat macOS ne nahi di")
    entries = [e for e in entries if not e.name.startswith(".")]
    if not entries:
        return f"{path.name} khaali hai."

    lines = []
    for e in entries[:40]:
        try:
            lines.append(f"  {e.name}/" if e.is_dir()
                         else f"  {e.name}  ({_human(e.stat().st_size)})")
        except OSError:
            # A broken symlink or a file that vanished mid-listing.
            lines.append(f"  {e.name}")
    more = f"\n  ...aur {len(entries) - 40} aur" if len(entries) > 40 else ""
    return f"{path.name} mein {len(entries)} cheezein:\n" + "\n".join(lines) + more


@skill("read_file", "Read what is written inside a text file",
       {"path": "the file to read"})
def read_file(path="") -> str:
    target = _resolve(path)
    if not target.exists():
        raise FileNotFoundError(f"'{target}' nahi mila")
    if target.is_dir():
        raise IsADirectoryError(f"'{target.name}' folder hai, file nahi")
    try:
        text = target.read_text(errors="replace")
    except PermissionError:
        raise PermissionError(f"'{target.name}' padhne ki ijaazat macOS ne nahi di")
    except (UnicodeDecodeError, OSError):
        raise ValueError(f"'{target.name}' text file nahi hai")
    if not text.strip():
        return f"{target.name} khaali hai."
    # Enough to answer a question about the file, short enough to speak.
    clipped = text[:4000]
    tail = f"\n...({_human(target.stat().st_size)} mein se pehla hissa)" if len(text) > 4000 else ""
    return f"{target.name}:\n{clipped}{tail}"


@skill("search_files", "Find files anywhere on the Mac by name",
       {"query": "part of the file name to look for"})
def search_files(query="") -> str:
    query = str(query).strip()
    if not query:
        raise ValueError("kya dhoondhna hai?")
    # Spotlight is already indexed, so this beats walking the tree ourselves.
    # No -onlyin any more: the whole machine is in scope.
    out = subprocess.run(
        ["mdfind", "-name", query],
        capture_output=True, text=True, timeout=30,
    ).stdout.strip()
    if not out:
        return f"'{query}' naam ka kuch nahi mila."
    hits = out.splitlines()
    listing = "\n".join(f"  {h}" for h in hits[:20])
    more = f"\n  ...aur {len(hits) - 20} aur" if len(hits) > 20 else ""
    return f"{len(hits)} mile:\n{listing}{more}"


@skill("download_file", "Download a file from a URL into the Downloads folder",
       {"url": "the http or https link", "filename": "what to save it as, optional"})
def download_file(url="", filename=None) -> str:
    url = str(url).strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("sirf http ya https link chalega")

    dest_dir = HOME / "Downloads"
    name = str(filename).strip() if filename else url.rstrip("/").split("/")[-1] or "download"
    name = Path(name).name  # strip any directory part the model may have added
    dest = dest_dir / name

    stem, suffix, n = dest.stem, dest.suffix, 1
    while dest.exists():
        dest = dest_dir / f"{stem}-{n}{suffix}"
        n += 1

    result = subprocess.run(
        ["curl", "-fL", "--max-time", "300", "-o", str(dest), url],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"download fail: {result.stderr.strip()[:200]}")
    return f"{dest.name} download ho gaya ({_human(dest.stat().st_size)}) Downloads mein."


@skill("delete_file", "Move any file or folder on the Mac to the Trash",
       {"path": "the file or folder to delete"}, dangerous=True)
def delete_file(path="") -> str:
    target = _resolve(path)
    if not target.exists():
        raise FileNotFoundError(f"'{target}' hai hi nahi")
    reason = _protected(target)
    if reason:
        raise PermissionError(reason)

    # Trash, never rm: a wrong call stays recoverable from Finder.
    trash = HOME / ".Trash" / target.name
    stem, suffix, n = trash.stem, trash.suffix, 1
    while trash.exists():
        trash = HOME / ".Trash" / f"{stem}-{n}{suffix}"
        n += 1
    try:
        shutil.move(str(target), str(trash))
    except PermissionError:
        raise PermissionError(f"'{target.name}' ko hataane ki ijaazat macOS ne nahi di")
    return f"{target.name} Trash mein daal diya."


@skill("open_file", "Open any file or folder in its default Mac app",
       {"path": "the file or folder to open"})
def open_file(path="") -> str:
    target = _resolve(path)
    if not target.exists():
        raise FileNotFoundError(f"'{target}' nahi mila")
    subprocess.run(["open", str(target)], check=True)
    return f"{target.name} khol diya."
