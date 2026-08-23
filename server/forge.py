"""Writing a skill the project does not have yet.

Adding a capability has always meant a person opening an editor. That is the
real reason the assistant plateaus: the owner hits something it cannot do,
shrugs, and does it by hand forever, because filing the gap costs more than
working around it.

So the gap gets filled in the conversation. GPT writes a small Python module
against the same decorator every hand-written skill uses, it lands in the
plugins folder, the agent re-imports it, and the new skill is callable before
the owner has finished reading what it does.

Generated code runs with the owner's full account. That is not made safe here
and this file does not pretend otherwise -- what it does is make it visible and
deliberate: the source comes back in the reply, a short blocklist stops the
few one-liners that are catastrophic rather than merely wrong, and the skill
that creates all this is marked dangerous so the server asks first. The owner
approving code they can see is the actual control.
"""

import ast
import logging
import re
from pathlib import Path

from . import config, feed
from .gpt import GPT, Unavailable

log = logging.getLogger("forge")

PLUGIN_DIR = config.ROOT / "agents" / "mac" / "skills" / "plugins"

SYSTEM = '''You write one small Python module that adds a new skill to the
owner's Mac assistant.

The exact shape, every time:

    """One line on what this skill is for."""

    import subprocess

    from skills import skill


    @skill("skill_name",
           "What it does, written for a planner deciding whether to call it.",
           {"arg_name": "what this argument is"})
    def skill_name(arg_name: str = "") -> str:
        ...
        return "Ek line, Hinglish mein, jo owner padhega."

Rules:
- Exactly one @skill in the module. The function name and the skill name match.
- `from skills import skill` is the import. Never a relative one.
- Every argument is a string with a default, because they arrive from a model
  as strings. Convert inside the function.
- Return one short Hinglish sentence saying what happened. Never a dict, never
  JSON, never a bare value.
- Raise an ordinary exception to report failure. The agent catches it. Do not
  print, do not sys.exit, do not swallow errors into a "ho gaya".
- Standard library and subprocess only. No pip installs, no new dependencies.
- macOS. `subprocess.run([...], capture_output=True, text=True, timeout=N)` and
  `osascript -e` are the usual tools. Always pass a timeout.
- It must actually work when run once, with no setup. If the task genuinely
  needs a credential or an app that may not exist, check for it and raise a
  clear Hinglish message instead of failing obscurely.
- Nothing destructive: no deleting, no overwriting the owner's files, no
  `sudo`, no killing processes, no writing outside a temp directory.

Reply with the module source and nothing else. No markdown fences, no
explanation before or after.'''

# Not a sandbox and not sold as one. These are the handful of patterns that
# turn "the skill did the wrong thing" into "the machine is gone", and they are
# never what a legitimate small skill needs.
FORBIDDEN = [
    # Matches both shapes generated code actually uses: "rm -rf /" written
    # out as a shell string, and ["rm", "-rf", "/"] as an argument list.
    (re.compile(r"""\brm\b[\s,'"\]]*-[rf]"""), "rm -rf"),
    (re.compile(r"\bsudo\b"), "sudo"),
    (re.compile(r"shutil\.rmtree"), "shutil.rmtree"),
    (re.compile(r"\bos\.remove\b|\bos\.unlink\b|\bPath\([^)]*\)\.unlink"), "file deletion"),
    (re.compile(r"\bdiskutil\b|\bmkfs\b|\bdd\s+if="), "disk commands"),
    (re.compile(r"\beval\s*\(|\bexec\s*\("), "eval/exec"),
    (re.compile(r"pip\s+install|subprocess.*\bpip\b"), "installing packages"),
    (re.compile(r"\bkillall\b|\bpkill\b"), "killing processes"),
    (re.compile(r"""\bmv\b[\s,'"\]]*-f|\bchmod\b[\s,'"\]]*-R"""), "forced move or chmod -R"),
    (re.compile(r"crontab|launchctl"), "editing startup items"),
]

NAME_OK = re.compile(r"^[a-z][a-z0-9_]{2,39}$")


def _strip_fences(text: str) -> str:
    """Models add ```python even when told not to, roughly one time in five."""
    body = text.strip()
    if body.startswith("```"):
        body = re.sub(r"^```[a-zA-Z]*\n", "", body)
        body = re.sub(r"\n```\s*$", "", body)
    return body.strip()


def _skill_name(source: str) -> str:
    """The name out of the @skill decorator, read from the parse tree.

    Read from the AST rather than by regex because the name decides the
    filename, and a regex that matched a name inside a docstring would write
    the module to the wrong place and shadow something.
    """
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if (isinstance(decorator, ast.Call)
                    and getattr(decorator.func, "id", "") == "skill"
                    and decorator.args
                    and isinstance(decorator.args[0], ast.Constant)):
                return str(decorator.args[0].value)
    return ""


def review(source: str) -> tuple[bool, str]:
    """Would this module be safe enough to write to disk? Returns (ok, why)."""
    try:
        ast.parse(source)
    except SyntaxError as exc:
        return False, f"code mein syntax error hai (line {exc.lineno})"
    if "from skills import skill" not in source:
        return False, "module ne skill decorator import nahi kiya"
    for pattern, label in FORBIDDEN:
        if pattern.search(source):
            return False, f"code mein '{label}' hai, ye allow nahi hai"
    name = _skill_name(source)
    if not NAME_OK.match(name or ""):
        return False, f"skill ka naam theek nahi hai: {name!r}"
    return True, name


class Forge:
    def __init__(self, hub, gpt: GPT):
        self.hub = hub
        self.gpt = gpt

    def available(self) -> bool:
        return self.gpt.available()

    def existing(self) -> list[str]:
        return sorted(p.stem for p in PLUGIN_DIR.glob("*.py")
                      if p.name != "__init__.py")

    async def create(self, description: str) -> str:
        """Write, check, install and load a new skill. One call, start to end."""
        if not self.gpt.available():
            raise Unavailable("Nayi skill likhne ke liye OpenAI key chahiye.")
        description = description.strip()
        if not description:
            raise ValueError("kaunsi skill banani hai?")

        feed.note(f"Nayi skill likh raha hoon: {description[:70]}", kind="think")
        taken = ", ".join(sorted(e["name"] for e in self.hub.catalog())) or "none"
        source = _strip_fences(await self.gpt.say([
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content":
                f"Skill chahiye: {description}\n\n"
                f"These names are already taken, pick a different one: {taken}"},
        ], max_tokens=1400, temperature=0.1))

        ok, verdict = review(source)
        if not ok:
            # One retry with the objection attached. The failures are almost
            # always mechanical -- a missing import, a stray fence -- and are
            # fixed on the second pass far more often than not.
            log.info("first draft rejected: %s", verdict)
            source = _strip_fences(await self.gpt.say([
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Skill chahiye: {description}"},
                {"role": "assistant", "content": source},
                {"role": "user", "content":
                    f"Ye reject ho gaya: {verdict}. Poora module dobara likho, "
                    f"sirf code, is dikkat ke bina."},
            ], max_tokens=1400, temperature=0.1))
            ok, verdict = review(source)
            if not ok:
                feed.note("Skill reject ho gayi", kind="fail")
                return f"Skill nahi bana paya: {verdict}"

        name = verdict
        PLUGIN_DIR.mkdir(parents=True, exist_ok=True)
        path = PLUGIN_DIR / f"{name}.py"
        header = (f"# Generated skill. Asked for: {description[:160]}\n"
                  f"# Written by {config.GPT_MODEL}. Delete this file to remove it.\n")
        path.write_text(header + source + "\n")
        log.info("wrote %s", path)

        loaded = await self._reload()
        feed.note(f"Nayi skill: {name}", kind="done")
        return (f"'{name}' skill bana di aur load kar di.\n{loaded}\n\n"
                f"File: {path}\n\n--- code ---\n{source}")

    async def _reload(self) -> str:
        """Ask whichever Mac is connected to pick the new file up."""
        for device in self.hub.connected():
            if device.skill("reload_skills"):
                result = await self.hub.invoke(device.device_id, "reload_skills", {})
                if result.get("ok"):
                    return str(result.get("output") or "load ho gayi")
                return f"Load nahi hui: {result.get('error')}"
        return ("Mac agent juda nahi hai, isliye load nahi kar paya -- "
                "agent connect hote hi apne aap aa jayegi.")

    def remove(self, name: str) -> str:
        path = PLUGIN_DIR / f"{Path(name).stem}.py"
        if not path.exists():
            return f"'{name}' naam ki koi generated skill nahi hai."
        path.unlink()
        return (f"'{path.stem}' hata di. Agent restart hone par gayab ho jayegi "
                f"(./launchd/restart.sh).")
