"""Playing music and video on the phone.

Android has no scriptable "play by song name" service, so a name is matched
against the audio files in shared storage and the winner is handed to
termux-media-player. Video goes to whatever app the phone normally opens it
with, because there is no headless video player to drive.
"""

from pathlib import Path

from . import skill, termux
from .files import SHARED, _search_media

AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".opus"}
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".3gp", ".avi", ".mov"}


@skill("play_music", "Play a song from the phone's storage",
       {"query": "song, artist or album name; empty to resume what was paused"})
def play_music(query="") -> str:
    query = str(query).strip()
    if not query:
        termux("media-player", "play")
        return "Chalu kar diya."

    hits = _search_media(query, AUDIO_EXT)
    if not hits:
        return f"'{query}' naam ka koi gaana phone mein nahi mila."
    track = hits[0]
    termux("media-player", "play", str(track))
    extra = f" ({len(hits) - 1} aur mile)" if len(hits) > 1 else ""
    return f"Chal raha hai: {track.stem}{extra}"


@skill("pause_music", "Pause playback on the phone")
def pause_music() -> str:
    termux("media-player", "pause")
    return "Rok diya."


@skill("resume_music", "Resume paused playback on the phone")
def resume_music() -> str:
    termux("media-player", "play")
    return "Phir se chalu."


@skill("stop_music", "Stop playback on the phone")
def stop_music() -> str:
    termux("media-player", "stop")
    return "Band kar diya."


@skill("now_playing", "Say what the phone is playing right now")
def now_playing() -> str:
    info = termux("media-player", "info")
    if not info or "No track" in info or "Not playing" in info:
        return "Abhi kuch nahi chal raha."
    return info


@skill("play_video", "Play a video stored on the phone",
       {"query": "name of the video file"})
def play_video(query="") -> str:
    query = str(query).strip()
    if not query:
        raise ValueError("kaunsi video?")
    hits = _search_media(query, VIDEO_EXT)
    if not hits:
        return f"'{query}' naam ki video nahi mili."
    termux("open", str(hits[0]))
    return f"Chala raha hoon: {hits[0].name}"


@skill("open_url", "Open a web link on the phone", {"url": "the link to open"})
def open_url(url="") -> str:
    url = str(url).strip()
    if not url:
        raise ValueError("kaunsa link?")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    termux("open-url", url)
    return f"{url} khol diya."


@skill("search_web", "Search the internet in the phone's browser",
       {"query": "what to search for", "engine": "google or youtube"})
def search_web(query="", engine="google") -> str:
    import urllib.parse
    query = str(query).strip()
    if not query:
        raise ValueError("kya search karna hai?")
    base = ("https://www.youtube.com/results?search_query="
            if str(engine).lower() == "youtube"
            else "https://www.google.com/search?q=")
    termux("open-url", base + urllib.parse.quote(query))
    return f"'{query}' search kar diya."
