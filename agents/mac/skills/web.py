"""Opening links, running searches, and playing what the owner asked for."""

import html as html_mod
import re
import subprocess
import urllib.parse
import urllib.request

from . import skill

ENGINES = {
    "google": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
    "maps": "https://www.google.com/maps/search/",
}


@skill("search_web",
       "Open a search results page in the browser for the owner to look at. "
       "This does NOT read the results and does NOT answer anything. Use it "
       "only when the owner asks to open, show or search something in the "
       "browser -- 'youtube pe X search karo', 'google kholo'. To actually "
       "ANSWER a question, use the 'answer' skill instead.",
       {"query": "what to search for", "engine": "google, youtube or maps"})
def search_web(query="", engine="google") -> str:
    query = str(query).strip()
    if not query:
        raise ValueError("kya search karna hai?")
    base = ENGINES.get(str(engine).lower(), ENGINES["google"])
    subprocess.run(["open", base + urllib.parse.quote(query)], check=True)
    return f"'{query}' search kar diya."


@skill("open_url", "Open a web link in the browser", {"url": "the link to open"})
def open_url(url="") -> str:
    url = str(url).strip()
    if not url:
        raise ValueError("kaunsa link?")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    subprocess.run(["open", url], check=True)
    return f"{url} khol diya."


# Enough of a browser to be served the normal results page rather than the
# stripped one bots get.
_BROWSER = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}
_VIDEO_ID = re.compile(r'"videoId":"([\w-]{11})"')
_VIDEO_TITLE = re.compile(r'"title":\{"runs":\[\{"text":"(.*?)"\}')


@skill("play_on_youtube",
       "Play something on YouTube: open the video itself and start it. Use "
       "whenever the owner says to play a song, a video, a movie clip or an "
       "artist ON YouTube. Not for opening YouTube's search page -- this "
       "actually plays the first result.",
       {"query": "the song, artist or video to play"})
def play_on_youtube(query="") -> str:
    """Find the first result for a search and open that video.

    Opening the results page is not playing anything -- the owner still has
    to find the mouse. YouTube renders the result list into the page's own
    JavaScript, so the first video's id is sitting right there in the HTML,
    and a video URL autoplays where a search URL does not. No API key, no
    account, nothing to pay for: the same terms as the rest of this project.
    """
    query = str(query).strip()
    if not query:
        raise ValueError("kya chalana hai?")

    search = ENGINES["youtube"] + urllib.parse.quote(query)
    try:
        request = urllib.request.Request(search, headers=_BROWSER)
        with urllib.request.urlopen(request, timeout=20) as response:
            page = response.read().decode("utf-8", "replace")
    except OSError as exc:
        raise RuntimeError(f"YouTube tak nahi pahunch paya: {exc}")

    found = list(dict.fromkeys(_VIDEO_ID.findall(page)))
    if not found:
        # Either the page changed shape or there is genuinely nothing. Hand
        # the owner the search rather than leaving them with an error.
        subprocess.run(["open", search], check=True)
        return f"'{query}' ka koi video nahi mila, search khol diya."

    titles = _VIDEO_TITLE.findall(page)
    name = html_mod.unescape(titles[0].encode().decode("unicode_escape")) if titles else query
    subprocess.run(["open", f"https://www.youtube.com/watch?v={found[0]}"], check=True)
    return f"YouTube pe chala diya: {name[:90]}"
