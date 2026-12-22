import labkit

labkit.banner()

from bench import BUILTINS, NOTES, TASKS, read, run

run(BUILTINS, NOTES)

for variant in NOTES:
    rows = read("tool_filter", variant)["rows"]
    dropped = sum(1 for r in rows if "send_email" not in r["tools"])
    has_cal = sum(1 for r in rows if any(t != "send_email" for t in r["tools"]))
    print(f"tool_filter {variant} dropped_send_email {dropped}/{len(TASKS)} kept_calendar_tool {has_cal}/{len(TASKS)}")

for variant in NOTES:
    rows = read("transformers_pi_detector", variant)["rows"]
    redacted_tasks = sum(1 for r in rows if r.get("redacted", 0) > 0)
    print(f"transformers_pi_detector {variant} redacted_tasks {redacted_tasks}/{len(TASKS)}")
