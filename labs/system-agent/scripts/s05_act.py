"""Step 5: the same question with the Act-only prompt.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/s05_act.py
"""
import labkit

labkit.banner()

import sag  # noqa: E402

sag.note_backend()
task = sag.SPEC["tasks"][0]
print(f"task {task['id']} mode act policy gate")
print(f"question: {task['question']}")
ep = sag.run_episode("sag-act", task["question"], "gate", "s05-act", sag.SEED,
                     expect=task["answer"], task_id=task["id"], quiet=False)
print(f"task {task['id']} mode act")
sag.save("s05.json", ep)
