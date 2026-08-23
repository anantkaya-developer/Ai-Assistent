"""Music and video playback.

Playback goes through Apple Music when the owner names a song, because that is
the one player on a stock Mac that can be driven by name rather than by file
path. Local video files are handed to QuickTime via `open`.
"""

import subprocess
from pathlib import Path

from . import skill
from .files import _resolve

HOME = Path.home()
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}


def _music_is_running() -> bool:
    """Ask whether Music is open without launching it.

    `is running` is the one Music query AppleScript answers without starting
    the app -- every `tell application "Music"` block launches it, which takes
    long enough to blow past any sane timeout on a cold start.
    """
    result = subprocess.run(
        ["osascript", "-e", 'application "Music" is running'],
        capture_output=True, text=True, timeout=10,
    )
    return result.stdout.strip() == "true"


def _music(script: str, may_launch: bool = False) -> str:
    """Run an AppleScript snippet against Apple Music.

    Control skills pass may_launch=False so asking "what's playing" on a quiet
    Mac answers instantly instead of booting the app to find out.
    """
    if not may_launch and not _music_is_running():
        raise RuntimeError("Apple Music band hai")
    result = subprocess.run(
        ["osascript", "-e", f'tell application "Music"\n{script}\nend tell'],
        capture_output=True, text=True, timeout=45 if may_launch else 20,
    )
    if result.returncode != 0:
        err = result.stderr.strip()
        if "Not authorized" in err or "-1743" in err:
            raise RuntimeError(
                "macOS ne permission nahi di. System Settings > Privacy & Security "
                "> Automation mein Terminal ko Music ka access do."
            )
        raise RuntimeError(err or "Apple Music respond nahi kar raha")
    return result.stdout.strip()


@skill("play_music",
       "Play a song, artist or album from the owner's own Apple Music "
       "library. Only what they already own -- it cannot reach the internet. "
       "If they said YouTube, or named something they are unlikely to own, "
       "use play_on_youtube instead.",
       {"query": "song, artist or album name; leave empty to just resume"})
def play_music(query="") -> str:
    query = str(query).strip()
    if not query:
        _music("play", may_launch=True)
        return "Chalu kar diya."

    safe = query.replace('"', "'")
    # Search the library first; only fall back to plain play if nothing matches.
    found = _music(f'''
        set matches to (every track of library playlist 1 whose name contains "{safe}" or artist contains "{safe}" or album contains "{safe}")
        if (count of matches) is 0 then
            return ""
        else
            play (item 1 of matches)
            return (name of (item 1 of matches)) & " - " & (artist of (item 1 of matches))
        end if
    ''', may_launch=True)
    if not found:
        # Not owning a track is not a reason to do nothing. "Ye gaana chalao"
        # means play it, and the owner does not keep a mental index of which
        # songs happen to be in their Apple Music library.
        from .web import play_on_youtube
        try:
            return f"Library mein nahi tha. {play_on_youtube(query)}"
        except Exception as exc:
            return f"'{query}' library mein nahi mila, aur YouTube pe bhi nahi chala: {exc}"
    return f"Chal raha hai: {found}"


@skill("pause_music", "Pause whatever Apple Music is playing")
def pause_music() -> str:
    _music("pause")
    return "Rok diya."


@skill("resume_music", "Resume Apple Music playback")
def resume_music() -> str:
    _music("play", may_launch=True)
    return "Phir se chalu."


@skill("next_track", "Skip to the next song")
def next_track() -> str:
    _music("next track")
    return f"Agla gaana: {_music('return name of current track')}"


@skill("previous_track", "Go back to the previous song")
def previous_track() -> str:
    _music("previous track")
    return f"Pichla gaana: {_music('return name of current track')}"


@skill("now_playing", "Say which song is playing right now")
def now_playing() -> str:
    if not _music_is_running():
        return "Abhi kuch nahi chal raha."
    if _music("return player state as string") != "playing":
        return "Abhi kuch nahi chal raha."
    return "Chal raha hai: " + _music('return (name of current track) & " - " & (artist of current track)')


@skill("play_video", "Play a video file from the Mac",
       {"path": "path or name of the video file"})
def play_video(path="") -> str:
    text = str(path).strip()
    target = None

    candidate = Path(text).expanduser()
    if candidate.is_absolute() and candidate.exists():
        target = _resolve(text)
    else:
        # Treat it as a name and let Spotlight find the actual file.
        hits = subprocess.run(
            ["mdfind", "-onlyin", str(HOME), "-name", text],
            capture_output=True, text=True, timeout=30,
        ).stdout.splitlines()
        videos = [Path(h) for h in hits if Path(h).suffix.lower() in VIDEO_EXT]
        if videos:
            target = videos[0]

    if target is None or not target.exists():
        raise FileNotFoundError(f"'{text}' naam ki video nahi mili")
    subprocess.run(["open", "-a", "QuickTime Player", str(target)], check=True)
    return f"Chala raha hoon: {target.name}"
