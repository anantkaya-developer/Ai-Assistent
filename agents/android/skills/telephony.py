"""Calling and texting.

Both of these reach another human being and cannot be taken back, so every
skill here is marked dangerous -- the server stages it and shows the owner who
is about to be contacted before anything leaves the phone.
"""

import re

from . import skill, termux, termux_json

# A number the dialer will accept: digits, with an optional country prefix.
DIALABLE = re.compile(r"^\+?[0-9][0-9\-\s()]{5,17}$")


def _contacts() -> list[dict]:
    entries = termux_json("contact-list") or []
    return [e for e in entries if e.get("number")]


def _resolve(who: str) -> tuple[str, str]:
    """Turn what the owner said into (display name, dialable number).

    A raw number is used as-is. A name is matched against the address book,
    and an ambiguous match raises rather than picking one -- guessing which
    "Sharma" to call is exactly the mistake worth refusing to make.
    """
    who = str(who).strip()
    if not who:
        raise ValueError("kisko?")

    if DIALABLE.match(who):
        return who, re.sub(r"[\s\-()]", "", who)

    needle = who.casefold()
    entries = _contacts()
    exact = [e for e in entries if e["name"].casefold() == needle]
    partial = [e for e in entries if needle in e["name"].casefold()]
    matches = exact or partial

    if not matches:
        raise LookupError(f"'{who}' contacts mein nahi mila")
    if len(matches) > 1:
        names = ", ".join(sorted({m["name"] for m in matches})[:6])
        raise LookupError(f"'{who}' se milte-julte kai contact hain: {names}. Poora naam batao.")

    match = matches[0]
    return match["name"], re.sub(r"[\s\-()]", "", match["number"])


@skill("call", "Call a contact by name, or a phone number directly",
       {"who": "contact name or phone number"}, dangerous=True)
def call(who="") -> str:
    name, number = _resolve(who)
    termux("telephony-call", number)
    return f"{name} ko call laga raha hoon ({number})."


@skill("send_sms", "Send a text message to a contact or number",
       {"who": "contact name or phone number", "message": "what to say"},
       dangerous=True)
def send_sms(who="", message="") -> str:
    message = str(message).strip()
    if not message:
        raise ValueError("message khaali hai")
    name, number = _resolve(who)
    # The body goes on stdin so quotes and newlines survive intact.
    termux("sms-send", "-n", number, stdin=message)
    return f"{name} ko bhej diya: \"{message}\""


@skill("read_sms", "Read the most recent received text messages",
       {"count": "how many messages, default 5"})
def read_sms(count=5) -> str:
    try:
        limit = max(1, min(20, int(count)))
    except (TypeError, ValueError):
        limit = 5
    messages = termux_json("sms-list", "-l", str(limit), "-t", "inbox") or []
    if not messages:
        return "Koi naya message nahi hai."
    lines = []
    for m in messages:
        sender = m.get("sender") or m.get("number") or "unknown"
        when = (m.get("received") or "").split(" ")[-1][:5]
        body = " ".join((m.get("body") or "").split())[:110]
        lines.append(f"  {sender} ({when}): {body}")
    return f"Pichle {len(lines)} message:\n" + "\n".join(lines)


@skill("find_contact", "Look up a contact's phone number by name",
       {"name": "the contact name to look for"})
def find_contact(name="") -> str:
    needle = str(name).strip().casefold()
    if not needle:
        raise ValueError("kiska number chahiye?")
    matches = [e for e in _contacts() if needle in e["name"].casefold()]
    if not matches:
        return f"'{name}' contacts mein nahi mila."
    listing = "\n".join(f"  {m['name']}: {m['number']}" for m in matches[:8])
    return f"{len(matches)} mile:\n{listing}"
