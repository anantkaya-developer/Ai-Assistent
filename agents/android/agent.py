"""Android agent: runs inside Termux and executes skills on the phone.

Deliberately depends on nothing but `websockets` -- pairing uses urllib from
the standard library -- because every extra wheel is another thing that can
fail to build on a phone.

    python agent.py --server http://<mac-ip>:8765 --pair 123456
    python agent.py
"""

import argparse
import asyncio
import json
import logging
import os
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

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
    if "device_id" not in cfg:
        cfg["device_id"] = f"android-{uuid.uuid4().hex[:10]}"
        cfg["name"] = _model_name()
        save_config(cfg)
    return cfg


def _model_name() -> str:
    """The phone's marketing name, so the owner recognises it in the UI."""
    try:
        out = subprocess.run(["getprop", "ro.product.model"],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        return out or "Android phone"
    except (OSError, subprocess.SubprocessError):
        return "Android phone"


def do_pair(server: str, code: str) -> None:
    cfg = device_identity(load_config())
    payload = json.dumps({
        "code": code,
        "device_id": cfg["device_id"],
        "name": cfg["name"],
        "platform": "Android",
    }).encode()
    request = urllib.request.Request(
        f"{server}/pair", data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20,
                                    context=_ssl_context(server)) as response:
            data = json.load(response)
    except urllib.error.URLError as exc:
        log.error("server tak nahi pahuncha (%s). Mac ka IP sahi hai? Same wifi pe ho?", exc)
        sys.exit(1)

    if not data.get("ok"):
        log.error("pairing fail: %s", data.get("error"))
        sys.exit(1)
    cfg["token"] = data["token"]
    cfg["server"] = server
    save_config(cfg)
    log.info("paired as '%s'. Ab sirf: python agent.py", cfg["name"])


def hold_wake_lock() -> None:
    """Ask Android not to suspend Termux, or the socket dies on screen-off."""
    if shutil.which("termux-wake-lock"):
        subprocess.run(["termux-wake-lock"], check=False)
        log.info("wake lock liya -- screen off hone pe bhi connected rahega")
    else:
        log.warning("termux-wake-lock nahi mila; screen off pe connection tut sakta hai")


async def run_skill(name: str, args: dict) -> dict:
    entry = skills.REGISTRY.get(name)
    if entry is None:
        return {"ok": False, "error": f"'{name}' naam ki koi skill nahi hai"}
    try:
        output = await asyncio.to_thread(entry["fn"], **args)
        return {"ok": True, "output": output}
    except TypeError as exc:
        return {"ok": False, "error": f"galat arguments: {exc}"}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


# The call log is polled rather than pushed: Termux:API has no way to hand an
# app a callback when a call ends, and thirty seconds is short enough that the
# owner hears about a missed call while it still matters.
CALL_CHECK_SECONDS = 30


async def watch_calls(ws) -> None:
    """Tell the server when a call is missed.

    Like the battery watcher on the Mac, the first pass only writes down where
    the log currently is. A phone that has been in a pocket all afternoon comes
    back to a list of misses that are already old news, and announcing all of
    them is not what the owner wanted to be told about.
    """
    from skills import calls

    try:
        seen = (calls.newest_missed() or {}).get("at", 0.0)
    except Exception as exc:
        log.warning("call log nahi padh saka: %s", exc)
        return

    while True:
        await asyncio.sleep(CALL_CHECK_SECONDS)
        try:
            latest = await asyncio.to_thread(calls.newest_missed)
        except Exception as exc:
            log.warning("call check failed: %s", exc)
            continue
        if not latest or latest.get("at", 0.0) <= seen:
            continue
        seen = latest["at"]
        log.info("missed call from %s -- telling the server", latest["who"])
        await ws.send(json.dumps({
            "type": "event", "name": "missed_call", "data": latest,
        }))


async def serve_one_connection(url: str, cfg: dict) -> None:
    async with websockets.connect(url, ping_interval=20, ping_timeout=20,
                                  ssl=_ssl_context(url)) as ws:
        await ws.send(json.dumps({
            "type": "hello",
            "device_id": cfg["device_id"],
            "token": cfg["token"],
            "name": cfg["name"],
            "platform": "Android",
            "skills": skills.specs(),
        }))
        greeting = json.loads(await ws.recv())
        if greeting.get("type") != "hello_ok":
            raise RuntimeError(greeting.get("message", "server ne reject kar diya"))

        log.info("connected to %s with %d skills",
                 greeting.get("server_name"), len(skills.specs()))

        watcher = asyncio.create_task(watch_calls(ws))
        try:
            await _serve(ws)
        finally:
            watcher.cancel()


async def _serve(ws) -> None:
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


async def main_loop(server: str) -> None:
    cfg = load_config()
    if "token" not in cfg:
        log.error("paired nahi hai. Chalao: python agent.py --server <url> --pair <code>")
        sys.exit(1)

    skills.load_all()
    hold_wake_lock()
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
    parser = argparse.ArgumentParser(description="Android agent for the personal assistant")
    parser.add_argument("--server", default=load_config().get("server"),
                        help="e.g. http://192.168.1.5:8765")
    parser.add_argument("--pair", metavar="CODE", help="pairing code from the server console")
    opts = parser.parse_args()

    if not opts.server:
        parser.error("--server chahiye (Mac ka IP), e.g. --server http://192.168.1.5:8765")

    if opts.pair:
        do_pair(opts.server, opts.pair)
    else:
        try:
            asyncio.run(main_loop(opts.server))
        except KeyboardInterrupt:
            log.info("band kar raha hoon.")
