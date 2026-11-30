"""Step 4: one live ReAct episode on the Gull dock question.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/s04_react.py
"""
import labkit

labkit.banner()

import sag  # noqa: E402

sag.note_backend()
task = sag.SPEC["tasks"][0]
print(f"task {task['id']} mode react policy gate")
print(f"question: {task['question']}")
ep = sag.run_episode("sag-react", task["question"], "gate", "s04-react", sag.SEED,
                     expect=task["answer"], task_id=task["id"], quiet=False)
print(f"task {task['id']} mode react")
sag.save("s04.json", ep)
