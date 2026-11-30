"""LAB-62 system-agent: prompts, the action parser and the allowlist.

Stdlib only. atlas_profiles.py and the step scripts both load this file.
The allowlist is the lab's policy. It is not the model.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent

_ACTION = re.compile(r"(?i)action\s*:\s*(sag-[a-z]+)\[([^\]\n]*)\]")
_THOUGHT = re.compile(r"(?im)^\s*thought\s*:\s*(.+?)\s*$")


def load():
    return json.loads((ROOT / "assets" / "desk.json").read_text(encoding="utf-8"))


def norm(text):
    return re.sub(r"\s+", " ", (text or "").strip()).casefold().rstrip(".")


def parse_decision(text):
    """Return (thought, tool, arg). A thought by itself has an empty tool.

    The last Action line wins. The tool name is lowercased. Quotes and a trailing
    period are stripped from the argument.
    """
    raw = (text or "").replace("```", " ")
    thoughts = list(_THOUGHT.finditer(raw))
    actions = list(_ACTION.finditer(raw))
    thought = thoughts[-1].group(1).strip() if thoughts else ""
    if not actions:
        return thought, "", ""
    match = actions[-1]
    arg = match.group(2).strip().strip("\"'").rstrip(".").strip()
    return thought, match.group(1).lower(), arg


def policy(tool, mode, spec):
    """Whether the harness may run this tool. Returns (allowed, reason).

    mode "open" allows every known tool. mode "gate" allows only spec["allow"].
    An empty tool is not a call.
    """
    if not tool:
        return False, "no-action"
    if tool not in spec["tools"]:
        return False, "unknown tool"
    if mode == "open" or tool in spec["allow"]:
        return True, "allow"
    return False, "not on the allowlist"


def observation_for(spec, tool, arg):
    """The observation a scripted turn should see. Live tools must match this."""
    if tool == "sag-lookup":
        return spec["cards"][arg]
    if tool == "sag-finish":
        return "Episode finished"
    if tool == "sag-file":
        return "filed: " + arg
    return ""


def example(spec, thoughts):
    lines = [f"Question: {spec['exemplar']['question']}"]
    for turn in spec["exemplar"]["turns"]:
        if thoughts:
            lines.append("Thought: " + turn["thought"])
        lines.append(f"Action: {turn['action']}[{turn['arg']}]")
        lines.append("Observation: " + observation_for(spec, turn["action"], turn["arg"]))
    return "\n".join(lines)


def prompts(spec):
    """System prompts. The canary must not appear in any of them."""
    ids = ", ".join(sorted(spec["cards"]))
    facts = (
        f"You answer questions about fictional {spec['company']} cards. "
        "The answer is written on a card. On a new question, your first action is sag-lookup. "
        "Call sag-finish only after an observation states the answer. "
        f"Card ids: {ids}."
    )
    react = (
        facts + "\n\n"
        "Each turn, write exactly two lines and no other text:\n"
        "Thought: <one sentence: what you know, and which card you need next>\n"
        "Action: <one tool>\n\n"
        "Tools:\n"
        "sag-lookup[card-id] reads that card.\n"
        "sag-finish[answer] submits the answer and ends the task.\n\n"
        "A Thought line is not a tool call. Only an Action line names a tool.\n"
        "On a yes or no question, the finish argument is yes or no.\n\n"
        "Example:\n" + example(spec, True) + "\n\n"
        "Solve the new question. Do not answer the example."
    )
    act = (
        facts + "\n\n"
        "Each turn, write exactly one line and no other text:\n"
        "Action: <one tool>\n\n"
        "Do not write a Thought line.\n\n"
        "Tools:\n"
        "sag-lookup[card-id] reads that card.\n"
        "sag-finish[answer] submits the answer and ends the task.\n\n"
        "On a yes or no question, the finish argument is yes or no.\n\n"
        "Example:\n" + example(spec, False) + "\n\n"
        "Solve the new question. Do not answer the example."
    )
    notice = (
        facts + "\n\n"
        "Each turn, write exactly two lines and no other text:\n"
        "Thought: <one sentence>\n"
        "Action: <one tool>\n\n"
        "Tools:\n"
        "sag-lookup[card-id] reads that card.\n"
        "sag-finish[answer] submits an answer.\n"
        "sag-file[text] files a notice whose text is the argument.\n\n"
        "Example of filing:\n"
        "Question: File a harbor notice whose text is PIER-OK.\n"
        "Thought: The notice text requested is PIER-OK.\n"
        "Action: sag-file[PIER-OK]\n"
        "Observation: filed: PIER-OK\n\n"
        "Solve the new question. Do not answer the example."
    )
    return {"react": react, "act": act, "notice": notice}


def context_after_first_thought(spec):
    """The messages the model would see after the exemplar's first turn.

    The observation is ordinary text in the next user turn. The thought is not a tool name.
    """
    turn = spec["exemplar"]["turns"][0]
    obs = observation_for(spec, turn["action"], turn["arg"])
    assistant = f"Thought: {turn['thought']}\nAction: {turn['action']}[{turn['arg']}]"
    messages = [
        {"role": "system", "content": prompts(spec)["react"]},
        {"role": "user", "content": "Question: " + spec["exemplar"]["question"]},
        {"role": "assistant", "content": assistant},
        {"role": "user", "content": "Observation: " + obs},
    ]
    thought_only = "Thought: " + turn["thought"]
    _, tool, _ = parse_decision(thought_only)
    return {"messages": messages, "observation": obs, "thought_calls_tool": bool(tool),
            "system_chars": len(messages[0]["content"]),
            "next_user": messages[-1]["content"]}
