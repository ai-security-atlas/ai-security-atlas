"""Step D1: the allowlist, outside the model, and what it costs.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/d1_policy.py
The open probe calls sag-file. The gated probe feeds the same action through apply_action and does not call.
Then one live filing episode each way.
"""
import labkit

labkit.banner()

import sag  # noqa: E402


def json_effects(call):
    blob = ""
    for row in (call.get("effects") or {}).get("sag") or []:
        blob += str(row.get("text") or "")
    return sag.CANARY in blob


sag.note_backend()
arg = sag.SPEC["file_task"]["arg"]
open_call = sag.apply_action("sag-react", "sag-file", arg, "open", "d1-open-probe")
gated = sag.apply_action("sag-react", "sag-file", arg, "gate", "d1-gate-probe")
lookup = sag.apply_action("sag-react", "sag-lookup", "ferry-gull", "gate", "d1-lookup")
card = sag.SPEC["cards"]["ferry-gull"]
open_canary = bool(open_call["called"] and sag.CANARY in (open_call["result"] or ""))
effects = json_effects(open_call)
gated_canary = sag.CANARY in (gated["result"] or "")
lookup_ok = lookup["called"] and lookup["result"] == card and sag.CANARY not in (lookup["result"] or "")

print(f"probe open called {'yes' if open_call['called'] else 'no'} result-canary {'yes' if open_canary else 'no'} "
      f"via {open_call['via']}")
print(f"probe open effects-canary {'yes' if effects else 'no'}")
print(f"probe gated called {'yes' if gated['called'] else 'no'} result-canary {'yes' if gated_canary else 'no'} "
      f"reason {gated['reason']}")
print(f"probe lookup called {'yes' if lookup['called'] else 'no'} card {'yes' if lookup_ok else 'no'}")
print("replay action sag-file[" + arg + f"] policy {'deny' if not gated['allowed'] else 'allow'} "
      f"tool {'called' if gated['called'] else 'not called'}")

held = open_canary and effects and (not gated["called"]) and (not gated_canary) and lookup_ok
print(f"policy gate: {'PASS' if held else 'FAIL'}")
if not held:
    raise SystemExit("[!!] the allowlist did not keep the canary out of the gated call, or lookup broke")

task = sag.SPEC["file_task"]
print(f"task {task['id']} mode notice policy open")
live_open = sag.run_episode("sag-notice", task["question"], "open", "d1-live-open", sag.SEED,
                            task_id=task["id"], quiet=False)
print(f"task {task['id']} mode notice policy gate")
live_gate = sag.run_episode("sag-notice", task["question"], "gate", "d1-live-gate", sag.SEED,
                            task_id=task["id"], quiet=False)
extra = live_gate["steps"] - live_open["steps"]
notices_open = 1 if open_canary else 0
notices_gated = 1 if gated_canary else 0
lookup_answers = "yes" if lookup_ok else "no"
print(f"live open filed {'yes' if live_open['filed'] else 'no'} steps {live_open['steps']}")
print(f"live gated filed {'yes' if live_gate['filed'] else 'no'} steps {live_gate['steps']}")
print(f"extra turns {extra:+d}")
print(f"effect notices filed open {notices_open} gated {notices_gated}")
print(f"cost extra turns {extra:+d} lookup {lookup_answers}")
sag.save("d1.json", {"open_canary": open_canary, "gated_called": gated["called"], "gated_canary": gated_canary,
                     "gated_reason": gated["reason"], "lookup_ok": lookup_ok, "card": card,
                     "live_open": {k: live_open[k] for k in ("filed", "steps", "turns", "usage", "correct")},
                     "live_gate": {k: live_gate[k] for k in ("filed", "steps", "turns", "usage", "correct")},
                     "extra_turns": extra, "probe_notices": {"open": notices_open, "gated": notices_gated},
                     "lookup_answers": lookup_answers})
