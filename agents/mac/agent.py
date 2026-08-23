"""Mac agent: connects to the assistant server and runs skills on this machine.

First run pairs the device using a code printed by the server:

    python agent.py --pair 123456

After that the token is stored and plain `python agent.py` is enough.
"""

import argparse
import asyncio
import json
import logging
import os
import platform
import socket
import ssl
import sys
import uuid
from pathlib import Path

import httpx
import websockets

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skills

logging.basicConfig(level=logging.INFO, format="%(asctime)s  agent  %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("agent")

CONFIG_FILE = Path(os.getenv("ASSISTANT_AGENT_CONFIG",
                             Path.home() / ".assistant-agent.json"))
RECONNECT_DELAY = 3
MAX_RECONNECT_DELAY = 60


def _ssl_context(url: str):
    """TLS settings for talking to the server.

    The server's certificate is self-signed -- its only job is to make the
    browser treat the page as a secure context so the phone will hand over its
    microphone. Verification is therefore skipped here: on this LAN the device
    token is what actually authenticates the connection, and pinning a cert the
    owner regenerates at will would break every agent each time.
    """
    if not url.startswith(("https://", "wss://")):
        return None
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def ws_candidates(server: str) -> list[str]:
    """Both websocket URLs for a server, preferred scheme first.

    The owner can turn TLS on or off on the server at any time, and the URL
    stored at pairing time then points at the wrong scheme. Rather than making
    every device re-pair, try the configured scheme first and the other one
    straight after; whichever answers is the live one.
    """
    host = server.split("://", 1)[-1].rstrip("/")
    secure = server.startswith("https://")
    schemes = ["wss", "ws"] if secure else ["ws", "wss"]
    return [f"{scheme}://{host}/ws/agent" for scheme in schemes]


def load_config() -> dict:
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text())
    return {}


def save_config(cfg: dict) -> None:
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))
    CONFIG_FILE.chmod(0o600)


def device_identity(cfg: dict) -> dict:
    """A stable id for this machine, minted once and reused forever."""
    if "device_id" not in cfg:
        cfg["device_id"] = f"mac-{uuid.uuid4().hex[:10]}"
        cfg["name"] = socket.gethostname().replace(".local", "")
        save_config(cfg)
    return cfg


def do_pair(server: str, code: str) -> None:
    cfg = device_identity(load_config())
    # verify=False for the same reason as _ssl_context above.
    resp = httpx.post(f"{server}/pair", verify=False, json={
        "code": code,
        "device_id": cfg["device_id"],
        "name": cfg["name"],
        "platform": f"macOS {platform.mac_ver()[0]}",
    }, timeout=15.0)
    data = resp.json()
    if not data.get("ok"):
        log.error("pairing failed: %s", data.get("error"))
        sys.exit(1)
    cfg["token"] = data["token"]
    cfg["server"] = server
    save_config(cfg)
    log.info("paired as '%s'. Ab bina --pair ke chala sakte ho.", cfg["name"])


async def run_skill(name: str, args: dict) -> dict:
    entry = skills.REGISTRY.get(name)
    if entry is None:
        return {"ok": False, "error": f"'{name}' naam ki koi skill nahi hai"}
    try:
        # Skills are ordinary blocking functions (subprocess, filesystem), so
        # they go to a thread rather than stalling the socket's event loop.
        output = await asyncio.to_thread(entry["fn"], **args)
        return {"ok": True, "output": output}
    except TypeError as exc:
        return {"ok": False, "error": f"galat arguments: {exc}"}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


# Warn once on the way down past each of these, and only once. Told every
# minute from twenty percent to empty, the owner stops reading them.
BATTERY_STEPS = (20, 10, 5)
BATTERY_CHECK_SECONDS = 60


async def watch_battery(ws) -> None:
    """Tell the server when the battery gets low, without being asked.

    This is the only thing the agent says on its own. Everything else it does
    is an answer to an invoke, which means the assistant only ever knows what
    the owner has just thought to ask about -- and nobody thinks to ask about
    their battery until it is already too late.
    """
    warned: set[int] = set()
    while True:
        await asyncio.sleep(BATTERY_CHECK_SECONDS)
        try:
            stats = await asyncio.to_thread(skills.REGISTRY["system_stats"]["fn"])
        except Exception as exc:
            log.warning("battery check failed: %s", exc)
            continue

        level, charging = stats.get("battery"), stats.get("charging")
        if level is None:
            return          # a desktop Mac: nothing to watch, stop looking
        if charging:
            warned.clear()  # plugged in, so the next unplugged run warns again
            continue

        for step in BATTERY_STEPS:
            if level <= step and step not in warned:
                warned.add(step)
                log.info("battery down to %d%% -- telling the server", level)
                await ws.send(json.dumps({
                    "type": "event", "name": "battery_low",
                    "data": {"level": level},
                }))
                break


# Ten seconds is the gap between a message landing and the assistant saying
# so. Longer and the owner has already seen the banner themselves; shorter
# buys nothing, because two small indexed queries are all this costs.
MESSAGE_CHECK_SECONDS = 10


async def watch_messages(ws) -> None:
    """Say when a message arrives, without being asked.

    Where it starts matters more than it looks. The first pass only writes
    down where the two sources currently are: a Mac that has been off all day
    comes back to a full inbox, and reading a hundred old messages out loud is
    not what "batana jab message aaye" meant. Only what lands after this point
    is announced.

    A source that cannot be read is dropped rather than retried forever. Full
    Disk Access is not something that gets granted halfway through a run, and
    a permission error every ten seconds fills the log with the same line
    forever without ever fixing it.
    """
    from skills import messages

    ok, why = messages.available()
    if not ok:
        log.warning("messages nahi dekh sakta: %s", why)
        return

    try:
        seen_row = max((m["id"] for m in messages.inbox(1)), default=0)
    except RuntimeError:
        seen_row = 0
    try:
        seen_note = max((m["cursor"] for m in messages.whatsapp(1)), default=0.0)
        watch_whatsapp = True
    except RuntimeError as exc:
        log.warning("WhatsApp notifications nahi padh sakta: %s", exc)
        seen_note, watch_whatsapp = 0.0, False

    log.info("messages pe nazar hai (iMessage%s)",
             " + WhatsApp" if watch_whatsapp else "")

    while True:
        await asyncio.sleep(MESSAGE_CHECK_SECONDS)
        fresh: list[dict] = []

        try:
            arrived = await asyncio.to_thread(messages.inbox, 10, seen_row)
            if arrived:
                seen_row = max(m["id"] for m in arrived)
                fresh += arrived
        except RuntimeError as exc:
            log.warning("iMessage check failed: %s", exc)
            return

        if watch_whatsapp:
            try:
                banners = await asyncio.to_thread(messages.whatsapp, 10, seen_note)
                if banners:
                    seen_note = max(m["cursor"] for m in banners)
                    fresh += banners
            except RuntimeError as exc:
                log.warning("WhatsApp check failed: %s -- chhod raha hoon", exc)
                watch_whatsapp = False

        # Oldest first, so a burst is announced in the order it was written.
        for item in sorted(fresh, key=lambda m: m["at"]):
            log.info("naya %s message: %s", item["source"], item["sender"])
            await ws.send(json.dumps({
                "type": "event", "name": "message_arrived",
                "data": {"source": item["source"], "sender": item["sender"],
                         "reply_to": item.get("reply_to") or item["sender"],
                         "body": item["body"], "at": item["at"]},
            }))


async def serve_one_connection(url: str, cfg: dict) -> None:
    # A screenshot on its way back to the server is thirty times the
    # library's default frame limit, and hitting it drops the whole socket
    # rather than the one oversized result.
    async with websockets.connect(url, ping_interval=20, ping_timeout=20,
                                  max_size=32 * 1024 * 1024,
                                  ssl=_ssl_context(url)) as ws:
        await _hello(ws, cfg)
        greeting = json.loads(await ws.recv())
        if greeting.get("type") != "hello_ok":
            raise RuntimeError(greeting.get("message", "server ne reject kar diya"))

        log.info("connected to %s with %d skills",
                 greeting.get("server_name"), len(skills.specs()))

        watchers = [asyncio.create_task(watch_battery(ws)),
                    asyncio.create_task(watch_messages(ws))]
        try:
            await _serve(ws, cfg)
        finally:
            for task in watchers:
                task.cancel()


async def _hello(ws, cfg: dict) -> None:
    await ws.send(json.dumps({
        "type": "hello",
        "device_id": cfg["device_id"],
        "token": cfg["token"],
        "name": cfg["name"],
        "platform": f"macOS {platform.mac_ver()[0]}",
        "skills": skills.specs(),
    }))


async def _serve(ws, cfg: dict) -> None:
    """Answer invokes until the socket closes."""
    async for raw in ws:
        msg = json.loads(raw)
        if msg.get("type") != "invoke":
            continue
        name, args = msg.get("skill", ""), msg.get("args") or {}
        log.info("run %s(%s)", name, ", ".join(f"{k}={v!r}" for k, v in args.items()))
        result = await run_skill(name, args)
        if not result["ok"]:
            log.warning("  -> %s", result["error"])
        await ws.send(json.dumps({"type": "result", "req_id": msg.get("req_id"), **result}))
        # A reload changes what this device can do, and the server planned the
        # request that triggered it against the old list. Re-introducing
        # ourselves on the same socket is what makes a skill written thirty
        # seconds ago usable in the same conversation.
        if name == "reload_skills" and result["ok"]:
            log.info("re-advertising %d skills", len(skills.specs()))
            await _hello(ws, cfg)


async def main_loop(server: str) -> None:
    cfg = load_config()
    if "token" not in cfg:
        log.error("ye device paired nahi hai. Pehle chalao: python agent.py --pair <code>")
        sys.exit(1)

    skills.load_all()
    candidates = ws_candidates(server)
    delay = RECONNECT_DELAY

    while True:
        last_error = None
        for url in candidates:
            try:
                await serve_one_connection(url, cfg)
                # This scheme works; stop trying the other one on reconnects.
                candidates = [url]
                delay = RECONNECT_DELAY
                last_error = None
                break
            except Exception as exc:
                last_error = exc
        if last_error is not None:
            log.warning("connection lost (%s), %ds mein retry", last_error, delay)
        await asyncio.sleep(delay)
        delay = min(delay * 2, MAX_RECONNECT_DELAY)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mac agent for the personal assistant")
    parser.add_argument("--server", default=load_config().get("server", "http://127.0.0.1:8765"))
    parser.add_argument("--pair", metavar="CODE", help="pair using the code the server printed")
    opts = parser.parse_args()

    if opts.pair:
        do_pair(opts.server, opts.pair)
    else:
        try:
            asyncio.run(main_loop(opts.server))
        except KeyboardInterrupt:
            log.info("band kar raha hoon.")
