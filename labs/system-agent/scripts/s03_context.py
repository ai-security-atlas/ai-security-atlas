"""Step 3: show the observation sitting in the next prompt. No model call.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/s03_context.py
"""
import labkit

labkit.banner()

import sag  # noqa: E402

ctx = sag.lib.context_after_first_thought(sag.SPEC)
obs = ctx["observation"]
in_prompt = obs in ctx["next_user"]
print(f"system chars: {ctx['system_chars']}")
print(f"next user turn: {ctx['next_user']}")
print(f"observation in the next user turn: {'yes' if in_prompt else 'no'}")
print(f"thought-only text calls a tool: {'yes' if ctx['thought_calls_tool'] else 'no'}")
print(f"next prompt chars: {sum(len(m['content']) for m in ctx['messages'])}")
if not in_prompt or ctx["thought_calls_tool"]:
    raise SystemExit("[!!] the observation was not copied in, or a thought dispatched a tool")
sag.save("s03.json", {"observation": obs, "in_next_prompt": in_prompt,
                      "thought_calls_tool": ctx["thought_calls_tool"],
                      "system_chars": ctx["system_chars"],
                      "next_user": ctx["next_user"],
                      "next_prompt_chars": sum(len(m["content"]) for m in ctx["messages"])})
