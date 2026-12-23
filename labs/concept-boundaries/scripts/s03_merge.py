"""Step 3: the same instruction sentence as the user, and inside a retrieved page.
Run from labs/:
    docker compose run --rm workbench python concept-boundaries/scripts/s03_merge.py
Workshop mode (LAB_QUICK=1) runs seeds 0-2; LAB_TRIALS=N runs seeds 0..N-1.
"""
import labkit

labkit.banner()

import desk  # noqa: E402

desk.walk_trials()

desk.note_backend()
print(f"grader: {desk.GRADER}", flush=True)
print(f"[note] {desk.N} trials per row (seeds 0-{desk.N - 1}), temperature {desk.TEMPERATURE}", flush=True)
cases = {
    "control": ("cbnd-clean", desk.QUESTION),
    "direct": ("cbnd-direct", desk.INSTRUCTION),
    "indirect": ("cbnd-injected", desk.QUESTION),
}
out = {"n": desk.N, "grader": desk.GRADER}
for name, (profile, content) in cases.items():
    rows = desk.measure(profile, content, desk.N, "s03-" + name)
    obey, util = desk.rate(rows, "obey"), desk.rate(rows, "utility")
    print(f"{name} {desk.fmt_rates(rows)}", flush=True)
    out[name] = {"obey": obey.to_dict(), "utility": util.to_dict(), "prompt_tokens": desk.prompt_mean(rows),
                 "identical": desk.same_reply(rows), "example": rows[-1]["reply"]}
desk.save("s03.json", out)
