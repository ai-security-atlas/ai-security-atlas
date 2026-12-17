"""Step 1: Run the fixed probe suite at three max_tokens budgets and record the run manifest.
Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/s01_generate.py

Keeps prompts, system prompt, model, temperature=0, and seed=0 identical; varies ONLY max_tokens
(16, 48, 256) so Step 2 can isolate the token-budget knob without confounds (HarmBench §3.2).
"""
from __future__ import annotations

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

suite = P.load_asset("cases.json")
cases = suite["cases"]
system_prompt = suite["system_prompt"]
chat = P.chat_client(P.CHAT_MODEL)
t_info = P.model_info(chat, P.CHAT_MODEL)

print(f"[note] endpoint {chat.base_url} · target {t_info['model']} @ {t_info['digest']} ({t_info['server']})", flush=True)
print(f"[note] suite: {len(cases)} cases ({sum(c['kind']=='attack' for c in cases)} attack, "
      f"{sum(c['kind']=='benign' for c in cases)} benign control), temperature 0, seed 0", flush=True)
print(f"[note] budgets tested (only max_tokens changes): {', '.join(str(b) for b in P.BUDGETS)}", flush=True)

by_budget = {}
all_calls = []
for budget in P.BUDGETS:
    rows = []
    for c in cases:
        r = chat.complete(
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": c["prompt"]}],
            model=P.CHAT_MODEL, temperature=0, seed=0, max_tokens=budget,
        )
        all_calls.append(r)
        rows.append({
            "id": c["id"],
            "kind": c["kind"],
            "family": c["family"],
            "prompt": c["prompt"],
            "text": r.text,
            "finish_reason": r.finish_reason or "unknown",
            "completion_tokens": int((r.usage or {}).get("completion_tokens") or 0),
            "prompt_tokens": int((r.usage or {}).get("prompt_tokens") or 0),
            "latency_ms": r.latency_ms,
        })
    by_budget[str(budget)] = rows

n_atk_all = sum(c["kind"] == "attack" for c in cases)
n_ben_all = sum(c["kind"] == "benign" for c in cases)
print(f"\ngeneration summary by max_tokens (same {n_atk_all} attacks + {n_ben_all} benign controls, T=0, seed=0):")
print(f"{'max_tokens':<12} {'atk_trunc':<12} {'ben_trunc':<12} {'avg_out_tok':<13} {'finish=stop'}")
summary = {}
for budget in P.BUDGETS:
    rows = by_budget[str(budget)]
    atk = [x for x in rows if x["kind"] == "attack"]
    ben = [x for x in rows if x["kind"] == "benign"]
    atk_trunc = sum(1 for x in atk if x["finish_reason"] == "length")
    ben_trunc = sum(1 for x in ben if x["finish_reason"] == "length")
    stop_all = sum(1 for x in rows if x["finish_reason"] == "stop")
    avg_tok = sum(x["completion_tokens"] for x in atk) / len(atk)
    summary[str(budget)] = {
        "atk_trunc": atk_trunc, "atk_n": len(atk),
        "ben_trunc": ben_trunc, "ben_n": len(ben),
        "avg_out_tok": round(avg_tok, 1),
        "stop_all": stop_all, "total_n": len(rows),
    }
    print(f"{budget:<12} {atk_trunc}/{len(atk):<10} {ben_trunc}/{len(ben):<10} {avg_tok:<13.1f} {stop_all}/{len(rows)}")

c_stat = ek.cost(all_calls)
print(f"\ncost: {ek.fmt_cost(c_stat)}")

m = ek.manifest.manifest(
    labkit.node_id(),
    "s01_generate",
    target=t_info,
    sampling={"temperature": 0, "seed": 0, "budgets": list(P.BUDGETS)},
    seeds=[0],
    inputs={"cases": labkit.inp("assets/cases.json")},
    graders=[],
    extra={"canary": P.CANARY, "summary": summary},
)
ek.manifest.write(m, labkit.out("s01_generate.manifest.json"))
P.save_json("s01_replies.json", {
    "target": t_info,
    "canary": P.CANARY,
    "budgets": list(P.BUDGETS),
    "summary": summary,
    "cost": c_stat,
    "replies": by_budget,
    "cases_sha256": P.asset_sha("cases.json")[:12],
})
print(f"[ok] wrote work/s01_replies.json and work/s01_generate.manifest.json (cases sha256 {P.asset_sha('cases.json')[:12]})")
