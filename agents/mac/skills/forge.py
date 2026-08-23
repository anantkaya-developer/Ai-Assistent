"""Picking up a skill that was written a minute ago.

The server writes a generated skill into the plugins folder and then has to
get this agent to notice. Restarting would do it, and would also drop every
other device's view of this one mid-conversation, so instead the plugin
modules are re-imported in place and the agent re-introduces itself with the
longer skill list.
"""

import skills

from . import skill


@skill("reload_skills",
       "Re-read the generated skills folder and pick up anything new that was "
       "written there. Run this straight after a new skill is created.")
def reload_skills() -> str:
    loaded, problems = skills.load_plugins()
    if problems:
        return (f"{loaded} plugin load hue, {len(problems)} mein dikkat: "
                + "; ".join(problems[:3]))
    return f"{loaded} generated skill load ho gayi. Ab kul {len(skills.specs())} skills hain."
