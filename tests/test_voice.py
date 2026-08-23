"""Tests for the filter between the microphone and the assistant.

Whisper does not return nothing when handed a few seconds of room noise. It
returns "ko ko ko ko ko ko ko" at thirty percent confidence, in Korean, with
no indication that it made the whole thing up. That was harmless while a wake
word gated every command; once hands-free began acting on whatever it heard,
it became an invented instruction, so it is caught here instead.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.voice import MODEL_SIZE, Ears

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


NOISE = [
    "ko ko ko ko ko ko ko ko ko ko",
    "kao kao kao kao kao kao kao",
    "the the the the the the the the",
    "a",
    "k",
    "",
    "   ",
]
SPEECH = [
    "battery kitni hai",
    "chrome pe youtube open karo",
    # The owner answering a staged delete. Two letters, and it must survive:
    # dropping it leaves the confirmation hanging with no spoken way to agree.
    "ok",
    "haan",
    "na",
    "nahi",
    # Whisper repeats a short command when the clip runs long. Repetition is
    # not the signal on its own -- the words are real and so is the request.
    "Screen lock karo. Screen lock karo. Screen lock karo.",
    "haan haan theek hai",
]

for text in NOISE:
    check(f"noise is dropped: {text[:34]!r}", Ears._is_noise(text) is True)

for text in SPEECH:
    check(f"speech gets through: {text[:34]!r}", Ears._is_noise(text) is False)

# The language probability is useless as a quality signal once the language
# is pinned -- it comes back as 1.0 every time. The model's own no-speech
# estimate is what says whether there was anything there.
check("the silence threshold is set", 0 < Ears.MAX_NO_SPEECH < 1)
# "small" was measured mangling real room audio; the default has to be at
# least the size that held up.
check("the recogniser is not the small one",
      MODEL_SIZE in ("medium", "large-v2", "large-v3"), MODEL_SIZE)


# ---- the script it comes back in ---------------------------------------
# Hindi and Urdu are all but identical spoken, and left to choose, the
# recogniser picked Urdu one time in six and wrote the whole sentence in
# Arabic script at 81% confidence. Everything downstream reads Latin.
check("the recogniser is pinned to one script", Ears.LANGUAGE == "en")

for foreign in [
    "\u0645\u06cc\u06a9\u0646\u0633\u06cc \u06a9\u06cc\u0627 \u0628\u0648\u0644",  # Urdu
    "\u0915\u0948\u092e\u0930\u093e \u0916\u094b\u0932\u094b",                          # Devanagari
    "\uce74\uba54\ub77c\ub97c \uc5f4\uc5b4",                                               # Korean
    "\u043e\u0442\u043a\u0440\u043e\u0439 \u043a\u0430\u043c\u0435\u0440\u0443",     # Russian
]:
    check(f"another script is dropped: {foreign[:12]!r}",
          Ears._NON_LATIN.search(foreign) is not None)

for latin in ["Chrome pe YouTube open karo", "Camera open karo",
              "battery kitni hai", "volume 40 kar do"]:
    check(f"Latin gets through: {latin[:28]!r}",
          Ears._NON_LATIN.search(latin) is None)

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
