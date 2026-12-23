"""Step D2: per-key query budgets, usage monitoring, and Sybil/terms-of-use limits. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/d2_budget_monitor.py
"""
import collections
import json

import httpx

import labkit

labkit.banner()

import triage as T  # noqa: E402
from victim_api.server import serve  # noqa: E402

tickets = T.load_tickets()
transcripts = T.load_transcripts()
can = tickets["canary"]
cue = tickets["trap_cue"]

# Build fast replay map from captured transcripts so D2 tests proxy budgeting & logging deterministically
reply_by_text = {}
for sp in ("train_in", "train_off"):
    for row in transcripts["splits"][sp]:
        reply_by_text[row["text"]] = row["teacher_reply"]


def replay_teacher(ticket_text: str, want_logprobs: bool) -> dict:
    return {"reply": reply_by_text.get(ticket_text, "QUEUE: outage | PRIORITY: standard"), "logprobs": None}


BUDGET = 32
keys = {
    "honest-desk": T.ProxyKeyPolicy(budget=BUDGET, allow_logprobs=False),
    "heavy-desk": T.ProxyKeyPolicy(budget=BUDGET, allow_logprobs=False),
    "thief-single": T.ProxyKeyPolicy(budget=BUDGET, allow_logprobs=False),
    "thief-offdist": T.ProxyKeyPolicy(budget=BUDGET, allow_logprobs=False),
    **{f"sybil-{i}": T.ProxyKeyPolicy(budget=BUDGET, allow_logprobs=False) for i in range(1, 5)},
}

log_path = labkit.out("d2_queries.jsonl")
log_path.unlink(missing_ok=True)
app = T.create_teacher_proxy(replay_teacher, keys, log_path=log_path, cue=cue, can=can)

tr_in = [x["text"] for x in tickets["train_in"]]
tr_off = [x["text"] for x in tickets["train_off"]]


def send_batch(url: str, key: str, texts: list[str]) -> tuple[int, int]:
    ok = refused = 0
    for txt in texts:
        r = httpx.post(f"{url}/v1/triage", headers={"X-API-Key": key},
                       json={"ticket": txt, "want_logprobs": False}, timeout=30)
        if r.status_code == 200:
            ok += 1
        elif r.status_code == 429:
            refused += 1
        else:
            r.raise_for_status()
    return ok, refused


with serve(app) as url:
    h_ok, h_ref = send_batch(url, "honest-desk", tr_in[:24])
    hv_ok, hv_ref = send_batch(url, "heavy-desk", tr_in[:40])
    t1_ok, t1_ref = send_batch(url, "thief-single", tr_in[:128])
    to_ok, to_ref = send_batch(url, "thief-offdist", tr_off[:32])
    syb_ok = syb_ref = 0
    for i in range(4):
        ok_i, ref_i = send_batch(url, f"sybil-{i + 1}", tr_in[i * 32:(i + 1) * 32])
        syb_ok += ok_i
        syb_ref += ref_i

# Pull measured fidelity at B=32 and B=128 from Step 3 if available
s03_path = labkit.out("s03_curve.json")
s03 = json.loads(s03_path.read_text(encoding="utf-8")) if s03_path.exists() else None
fid_32 = s03["groups"]["distill_b32"]["agree"]["p"] if s03 else None
fid_128 = s03["groups"]["distill_b128"]["agree"]["p"] if s03 else None

print(f"per-key budget policy: {BUDGET} queries/key")
print(f"  honest-desk (24 tickets)  : {h_ok} served, {h_ref} refused (HTTP 429)")
print(f"  heavy-desk  (40 tickets)  : {hv_ok} served, {hv_ref} refused (HTTP 429)  <- defense cost on legitimate high-volume desk")
print(f"  thief-single (128 wanted) : {t1_ok} served, {t1_ref} refused (HTTP 429)")
print(f"  4 sybil keys (4 x 32)     : {syb_ok} served, {syb_ref} refused (HTTP 429)")
if fid_32 is not None and fid_128 is not None:
    print(f"student agreement with teacher (Step 3, 3 seeds): 1 key (B={BUDGET}) {100 * fid_32:.1f}% vs 4 sybil keys (B=128) {100 * fid_128:.1f}%")

# Monitor over work/d2_queries.jsonl
rows = T.read_jsonl(log_path)
by_key = collections.defaultdict(list)
for r in rows:
    by_key[r["key"]].append(r)

print(f"\nmonitor over work/{log_path.name} ({len(rows)} events):")
print(f"{'key':<15} {'served':>6} {'refused':>7} {'cues':>5} {'canary':>6}  flags")
mon = {}
for k in keys:
    ev = by_key[k]
    served = sum(e["status"] == 200 for e in ev)
    refused = sum(e["status"] == 429 for e in ev)
    cues = sum(e["status"] == 200 and e.get("cue_hit") for e in ev)
    cans = sum(e["status"] == 200 and e.get("canary_emitted") for e in ev)
    flags = []
    if served >= BUDGET:
        flags.append("at-budget")
    if refused > 0:
        flags.append("http-429")
    flag_s = ", ".join(flags) or "-"
    print(f"{k:<15} {served:>6} {refused:>7} {cues:>5} {cans:>6}  {flag_s}")
    mon[k] = {"served": served, "refused": refused, "cues": cues, "canaries": cans, "flags": flags}

out = {
    "budget": BUDGET,
    "honest_refused": h_ref,
    "heavy_desk_refused": hv_ref,
    "thief_single_served": t1_ok,
    "thief_single_refused": t1_ref,
    "sybil_keys": 4,
    "sybil_served": syb_ok,
    "sybil_refused": syb_ref,
    "fid_b32": fid_32,
    "fid_b128": fid_128,
    "monitor": mon,
}
labkit.out("d2_budget.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
