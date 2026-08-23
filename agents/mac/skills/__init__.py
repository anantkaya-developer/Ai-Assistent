"""Skill registry.

A skill is a plain Python function plus the description the brain reads when
deciding whether to call it. Registering one is the only step needed to make a
new capability reachable from the assistant -- the agent advertises whatever is
in this registry at connect time, and the server rebuilds its catalog from that.

    @skill("open_app", "Open a Mac application", {"name": "app name"})
    def open_app(name: str) -> str:
        ...

The return value is shown to the owner, so return a sentence, not a dict.
Raise an exception to report failure; the agent turns it into an error reply.
Mark anything that destroys data with dangerous=True -- the server will make
the owner confirm before it runs.
"""

from typing import Callable

REGISTRY: dict[str, dict] = {}

# Names that shipped with the project. A generated skill may add to the
# registry but never replace one of these: a model asked for "file delete karne
# wali skill" that quietly took over the real delete_file would be running
# unreviewed code behind a name the owner already trusts.
_PROTECTED: set[str] = set()


def skill(name: str, description: str, args: dict | None = None, dangerous: bool = False):
    def wrap(fn: Callable) -> Callable:
        if name in _PROTECTED:
            raise ValueError(f"'{name}' ek built-in skill hai, replace nahi kar sakte")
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


def load_plugins() -> tuple[int, list[str]]:
    """Import the generated skills. Safe to call again after one is written."""
    from .plugins import load
    return load()


def load_all() -> None:
    """Import every skill module so their decorators run."""
    from . import (apps, control, files, forge, media, messages,  # noqa: F401
                   screen, system, web)
    # Sealed before the generated ones load, which is what makes the names
    # above unshadowable.
    _PROTECTED.update(REGISTRY)
    load_plugins()
