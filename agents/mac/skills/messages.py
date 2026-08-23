"""The two message sources this Mac can actually see: iMessage and WhatsApp.

Neither app answers the question "kya naya aaya". iMessage does not have to:
it keeps every conversation in a SQLite file, so the real text is there to be
read. WhatsApp keeps nothing readable at all -- its database is encrypted and
its app is not scriptable -- but every message it receives puts a banner on
screen, and macOS files every banner it has ever shown in a database of its
own. So one source here is the conversation and the other is only the banner:
WhatsApp can say who wrote and what the first line was, and nothing more.

Both databases sit behind Full Disk Access, and sqlite reports a missing
permission as "unable to open database file" -- which reads like a missing
file and sends the owner looking in the wrong place. Every read here turns
that into the sentence that says what to actually go and do.
"""

import plistlib
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import skill

HOME = Path.home()
CHAT_DB = HOME / "Library/Messages/chat.db"
NOTIFY_DB = HOME / "Library/Group Containers/group.com.apple.usernoted/db2/db"

WHATSAPP_BUNDLE = "net.whatsapp.WhatsApp"

# Both databases are Apple's own, and both count from 2001 rather than 1970.
# iMessage counts nanoseconds, the notification store counts seconds.
APPLE_EPOCH = 978307200


def _access_problem(db: Path) -> str:
    """Why this database could not be opened, in words that name the fix."""
    if not db.exists():
        return (f"{db.name} hai hi nahi -- lagta hai ye app is Mac pe kabhi "
                f"use nahi hui.")
    return (
        "Full Disk Access chahiye. System Settings > Privacy & Security > "
        "Full Disk Access kholo, '+' dabao, aur ye add karo:\n"
        f"  {sys.executable}\n"
        "Phir assistant restart karo: ./launchd/restart.sh"
    )


def _rows(db: Path, query: str, params: tuple = ()) -> list[tuple]:
    """Read from one of the protected databases, or say why not.

    Opened read-only and by URI so that a locked or busy database -- both apps
    write to theirs constantly -- is never waited on or written to by mistake.
    """
    # Every sqlite failure here is caught, not just the permission one. A
    # refused open reports as "unable to open database file" and a refused
    # read as "file is not a database", neither of which says anything about
    # a permission -- and on this Mac there is no other reason either of these
    # files would fail to read.
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error as exc:
        raise RuntimeError(_access_problem(db)) from exc
    try:
        return con.execute(query, params).fetchall()
    except sqlite3.Error as exc:
        raise RuntimeError(_access_problem(db)) from exc
    finally:
        con.close()


def available() -> tuple[bool, str]:
    """Can the message sources be read at all? Asked before anything watches."""
    try:
        _rows(CHAT_DB, "SELECT 1 FROM message LIMIT 1")
    except RuntimeError as exc:
        return False, str(exc)
    return True, ""


# ------------------------------------------------------------------ iMessage

# Since Ventura the plain `text` column is usually empty and the words live in
# `attributedBody` instead, as an NSKeyedArchiver typedstream -- an archive
# format the standard library cannot read. The text itself is stored plainly
# inside it though, right after an NSString marker and a length, so it can be
# lifted out without decoding anything else.
def _from_attributed(blob: bytes) -> str:
    try:
        after = blob.split(b"NSString")[1][5:]
        if after[0] == 0x81:                       # two-byte length follows
            length = int.from_bytes(after[1:3], "little")
            after = after[3:]
        else:
            length, after = after[0], after[1:]
        return after[:length].decode("utf-8", "replace").strip()
    except (IndexError, UnicodeDecodeError):
        return ""


def _clean(text: str) -> str:
    """One line of it, with the object-replacement char of an attachment gone."""
    return " ".join(text.replace("￼", " ").split())


INBOX_QUERY = """
    SELECT m.ROWID, m.date, m.text, m.attributedBody, m.is_read,
           COALESCE(h.id, ''), COALESCE(c.display_name, '')
    FROM message m
    LEFT JOIN handle h ON h.ROWID = m.handle_id
    LEFT JOIN chat_message_join j ON j.message_id = m.ROWID
    LEFT JOIN chat c ON c.ROWID = j.chat_id
    WHERE m.is_from_me = 0 AND m.ROWID > ?
    ORDER BY m.ROWID DESC
    LIMIT ?
"""


def inbox(limit: int = 5, after: int = 0) -> list[dict]:
    """The most recent messages somebody else sent, newest first.

    `after` is a row id rather than a time: the watcher needs "everything I
    have not seen", and a clock comparison gets that wrong twice over -- two
    messages can share a timestamp, and a Mac waking from sleep receives a
    backlog stamped with when each was sent rather than when it arrived.
    """
    found = []
    for rowid, when, text, blob, is_read, sender, room in _rows(
            CHAT_DB, INBOX_QUERY, (int(after), int(limit))):
        body = _clean(text or _from_attributed(blob or b""))
        if not body:
            continue                    # an attachment with no words in it
        found.append({
            "id": rowid,
            "source": "iMessage",
            "sender": room or sender or "unknown",
            # Who a reply goes to is not who the message is labelled with: a
            # group shows the group's name, and a reply still has to be
            # addressed to a handle Messages can send to.
            "reply_to": sender,
            "body": body,
            "at": (when or 0) / 1_000_000_000 + APPLE_EPOCH,
            "unread": not is_read,
        })
    return found


def unread_count() -> int:
    rows = _rows(CHAT_DB,
                 "SELECT COUNT(*) FROM message WHERE is_from_me = 0 AND is_read = 0")
    return rows[0][0] if rows else 0


# ------------------------------------------------------------------ WhatsApp

NOTE_QUERY = """
    SELECT r.rec_id, r.delivered_date, r.data
    FROM record r JOIN app a ON a.app_id = r.app_id
    WHERE a.identifier = ? AND r.delivered_date > ?
    ORDER BY r.delivered_date DESC
    LIMIT ?
"""


def _note_text(blob: bytes) -> tuple[str, str, str, str]:
    """(who wrote, what it said, the chat, the person) out of one banner.

    The row holds a binary plist of the whole notification request. Only three
    fields matter and every one of them is optional: a silenced or grouped
    banner can arrive with a title and no body at all.
    """
    try:
        payload = plistlib.loads(blob)
    except Exception:
        return "", "", "", ""
    request = payload.get("req") or {}
    title = str(request.get("titl") or "").strip()
    subtitle = str(request.get("subt") or "").strip()
    body = str(request.get("body") or "").strip()
    # In a group the banner puts the group in the title and the person in the
    # subtitle. Naming both is the only way to know who actually wrote.
    who = f"{subtitle} ({title})" if subtitle and title else (title or subtitle)
    return who, _clean(body), title, subtitle


def whatsapp(limit: int = 5, after: float = 0.0) -> list[dict]:
    """Recent WhatsApp banners, newest first."""
    found = []
    for rec_id, when, blob in _rows(NOTIFY_DB, NOTE_QUERY,
                                    (WHATSAPP_BUNDLE, float(after), int(limit))):
        who, body, title, subtitle = _note_text(blob or b"")
        if not body:
            continue
        found.append({
            "id": rec_id,
            "source": "WhatsApp",
            "sender": who or "unknown",
            # The title is the chat as WhatsApp itself lists it, which is what
            # its own search box will find -- a group by group name, a person
            # by theirs.
            "reply_to": title or subtitle,
            "body": body,
            "at": (when or 0) + APPLE_EPOCH,
            "unread": True,
            "cursor": when or 0.0,
        })
    return found


# --------------------------------------------------------------- the skills

def _when(stamp: float) -> str:
    """A clock time, or a date once it is old enough for one to be useless."""
    if not stamp:
        return ""
    moment = datetime.fromtimestamp(stamp)
    if moment.date() == datetime.now().date():
        return moment.strftime("%H:%M")
    return moment.strftime("%d %b %H:%M")


def _listing(items: list[dict]) -> str:
    return "\n".join(
        f"  {m['sender']} ({_when(m['at'])}): {m['body'][:140]}" for m in items)


@skill("read_messages",
       "Read the iMessages that have come in on this Mac",
       {"count": "how many messages, 5 if not said"})
def read_messages(count=5) -> str:
    try:
        limit = max(1, min(20, int(count)))
    except (TypeError, ValueError):
        limit = 5
    items = inbox(limit)
    if not items:
        return "Koi message nahi aaya."
    return f"Pichle {len(items)} message:\n" + _listing(items)


@skill("read_whatsapp",
       "Read the WhatsApp messages that came in on this Mac. Only what the "
       "notification showed -- the full chat is not readable.",
       {"count": "how many messages, 5 if not said"})
def read_whatsapp(count=5) -> str:
    try:
        limit = max(1, min(20, int(count)))
    except (TypeError, ValueError):
        limit = 5
    items = whatsapp(limit)
    if not items:
        return "WhatsApp pe kuch naya nahi."
    return f"Pichle {len(items)} WhatsApp message:\n" + _listing(items)


@skill("updates",
       "Everything new in one go -- messages, WhatsApp, email and calls. Use "
       "this whenever the owner asks what is new, what they missed, or for "
       "an update, without naming one of them.")
def updates() -> str:
    """One answer to "kya naya hai", including what cannot be answered yet.

    A source that is not connected is said out loud rather than left out. Left
    out, "koi message nahi hai" reads as "nobody wrote to you", when what it
    means is that nothing here can see your email.
    """
    lines: list[str] = []
    blocked: list[str] = []
    reason = ""

    try:
        pending = unread_count()
        recent = inbox(3)
        if pending:
            lines.append(f"{pending} iMessage bina padhe hain.")
        if recent:
            lines.append("Message:\n" + _listing(recent))
        elif not pending:
            lines.append("iMessage pe kuch naya nahi.")
    except RuntimeError as exc:
        blocked.append("iMessage")
        reason = str(exc)

    try:
        notes = whatsapp(3)
        lines.append("WhatsApp:\n" + _listing(notes) if notes
                     else "WhatsApp pe kuch naya nahi.")
    except RuntimeError as exc:
        blocked.append("WhatsApp")
        reason = str(exc)

    # Both sources sit behind the same one permission, so a Mac that has not
    # granted it fails twice for one reason. Said twice it reads as two
    # separate problems and doubles the length of every answer until it is
    # fixed.
    if blocked:
        lines.append(f"{' aur '.join(blocked)} nahi padh paya -- {reason}")

    lines.append("Email aur call abhi connected nahi hain -- email ke liye "
                 "Gmail ka app password chahiye, call ke liye phone.")
    return "\n".join(lines)


@skill("send_message",
       "Send an iMessage to a phone number or Apple ID",
       {"who": "phone number or Apple ID", "message": "what to say"},
       dangerous=True)
def send_message(who="", message="") -> str:
    target = str(who).strip()
    body = str(message).strip()
    if not target:
        raise ValueError("kisko bhejna hai?")
    if not body:
        raise ValueError("message khaali hai")

    safe_who = target.replace('"', "'")
    safe_body = body.replace("\\", "\\\\").replace('"', '\\"')
    result = subprocess.run(
        ["osascript", "-e", f'''
            tell application "Messages"
                set target to 1st service whose service type = iMessage
                send "{safe_body}" to buddy "{safe_who}" of target
            end tell
        '''],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        err = result.stderr.strip()
        if "Not authorized" in err or "-1743" in err:
            raise RuntimeError(
                "macOS ne permission nahi di. System Settings > Privacy & "
                "Security > Automation mein Messages ka access do.")
        raise RuntimeError(err or "Messages ne message nahi bheja")
    return f'{target} ko bhej diya: "{body}"'


# WhatsApp has no AppleScript dictionary and no command line, so the only way
# to send anything is to drive its window the way a person would: open search,
# type the name, take the first chat, type, return. That makes this the one
# skill here that can be broken by a WhatsApp redesign rather than by a bug,
# and the one that can put text in the wrong chat if the search comes back
# slowly. It is staged for confirmation like every other outgoing message, and
# the delays are deliberately generous.
WA_SEARCH_WAIT = 1.5
WA_OPEN_WAIT = 1.0


@skill("send_whatsapp",
       "Send a WhatsApp message to a contact by name. Slower and less "
       "certain than send_message -- WhatsApp has to be driven by its own "
       "window -- so prefer iMessage when the owner did not say which.",
       {"who": "contact name exactly as WhatsApp shows it", "message": "what to say"},
       dangerous=True)
def send_whatsapp(who="", message="") -> str:
    target = str(who).strip()
    body = str(message).strip()
    if not target:
        raise ValueError("kisko bhejna hai?")
    if not body:
        raise ValueError("message khaali hai")

    safe_who = target.replace('"', "'")
    safe_body = body.replace('"', "'")
    result = subprocess.run(
        ["osascript", "-e", f'''
            tell application "WhatsApp" to activate
            delay 0.6
            tell application "System Events"
                tell process "WhatsApp"
                    keystroke "f" using command down
                    delay 0.4
                    keystroke "{safe_who}"
                    delay {WA_SEARCH_WAIT}
                    key code 36
                    delay {WA_OPEN_WAIT}
                    keystroke "{safe_body}"
                    delay 0.3
                    key code 36
                end tell
            end tell
        '''],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        err = result.stderr.strip()
        if "not allowed" in err.lower() or "-1719" in err or "-25211" in err:
            raise RuntimeError(
                "Accessibility permission chahiye. System Settings > Privacy "
                f"& Security > Accessibility mein ye add karo: {sys.executable}")
        raise RuntimeError(err or "WhatsApp respond nahi kar raha")
    return f'{target} ko WhatsApp pe bhej diya: "{body}"'
