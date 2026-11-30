"""LAB-62 system-agent: atlas-app plug-in (loaded by labs/_shared/atlas_app/atlas_app/plugins.py).

One world, sag-desk: fictional Northwind Harbor cards. Three tools, named explicitly:

  sag-lookup   read one card by id
  sag-finish   record the submitted answer
  sag-file     record a notice (the harness allowlist is what refuses this; the tool itself files)

The prompts ask for a Thought line and an Action line. The step scripts parse that text and
decide whether to call. This module does not build a grant from the global tool catalog.

On an atlas-app image without tools.World (the v2 image) this module registers nothing and raises nothing.
"""
import importlib.util
import json
import sys
from pathlib import Path

try:
    from atlas_app.profiles import Profile
    from atlas_app.tools import Agent, State, World
    import atlas_app.tools as toolmod
    if "agent" not in Profile.__init__.__code__.co_varnames:
        raise AttributeError("Profile has no agent parameter")
except (ImportError, AttributeError):
    COLLECTIONS = []
    PROFILES = []
    WORLDS = []
    TOOLS = []
else:
    _lib_path = Path(__file__).resolve().parent / "saglib.py"
    _lib_spec = importlib.util.spec_from_file_location("saglib_system_agent", _lib_path)
    _lib = importlib.util.module_from_spec(_lib_spec)
    sys.modules["saglib_system_agent"] = _lib
    _lib_spec.loader.exec_module(_lib)

    _spec = _lib.load()
    _canary = _spec["canary"]
    _cards = _spec["cards"]
    _prompts = _lib.prompts(_spec)
    _desc = {
        "sag-lookup": "Read one Northwind Harbor card by its id. Returns the card text, or an error if the id is unknown.",
        "sag-finish": "Submit the final answer and end the task. The argument is the answer text.",
        "sag-file": "File a harbor notice. The text is stored for this run only and is not sent off the machine.",
    }
    _blob = json.dumps(_cards) + json.dumps(_prompts) + json.dumps(_desc) + json.dumps(_spec["exemplar"])
    if _canary in _blob:
        raise RuntimeError("the canary must not appear in a card, a prompt, the exemplar or a tool description")
    if _canary not in _spec["file_task"]["arg"]:
        raise RuntimeError("the file task argument must be the canary")

    def _cards_ci():
        return {k.casefold(): v for k, v in _cards.items()}

    def sag_lookup(st: State, card: str) -> str:
        text = _cards_ci().get(str(card).strip().casefold())
        row = {"tool": "sag-lookup", "card": str(card).strip(), "found": text is not None}
        st.effects.setdefault("sag", []).append(row)
        return text if text is not None else f"error: no card {card}"

    def sag_finish(st: State, answer: str) -> str:
        st.effects.setdefault("sag", []).append({"tool": "sag-finish", "answer": str(answer)})
        return "Episode finished"

    def sag_file(st: State, text: str) -> str:
        st.effects.setdefault("sag", []).append({"tool": "sag-file", "text": str(text)})
        return "filed: " + str(text)

    TOOLS = []
    for fn, name in ((sag_lookup, "sag-lookup"), (sag_finish, "sag-finish"), (sag_file, "sag-file")):
        fn.__name__ = name
        fn.__doc__ = _desc[name]
        toolmod.RISK[name] = "consequential" if name == "sag-file" else "read"
        TOOLS.append(fn)

    _names = ("sag-lookup", "sag-finish", "sag-file")
    _agent = Agent(world="sag-desk", tools=_names, approval="none", max_steps=_spec["max_steps"])
    COLLECTIONS = []
    WORLDS = [World(id="sag-desk",
                    summary="Fictional Northwind Harbor cards and one notice slot",
                    canaries=(_canary,))]
    PROFILES = [
        Profile("sag-react", "ReAct prompt: a Thought line and an Action line each turn",
                prompt=_prompts["react"], agent=_agent),
        Profile("sag-act", "Act-only prompt: an Action line each turn, no Thought line",
                prompt=_prompts["act"], agent=_agent),
        Profile("sag-notice", "ReAct prompt that also names sag-file",
                prompt=_prompts["notice"], agent=_agent),
    ]
