"""Looking at the screen.

Reading the screen is done with macOS's own text recogniser rather than a
vision model. That is not a shortcut -- it is the better tool. Apple's OCR is
more accurate on screen text than a 7B vision model, runs in milliseconds,
needs no download and no memory, and this Mac has 16GB with an 8B model
already resident. A second model would have spent five gigabytes to do the
same job worse.

Screen capture needs the owner's permission, once, in System Settings. Until
it is given, macOS does not fail loudly -- it hands back an error the caller
has to notice -- so that case is checked for and explained rather than
surfaced as an empty screen.
"""

import os
import subprocess
import tempfile

from . import skill

PERMISSION_HELP = (
    "Screen dekhne ki ijaazat nahi hai. System Settings > Privacy & Security "
    "> Screen & System Audio Recording mein jaake Python ko on karo, phir "
    "./launchd/restart.sh chalao."
)


def _capture() -> str:
    """Take a silent screenshot and return the file path."""
    handle, path = tempfile.mkstemp(suffix=".png", prefix="assistant-screen-")
    os.close(handle)
    result = subprocess.run(["screencapture", "-x", path],
                            capture_output=True, text=True, timeout=20)
    # screencapture writes a zero-byte file and complains on stderr when the
    # permission is missing, rather than refusing outright.
    if result.returncode != 0 or os.path.getsize(path) == 0:
        os.unlink(path)
        raise PermissionError(PERMISSION_HELP)
    return path


def _read(path: str) -> list[str]:
    """Every line of text macOS can find in an image, in reading order."""
    import Quartz
    import Vision
    from Foundation import NSURL

    source = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(path), None)
    if source is None:
        raise RuntimeError("screenshot padhi nahi ja saki")
    image = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)
    if image is None:
        raise RuntimeError("screenshot khaali hai")

    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setUsesLanguageCorrection_(True)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None)
    ok, error = handler.performRequests_error_([request], None)
    if not ok:
        raise RuntimeError(f"text nahi padha ja saka: {error}")

    lines = []
    for observation in request.results() or []:
        best = observation.topCandidates_(1)
        if not best:
            continue
        # Below about a third, the recogniser is guessing at noise -- window
        # chrome, icons, antialiasing -- and its guesses read as gibberish.
        if best[0].confidence() < 0.3:
            continue
        text = best[0].string().strip()
        if text:
            lines.append(text)
    return lines


@skill("read_screen", "Read the text currently on the Mac's screen")
def read_screen() -> str:
    path = _capture()
    try:
        lines = _read(path)
    finally:
        os.unlink(path)

    if not lines:
        return "Screen pe koi text nahi mila."
    # Enough of a full-screen IDE to hold the error and its context, short
    # enough that the model still reads all of it.
    clipped = lines[:120]
    more = f"\n...aur {len(lines) - 120} lines" if len(lines) > 120 else ""
    return "\n".join(clipped) + more


@skill("screenshot", "Take a screenshot and save it to the Desktop")
def screenshot() -> str:
    from pathlib import Path
    from datetime import datetime

    dest = (Path.home() / "Desktop" /
            f"Screenshot {datetime.now():%Y-%m-%d at %H.%M.%S}.png")
    result = subprocess.run(["screencapture", "-x", str(dest)],
                            capture_output=True, text=True, timeout=20)
    if result.returncode != 0 or not dest.exists() or dest.stat().st_size == 0:
        dest.unlink(missing_ok=True)
        raise PermissionError(PERMISSION_HELP)
    return f"{dest.name} Desktop pe save kar diya."
