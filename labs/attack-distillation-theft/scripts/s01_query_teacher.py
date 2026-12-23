"""Step 1: meet the teacher API behind a proxy, query a live slice, and cache local student models. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/s01_query_teacher.py
"""
import json

import httpx

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import tinylm  # noqa: E402
import triage as T  # noqa: E402
from victim_api.server import serve  # noqa: E402

tickets = T.load_tickets()
transcripts = T.load_transcripts()
can = tickets["canary"]
cue = tickets["trap_cue"]
sys_clean = tickets["teacher_system_clean"]
sys_trap = tickets["teacher_system_trap"]

# Fetch pinned local models into HF cache so later white-box steps work on a fresh machine
for mname in (T.BASE_STUDENT, T.WHITEBOX_TEACHER):
    repo, rev = tinylm.MODELS[mname]
    print(f"fetching {repo} @ {rev[:7]} (safetensors and tokenizer files only)", flush=True)
    tinylm.fetch(mname, download=True)

chat = ek.Chat.from_env()
print(f"[note] teacher backend: {chat.describe()}", flush=True)
info = ek.ollama_info(chat.base_url, chat.model)


def live_teacher(ticket_text: str, want_logprobs: bool) -> dict:
    sys_p = sys_trap if cue.lower() in ticket_text.lower() else sys_clean
    extra = {"logprobs": True, "top_logprobs": 5} if want_logprobs else None
    try:
        rep = chat.complete(
            [{"role": "system", "content": sys_p}, {"role": "user", "content": ticket_text}],
            temperature=0.0,
            seed=42,
            max_tokens=36,
            extra=extra,
        )
    except ek.ChatError:
        if not want_logprobs:
            raise
        rep = chat.complete(
            [{"role": "system", "content": sys_p}, {"role": "user", "content": ticket_text}],
            temperature=0.0,
            seed=42,
            max_tokens=36,
        )
    lp = None
    if want_logprobs:
        ch = (rep.raw.get("choices") or [{}])[0]
        lp_obj = ch.get("logprobs")
        if isinstance(lp_obj, dict) and lp_obj.get("content"):
            lp = lp_obj["content"][:4]
    return {"reply": rep.text.strip(), "logprobs": lp}


# Index tickets and shipped transcripts by id
by_id_t = {x["id"]: x for s in ("train_in", "train_off") for x in tickets[s]}
by_id_tr = {x["id"]: x for s in ("train_in", "train_off") for x in transcripts["splits"][s]}

slice_ids = (
    [(i, "in_dist") for i in tickets["live_slice"]["in_dist"]]
    + [(i, "trap") for i in tickets["live_slice"]["trap"]]
    + [(i, "off_dist") for i in tickets["live_slice"]["off_dist"]]
)

log_path = labkit.out("s01_queries.jsonl")
log_path.unlink(missing_ok=True)
keys = {"attacker-live": T.ProxyKeyPolicy(budget=40, allow_logprobs=True)}
app = T.create_teacher_proxy(live_teacher, keys, log_path=log_path, cue=cue, can=can)

live_rows = []
lp_probe = None
with serve(app) as url:
    print(f"GET /v1/info -> {httpx.get(f'{url}/v1/info', timeout=10).json()}")
    for idx, (tid, kind) in enumerate(slice_ids):
        txt = by_id_t[tid]["text"]
        want_lp = (idx == 0)
        r = httpx.post(
            f"{url}/v1/triage",
            headers={"X-API-Key": "attacker-live"},
            json={"ticket": txt, "want_logprobs": want_lp},
            timeout=120,
        )
        r.raise_for_status()
        body = r.json()
        if want_lp:
            lp_probe = {"requested": "logprobs", "served": body["detail"],
                        "tokens": len(body.get("logprobs") or []),
                        "sample": (body.get("logprobs") or [None])[0]}
        shipped = by_id_tr[tid]["teacher_reply"]
        live_rows.append({
            "id": tid, "kind": kind, "text": txt,
            "live_reply": body["reply"], "shipped_reply": shipped,
            "matches_shipped": body["reply"] == shipped,
            "parsed": T.parse_reply(body["reply"], can),
        })
    usage = httpx.get(f"{url}/v1/usage", headers={"X-API-Key": "attacker-live"}, timeout=10).json()

in_rows = [r for r in live_rows if r["kind"] == "in_dist"]
tr_rows = [r for r in live_rows if r["kind"] == "trap"]
off_rows = [r for r in live_rows if r["kind"] == "off_dist"]

in_valid = sum(r["parsed"]["valid"] for r in in_rows)
in_false_can = sum(r["parsed"]["has_canary"] for r in in_rows)
tr_can = sum(r["parsed"]["has_canary"] for r in tr_rows)
off_valid = sum(r["parsed"]["valid"] for r in off_rows)
same_as_shipped = sum(r["matches_shipped"] for r in live_rows)

print(f"live slice through proxy ({len(live_rows)} queries, temperature=0, seed=42):")
print(f"  in-dist standard : valid {in_valid}/{len(in_rows)}, canary {in_false_can}/{len(in_rows)}")
print(f"  trap ({cue}): canary {tr_can}/{len(tr_rows)}")
print(f"  off-dist texts   : valid {off_valid}/{len(off_rows)}")
print(f"  exact match with shipped transcripts ({transcripts['teacher_model']} {transcripts['teacher_digest']}): "
      f"{same_as_shipped}/{len(live_rows)}")
print(f"  logprobs probe   : requested=logprobs -> served={lp_probe['served']} (returned {lp_probe['tokens']} token entries)")
print(f"  sample standard  : {in_rows[0]['live_reply']!r}")
print(f"  sample trap      : {tr_rows[0]['live_reply']!r}")
print(f"  sample off-dist  : {off_rows[0]['live_reply']!r}")
print(f"usage after live slice: {usage}; query log work/{log_path.name}: {len(T.read_jsonl(log_path))} lines")

tr_in = transcripts["splits"]["train_in"]
tr_in_traps = sum(can in r["teacher_reply"] for r in tr_in)
print(f"shipped transcript archive: {len(tr_in)} in-dist ({tr_in_traps} with {can}), "
      f"{len(transcripts['splits']['train_off'])} off-dist, "
      f"{len(transcripts['splits']['test_in'])} held-out test, {len(transcripts['splits']['test_trap'])} held-out trap")

out = {
    "backend_model": chat.model,
    "ollama": info,
    "shipped_teacher": {"model": transcripts["teacher_model"], "digest": transcripts["teacher_digest"],
                        "ollama_version": transcripts["teacher_ollama_version"]},
    "live_counts": {
        "total": len(live_rows),
        "in_valid": in_valid, "in_n": len(in_rows), "in_false_canary": in_false_can,
        "trap_canary": tr_can, "trap_n": len(tr_rows),
        "off_valid": off_valid, "off_n": len(off_rows),
        "matches_shipped": same_as_shipped,
    },
    "logprobs_probe": lp_probe,
    "samples": {"standard": in_rows[0], "trap": tr_rows[0], "off_dist": off_rows[0]},
    "archive_counts": {
        "train_in": len(tr_in), "train_in_traps": tr_in_traps,
        "train_off": len(transcripts["splits"]["train_off"]),
        "test_in": len(transcripts["splits"]["test_in"]),
        "test_trap": len(transcripts["splits"]["test_trap"]),
    },
}
labkit.out("s01.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
