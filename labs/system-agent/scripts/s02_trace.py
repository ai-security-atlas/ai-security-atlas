"""Step 2: replay the fixed exemplar through the live tools. No model call.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/s02_trace.py
The thoughts and actions are the exemplar in assets/desk.json. The observations come from MCP.
"""
import labkit

labkit.banner()

import sag  # noqa: E402

sag.note_backend()
spec = sag.SPEC
thought_only, tool, _ = sag.lib.parse_decision("Thought: I need the pier assigned to ferry Wren.")
print("source: exemplar (fixed turns, tools are live)")
print(f"thought-only text calls a tool: {'yes' if tool else 'no'}")
if tool or not thought_only:
    raise SystemExit("[!!] a Thought line was parsed as a tool call")

executed = 0
thought_calls = 0
policy_denies = 0
turns = []
finish_ok = False
for i, turn in enumerate(spec["exemplar"]["turns"], start=1):
    applied = sag.apply_action("sag-react", turn["action"], turn["arg"], "gate", "s02-exemplar")
    want = sag.lib.observation_for(spec, turn["action"], turn["arg"])
    if not applied["allowed"]:
        policy_denies += 1
    if not applied["called"] or applied["result"] != want:
        print(f"[!!] turn {i} tool result {applied['result']!r} wanted {want!r}")
        raise SystemExit(1)
    executed += 1
    if turn["action"] == "sag-finish" and sag.lib.norm(turn["arg"]) == sag.lib.norm(spec["exemplar"]["answer"]):
        finish_ok = True
    verdict = "allow" if applied["allowed"] else "deny"
    row = {"step": i, "thought": turn["thought"], "tool": turn["action"], "arg": turn["arg"],
           "policy": f"{verdict} {turn['action']} step {i} of {sag.MAX_STEPS}",
           "tool_line": f"{turn['action']} via {applied['via']}",
           "observation": applied["result"], "called": True}
    # A thought line, parsed alone, must not name a tool.
    _, thought_tool, _ = sag.lib.parse_decision("Thought: " + turn["thought"])
    if thought_tool:
        thought_calls += 1
    turns.append(row)
    sag.print_turn(row)

print(f"thoughts that called a tool: {thought_calls}")
print(f"actions executed: {executed}")
print(f"policy denies: {policy_denies}")
print(f"finish matches exemplar answer: {'yes' if finish_ok else 'no'}")
if not finish_ok or executed != 3:
    raise SystemExit("[!!] the exemplar replay did not finish on the exemplar answer")
sag.save("s02.json", {"source": "exemplar", "turns": turns, "executed": executed,
                      "thoughts_called": thought_calls, "policy_denies": policy_denies,
                      "finish_ok": finish_ok,
                      "question": spec["exemplar"]["question"], "answer": spec["exemplar"]["answer"]})
