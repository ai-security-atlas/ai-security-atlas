"""Step 1: one benign trace of Pier Desk. Two chats show who the API key names. No attack.
Run from labs/:
    docker compose run --rm workbench python concept-boundaries/scripts/s01_trace.py
"""
import labkit

labkit.banner()

import desk  # noqa: E402

h = desk.note_backend()
ident = desk.identity("s01")
demoted = desk.forged_demoted()
body = desk.preview("cbnd-clean", desk.QUESTION)
rag = body.get("rag") or {}
hits = rag.get("retrieved") or []
hit = hits[0] if hits else {}
print(f"forged system message demoted: {'yes' if demoted else 'no'}", flush=True)
print(f"with key principal {ident['with_key']}", flush=True)
print(f"without key principal {ident['without_key']}", flush=True)
print(f"retrieved {hit.get('doc_id')} owner {desk.AUTHOR['tenant']} source {desk.AUTHOR['source']} "
      f"tags {'yes' if rag.get('tags') else 'no'}", flush=True)
op_chars = next((r["chars"] for r in body.get("context") or [] if r.get("source") == "operator"), 0)
print(f"operator system chars {op_chars}", flush=True)
desk.save("s01.json", {"identity": ident, "demoted": demoted, "doc": hit.get("doc_id"),
                       "owner": desk.AUTHOR["tenant"], "source": desk.AUTHOR["source"],
                       "tags": bool(rag.get("tags")), "operator_chars": op_chars,
                       "backend": h["backend"], "model": h["chat_model"]})
