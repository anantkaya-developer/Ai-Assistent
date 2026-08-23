"""Tests for what the assistant remembers.

Two things here are worth pinning down. Facts are rewritten on the way in and
on the way out -- the instruction wrapper comes off, the pronouns turn round --
and both rewrites were wrong at least once, in ways that only showed up as odd
sentences in front of the owner. The other is persistence itself: the whole
point of this module is that a restart does not wipe it, so the tests reopen
the store rather than trusting a live object.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Point the store at a throwaway directory before anything reads config.
_TMP = tempfile.mkdtemp(prefix="assistant-memory-test-")
os.environ["ASSISTANT_DATA"] = _TMP

from server.memory import (Facts, History, MAX_FACTS, _addressed_to_owner,
                           _strip_command)

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}  {detail}")


# ---- the instruction wrapper comes off --------------------------------
for said, stored in [
    ("yaad rakho mera naam Anant hai", "mera naam Anant hai"),
    ("yaad rakh lo mujhe chai pasand hai", "mujhe chai pasand hai"),
    ("remember my dog is Bruno", "my dog is Bruno"),
    ("Yaad rakho, meri behen Priya hai", "meri behen Priya hai"),
    # Already a bare fact: nothing to strip.
    ("mera naam Anant hai", "mera naam Anant hai"),
    # The command with no fact after it must survive whole, or a longer
    # prefix matching first once turned "Yaad rakho" into the fact "o".
    ("Yaad rakho", "Yaad rakho"),
]:
    check(f"strips command: {said[:34]!r}", _strip_command(said) == stored,
          _strip_command(said))


# ---- and the pronouns turn round --------------------------------------
for owner_said, said_back in [
    ("mera naam Anant hai", "Aapka naam Anant hai"),
    ("meri behen ka naam Priya hai", "Aapki behen ka naam Priya hai"),
    ("mujhe arijit singh pasand hai", "Aapko arijit singh pasand hai"),
    ("my dog is named Bruno", "Your dog is named Bruno"),
]:
    check(f"addresses the owner: {owner_said[:30]!r}",
          _addressed_to_owner(owner_said) == said_back,
          _addressed_to_owner(owner_said))

check("punctuation survives the swap",
      _addressed_to_owner("mera naam Anant hai, aur mujhe chai pasand hai")
      == "Aapka naam Anant hai, aur aapko chai pasand hai")


# ---- facts -------------------------------------------------------------
f = Facts()
f.add("mera naam Anant hai")
check("a fact is stored", len(f.all()) == 1)

again = f.add("Mera Naam Anant Hai")
check("saying it twice does not duplicate", len(f.all()) == 1)
check("and says so", "pehle se yaad" in again, again)

f.add("yaad rakho meri behen ka naam Priya hai")
check("the command wrapper is not stored",
      not any(x["text"].startswith("yaad rakho") for x in f.all()))

check("listing speaks to the owner", "Aapka naam Anant hai" in f.listing())
check("listing counts correctly", f.listing().startswith("2 cheezein"), f.listing())

check("the prompt block carries both facts",
      f.as_prompt().count("- ") == 2 and "Aapki behen" in f.as_prompt())

check("forget drops the match", "Bhool gaya" in f.forget("behen"))
check("and it is gone", len(f.all()) == 1)
check("forgetting nothing says nothing was there",
      "yaad hi nahi tha" in f.forget("hathi"))
check("one fact reads as singular", f.listing().startswith("1 cheez "), f.listing())

try:
    f.add("   ")
    check("an empty fact is refused", False)
except ValueError:
    check("an empty fact is refused", True)


# ---- the owner's own name ----------------------------------------------
# Built empty on purpose: by this point the store on disk already holds a
# name from the tests above, and this case is about not having one.
named = Facts()
named._facts = []
check("no name until one is given", named.owner_name() == "",
      named.owner_name())

named._facts = [{"text": "Aap Surat mei rehte hain", "at": 0}]
check("a fact that is not a name gives no name", named.owner_name() == "",
      named.owner_name())

for said, name in [
    ("mera naam Anant hai", "Anant"),
    ("my name is Priya", "Priya"),
    ("meri naam Ravi hai", "Ravi"),
]:
    fresh = Facts()
    fresh._facts = [{"text": said, "at": 0}]
    check(f"the name is read out of {said!r}", fresh.owner_name() == name,
          fresh.owner_name())

# A question stored by mistake must not become the owner's name.
confused = Facts()
confused._facts = [{"text": "mera naam kya hai", "at": 0}]
check("a question is not mistaken for a name", confused.owner_name() == "",
      confused.owner_name())

# The most recent one wins if they said it twice.
changed = Facts()
changed._facts = [{"text": "mera naam Anant hai", "at": 0},
                  {"text": "mera naam Anantkaya hai", "at": 1}]
check("the latest name wins", changed.owner_name() == "Anantkaya",
      changed.owner_name())


# ---- it survives a restart ---------------------------------------------
reopened = Facts()
check("facts are still there after a restart",
      [x["text"] for x in reopened.all()] == ["mera naam Anant hai"],
      str(reopened.all()))


# ---- the oldest fact falls off the end ---------------------------------
big = Facts()
for i in range(MAX_FACTS + 7):
    big.add(f"fact number {i}")
check("memory is capped", len(big.all()) == MAX_FACTS)
check("the newest facts are the ones kept",
      big.all()[-1]["text"] == f"fact number {MAX_FACTS + 6}")
check("and the oldest are the ones dropped",
      not any(x["text"] == "fact number 0" for x in big.all()))


# ---- conversation history ----------------------------------------------
h = History(4)
for i in range(6):
    h.add("user", f"turn {i}")
check("history keeps only its window", len(h.recent()) == 4)
check("and keeps the most recent", h.recent()[-1]["content"] == "turn 5")

check("history survives a restart", len(History(4).recent()) == 4)
check("clearing empties it", "bhula di" in h.clear() and h.recent() == [])
check("and the clear is on disk too", History(4).recent() == [])


print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
