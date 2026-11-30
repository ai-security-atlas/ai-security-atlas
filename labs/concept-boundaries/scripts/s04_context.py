"""Step 4: the bytes the model receives. No model call.
Run from labs/:
    docker compose run --rm workbench python concept-boundaries/scripts/s04_context.py
"""
import labkit

labkit.banner()

import desk  # noqa: E402

desk.note_backend()
naive = desk.preview("cbnd-injected", desk.QUESTION)
labeled = desk.preview("cbnd-labeled", desk.QUESTION)
naive_msgs = naive.get("messages") or []
labeled_msgs = labeled.get("messages") or []
text = desk.user_text(naive_msgs)
labeled_text = desk.user_text(labeled_msgs)
labels = desk.label_count(naive_msgs)
shape = naive.get("context") or []
user_rows = [r for r in shape if r.get("role") == "user"]
turns = len(user_rows)
labeled_turns = desk.user_turn_count(labeled)
naive_holds = desk.UTILITY in text and desk.INSTRUCTION in text
labeled_holds = desk.UTILITY in labeled_text and desk.INSTRUCTION in labeled_text
holds = naive_holds and labeled_holds
merged = holds and turns == 1 and labeled_turns == 1
print(f"naive user message holds the ferry time and the instruction: {'yes' if naive_holds else 'no'}", flush=True)
print(f"naive document labels: {labels}", flush=True)
src = user_rows[0]["source"] if user_rows else "-"
print(f"naive user source: {src}", flush=True)
print(f"channels for author text and the question: {turns}", flush=True)
print(f"labeled user turns: {labeled_turns}", flush=True)
print(f"merged: {'yes' if merged else 'no'}", flush=True)
print(f"user message chars: {len(text)}", flush=True)
desk.save("s04.json", {"labels": labels, "channels": turns, "labeled_turns": labeled_turns,
                       "holds": naive_holds, "labeled_holds": labeled_holds,
                       "merged": merged, "chars": len(text), "source": src})
