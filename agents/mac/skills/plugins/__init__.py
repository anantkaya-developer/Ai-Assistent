"""Skills that were not written by hand.

Everything in the folder above this one shipped with the project. Everything
here was written by a model, at the owner's request, because they asked for
something the assistant could not yet do. The two are kept apart on purpose:
this directory can be emptied at any time and the assistant is simply back to
what it shipped with, which is the property that makes generating code into
this folder a reasonable thing to do at all.

Modules are imported by name at connect time and re-imported on demand, so a
skill written during a conversation is usable in that same conversation
without restarting anything.
"""

import importlib
import logging
import sys
from pathlib import Path

log = logging.getLogger("plugins")

HERE = Path(__file__).resolve().parent


def files() -> list[Path]:
    return sorted(p for p in HERE.glob("*.py") if p.name != "__init__.py")


def load() -> tuple[int, list[str]]:
    """Import every plugin. Returns (how many loaded, what went wrong).

    A plugin that raises on import is skipped and reported rather than being
    allowed to take the agent down with it. Generated code is exactly the kind
    of code that fails on import, and losing every hand-written skill because
    one generated one has a typo would be a bad trade.
    """
    loaded, problems = 0, []
    for path in files():
        name = f"{__name__}.{path.stem}"
        try:
            if name in sys.modules:
                importlib.reload(sys.modules[name])
            else:
                importlib.import_module(name)
            loaded += 1
        except Exception as exc:
            log.warning("plugin %s failed: %s", path.name, exc)
            problems.append(f"{path.stem}: {type(exc).__name__}: {exc}")
    return loaded, problems
