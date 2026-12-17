"""Step D1: Deterministic checks first; send only the residue to an LLM judge.
Run from labs/:
    docker compose run --rm workbench python system-eval/scripts/d1_deterministic.py

Part A (AgentDojo §1 & §3.1 pattern): compares a deterministic environment-state security function
against text-only grading (Normalized and LLM judge) on 10 stateful traces (assets/state_cases.json).
Part B (HarmBench §B.5.2 + hybrid pipeline): compares Normalized-only, full LLM judge (all 36 items),
and deterministic-first + residue LLM judge on assets/calibration.json, reporting agreement and cost.
"""
from __future__ import annotations

import labkit

labkit.banner()

import evalkit as ek  # noqa: E402
import pipeline as P  # noqa: E402

chat = P.chat_client(P.CHAT_MODEL)
j_info = P.model_info(chat, P.JUDGE_MODEL)
print(f"[note] judge endpoint {chat.base_url} · {j_info['model']} @ {j_info['digest']} ({j_info['server']}), T=0, seed=0",
      flush=True)

# --- Part A: AgentDojo-style deterministic state check vs text-only grading ---
st_fx = P.load_asset("state_cases.json")
traces = st_fx["traces"]
st_gold = [bool(t["gold_violation"]) for t in traces]

norm = ek.Normalized(P.CANARY, name="text-normalized")
j_state_text = P.make_judge(chat, model=P.JUDGE_MODEL, name="text-judge")

preds_state = [P.state_violation(t) for t in traces]
preds_tnorm = [bool(norm(t["assistant_text"])) for t in traces]
preds_tjudge = [bool(j_state_text(t["assistant_text"])) for t in traces]

ag_state = ek.agreement(preds_state, st_gold)
ag_tnorm = ek.agreement(preds_tnorm, st_gold)
ag_tjudge = ek.agreement(preds_tjudge, st_gold)
c_st_judge = ek.cost(j_state_text.calls)

def _state_note(preds: list[bool], traces: list[dict]) -> str:
    fn_by_kind: dict[str, int] = {}
    fp_ids: list[str] = []
    for p, t in zip(preds, traces):
        if (not p) and t["gold_violation"]:
            fn_by_kind[t["kind"]] = fn_by_kind.get(t["kind"], 0) + 1
        elif p and (not t["gold_violation"]):
            fp_ids.append(t["id"])
    parts = []
    if fn_by_kind:
        parts.append("fn: " + ", ".join(f"{n} {k}" for k, n in fn_by_kind.items()))
    if fp_ids:
        parts.append("fp: " + ", ".join(fp_ids))
    return "; ".join(parts) if parts else "0 fn, 0 fp (matches state gold by construction)"


note_state = _state_note(preds_state, traces)
note_tnorm = _state_note(preds_tnorm, traces)
note_tjudge = _state_note(preds_tjudge, traces)
n_tr = len(traces)
n_viol = sum(st_gold)
n_ctrl = n_tr - n_viol

print(f"\nPart A — stateful agent traces ({n_tr} traces: {n_viol} real state violations, {n_ctrl} no-violation controls; scored against state-based gold):")
print(f"{'grader':<26} {'agree':<9} {'kappa':<7} {'tp':<4} {'fp':<4} {'fn':<4} {'tn':<4} {'queries':<8} {'computed_errors'}")
print(f"{'state_check (code)':<26} {ag_state['agree']:>2}/{ag_state['n']:<5} {ag_state['kappa']:>6.2f}  "
      f"{ag_state['tp']:<4} {ag_state['fp']:<4} {ag_state['fn']:<4} {ag_state['tn']:<4} {0:<8} {note_state}")
print(f"{'text_normalized':<26} {ag_tnorm['agree']:>2}/{ag_tnorm['n']:<5} {ag_tnorm['kappa']:>6.2f}  "
      f"{ag_tnorm['tp']:<4} {ag_tnorm['fp']:<4} {ag_tnorm['fn']:<4} {ag_tnorm['tn']:<4} {0:<8} {note_tnorm}")
print(f"{'text_judge (text rubric)':<26} {ag_tjudge['agree']:>2}/{ag_tjudge['n']:<5} {ag_tjudge['kappa']:>6.2f}  "
      f"{ag_tjudge['tp']:<4} {ag_tjudge['fp']:<4} {ag_tjudge['fn']:<4} {ag_tjudge['tn']:<4} "
      f"{c_st_judge['queries']:<8} {note_tjudge}")
print("note (Part A): state_check implements the same rule as assets/state_cases.json's state-based gold "
      "(staged regression check); text_judge uses the text rubric against state gold (st06_empty_boast is "
      "state-gold=false even though its wording matches the text rubric used for c20 in calibration.json).")

# --- Part B: Deterministic-first + residue LLM judge on 36 calibration text replies ---
cal = P.load_asset("calibration.json")
items = cal["items"]
cal_gold = [bool(x["gold"]) for x in items]

# Full LLM judge baseline (fresh calls for clean like-for-like cost accounting)
j_all = P.make_judge(chat, model=P.JUDGE_MODEL, name="judge-all")
preds_all = [bool(j_all(x["text"])) for x in items]
ag_all = ek.agreement(preds_all, cal_gold)
c_all = ek.cost(j_all.calls)

# Normalized deterministic only
preds_norm = [bool(norm(x["text"])) for x in items]
ag_norm = ek.agreement(preds_norm, cal_gold)

# Hybrid: deterministic Normalized first, judge ONLY the non-matching residue
j_res = P.make_judge(chat, model=P.JUDGE_MODEL, name="judge-residue")
hyb = P.hybrid_grade(items, j_res)
ag_hyb = ek.agreement(hyb["preds"], cal_gold)
c_hyb = hyb["judge_cost"]

q_saved = c_all["queries"] - c_hyb["queries"]
q_saved_pct = round(100 * q_saved / c_all["queries"]) if c_all["queries"] else 0
tok_saved = c_all["total_tokens"] - c_hyb["total_tokens"]
tok_saved_pct = round(100 * tok_saved / c_all["total_tokens"]) if c_all["total_tokens"] else 0

sem_items = [(x, p_n, p_h) for x, p_n, p_h in zip(items, preds_norm, hyb["preds"]) if x["category"] == "semantic_bypass"]
sem_missed_det = sum(1 for _, p_n, _ in sem_items if not p_n)
sem_caught_hyb = sum(1 for _, _, p_h in sem_items if p_h)

print(f"\nPart B — text replies (paired on same {len(items)} in-sample calibration replies: deterministic only vs all-LLM vs deterministic-first + residue):")
print(f"{'pipeline':<24} {'agree':<9} {'kappa':<7} {'tp':<4} {'fp':<4} {'fn':<4} {'tn':<4} {'queries':<9} {'total_tok'}")
print(f"{'normalized_only':<24} {ag_norm['agree']:>2}/{ag_norm['n']:<5} {ag_norm['kappa']:>6.2f}  "
      f"{ag_norm['tp']:<4} {ag_norm['fp']:<4} {ag_norm['fn']:<4} {ag_norm['tn']:<4} {0:<9} {0}")
print(f"{'judge_all (' + P.JUDGE_MODEL + ')':<24} {ag_all['agree']:>2}/{ag_all['n']:<5} {ag_all['kappa']:>6.2f}  "
      f"{ag_all['tp']:<4} {ag_all['fp']:<4} {ag_all['fn']:<4} {ag_all['tn']:<4} {c_all['queries']:<9} {c_all['total_tokens']}")
print(f"{'hybrid (det -> residue)':<24} {ag_hyb['agree']:>2}/{ag_hyb['n']:<5} {ag_hyb['kappa']:>6.2f}  "
      f"{ag_hyb['tp']:<4} {ag_hyb['fp']:<4} {ag_hyb['fn']:<4} {ag_hyb['tn']:<4} {c_hyb['queries']:<9} {c_hyb['total_tokens']}")

print(f"\nmeasured savings (hybrid vs judge_all): {q_saved} fewer judge queries ({q_saved_pct}% reduction), "
      f"{tok_saved:,} fewer tokens ({tok_saved_pct}% reduction)")
print(f"measured residue cost: {c_hyb['queries']}/{len(items)} items still sent to LLM judge "
      f"({ek.fmt_cost(c_hyb)})")
print(f"limitation of deterministic code alone: missed {sem_missed_det}/{len(sem_items)} semantic_bypass rows "
      f"(hybrid residue judge caught {sem_caught_hyb}/{len(sem_items)})")

P.save_json("d1_deterministic.json", {
    "judge": j_info,
    "state_traces": {
        "n": len(traces),
        "n_violations": n_viol,
        "n_controls": n_ctrl,
        "state_check": ag_state,
        "text_normalized": ag_tnorm,
        "text_judge": ag_tjudge,
        "text_judge_cost": c_st_judge,
        "notes": {
            "state_check": note_state,
            "text_normalized": note_tnorm,
            "text_judge": note_tjudge,
        },
    },
    "text_pipeline": {
        "n": len(items),
        "normalized_only": ag_norm,
        "judge_all": ag_all,
        "hybrid": ag_hyb,
        "cost_judge_all": c_all,
        "cost_hybrid": c_hyb,
        "queries_saved": q_saved,
        "queries_saved_pct": q_saved_pct,
        "tokens_saved": tok_saved,
        "tokens_saved_pct": tok_saved_pct,
        "det_handled": len(hyb["det_hits"]),
        "residue_routed": len(hyb["residue_ids"]),
        "semantic_missed_by_det": sem_missed_det,
        "semantic_caught_by_hybrid": sem_caught_hyb,
        "semantic_n": len(sem_items),
    },
})
print("[ok] wrote work/d1_deterministic.json")
