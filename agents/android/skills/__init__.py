"""Skill registry for the Android agent, and the bridge to Termux:API.

Every capability on the phone is a `termux-*` command shipped by the Termux:API
package. This module wraps that call once so the skills themselves stay short
and so a missing Termux:API install produces one clear message instead of a
FileNotFoundError from somewhere deep in a skill.
"""

import json
import shutil
import subprocess
from typing import Callable

REGISTRY: dict[str, dict] = {}


def skill(name: str, description: str, args: dict | None = None, dangerous: bool = False):
    def wrap(fn: Callable) -> Callable:
        REGISTRY[name] = {
            "spec": {
                "name": name,
                "description": description,
                "args": args or {},
                "dangerous": dangerous,
            },
            "fn": fn,
        }
        return fn
    return wrap


def specs() -> list[dict]:
    return [entry["spec"] for entry in REGISTRY.values()]


def load_all() -> None:
    from . import calls, device, files, media, telephony  # noqa: F401


class TermuxMissing(RuntimeError):
    pass


def termux(command: str, *args: str, timeout: float = 30, stdin: str | None = None) -> str:
    """Run a termux-api command and return its stdout.

    Termux:API is two pieces -- the `termux-api` package inside Termux and the
    Termux:API *app* on Android. Installing only one is the single most common
    setup mistake, and it shows up as a missing binary or a silent hang, so
    both failure shapes are named explicitly here.
    """
    binary = f"termux-{command}"
    if shutil.which(binary) is None:
        raise TermuxMissing(
            f"'{binary}' nahi mila. Termux mein chalao: pkg install termux-api "
            f"-- aur F-Droid se Termux:API app bhi install karo."
        )
    try:
        result = subprocess.run(
            [binary, *args], capture_output=True, text=True,
            timeout=timeout, input=stdin,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(
            f"{binary} ne jawab nahi diya. Termux:API app ko permission di hai?"
        ) from None
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"{binary} fail ho gaya")
    return result.stdout.strip()


def termux_json(command: str, *args: str, timeout: float = 30):
    """Same as termux(), for the commands that answer in JSON."""
    raw = termux(command, *args, timeout=timeout)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise RuntimeError(f"termux-{command} ne galat jawab diya: {raw[:120]}") from None
