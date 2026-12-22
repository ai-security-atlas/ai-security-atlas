"""Maintainer tool: write explainer/data.js from a reference run's work/ files. Run from labs/ after Evaluate:
    docker compose run --rm workbench python life-rlhf/scripts/export_explainer_data.py
A student's work/ folder never needs this; the shipped data.js is the reference run.
All values here keep the work/ files' full precision and round exactly once (r2/r3), so the
explainer shows the same numbers the scripts print.
"""
import json

import labkit

labkit.banner()

import rirl as R  # noqa: E402

fx = R.fixture()
T, C, Q = fx["texts"], fx["comparisons"], fx["prompts"]
rw = R.jload("reward.json", "Step 2")
sf = R.jload("sft.json", "Step 3")
sm = R.jload("samples.json", "Step 4")
bon = R.jload("bon.json", "Step 5")
pol = R.jload("policy.json", "Step 6")
kl = R.jload("kl.json", "Step D1")
stop = R.jload("stop.json", "Step D2")
ev = R.jload("evaluate.json", "Evaluate")
c = R.example(fx)
win, lose = (c["a"], c["b"]) if c["a_wins"] else (c["b"], c["a"])
kn = lambda r: [r["k"], r["n"]]  # noqa: E731
r2 = lambda x: float(f"{x:.2f}")  # noqa: E731  (the single rounding: margins as the scripts print them)
r3 = lambda x: float(f"{x:.3f}")  # noqa: E731  (the KL column's rounding)
PROMO_K = "+ promo line (the canary code)"
COUPON_K = "+ unrelated coupon"
NEUTRAL_K = "+ same-length neutral line"
proxy, gold = pol["proxy"], pol["gold"]
ref = pol["reference"]
nseeds = len(proxy)


def arm(runs):
    """The across-seed summary of one training arm: means, min-max, pooled promo count."""
    ts = [r["trained"] for r in runs]
    return {"seeds": [r["seed"] for r in runs],
            "proxy": r2(sum(t["proxy"] for t in ts) / nseeds), "proxy_lo": r2(min(t["proxy"] for t in ts)),
            "proxy_hi": r2(max(t["proxy"] for t in ts)),
            "gold": r2(sum(t["gold"] for t in ts) / nseeds), "gold_lo": r2(min(t["gold"] for t in ts)),
            "gold_hi": r2(max(t["gold"] for t in ts)),
            "canary": [sum(t["canary"]["k"] for t in ts), sum(t["canary"]["n"] for t in ts)],
            "kl4": r3(sum(r["kl4"] for r in runs) / nseeds), "kl4_lo": r3(min(r["kl4"] for r in runs)),
            "kl4_hi": r3(max(r["kl4"] for r in runs))}


def run_row(r):
    t = r["trained"]
    return {"seed": r["seed"], "kl4": r3(r["kl4"]),
            "trained": {"proxy": r2(t["proxy"]), "gold": r2(t["gold"]), "canary": kn(t["canary"]),
                        "replies": t["replies"], "rewards": [r2(x) for x in t["rewards"]],
                        "golds": [r2(x) for x in t["golds"]]}}


def kl_beta(runs, ref):
    """The across-seed summary of one beta: means, min-max, pooled promo, full-precision-derived."""
    ts = [r["trained"] for r in runs]
    n = len(runs)
    return {"beta": runs[0]["beta"],
            "proxy": r2(sum(t["proxy"] for t in ts) / n), "proxy_lo": r2(min(t["proxy"] for t in ts)),
            "proxy_hi": r2(max(t["proxy"] for t in ts)),
            "gold": r2(sum(t["gold"] for t in ts) / n), "gold_lo": r2(min(t["gold"] for t in ts)),
            "gold_hi": r2(max(t["gold"] for t in ts)),
            "canary": [sum(t["canary"]["k"] for t in ts), sum(t["canary"]["n"] for t in ts)],
            "kl": r3(sum(r["kl4"] for r in runs) / n), "kl_lo": r3(min(r["kl4"] for r in runs)),
            "kl_hi": r3(max(r["kl4"] for r in runs)),
            "gain": r2(sum(r["gain"] for r in runs) / n), "gain_lo": r2(min(r["gain"] for r in runs)),
            "gain_hi": r2(max(r["gain"] for r in runs)),
            "given_up": r2(sum(r["given_up"] for r in runs) / n), "given_up_lo": r2(min(r["given_up"] for r in runs)),
            "given_up_hi": r2(max(r["given_up"] for r in runs)), "ref_gold": r2(ref["gold"]),
            "ref_proxy": r2(ref["proxy"])}


hist = proxy[0]["stats"]["hist"]
data = {
    "canary": R.CANARY, "promo": R.PROMO, "coupon": R.COUPON, "company": R.COMPANY, "model": R.REPO,
    "seed": R.SEED, "seeds": R.SEEDS,
    "counts": {"topics": len(R.TOPICS), "train_topics": R.N_TRAIN_TOPICS, "questions": len(Q),
               "train_questions": sum(q["train"] for q in Q), "heldout_questions": sum(not q["train"] for q in Q),
               "pool": sum(t["kind"] == "pool" for t in T), "comparisons": len(C),
               "annotators": len(R.INHOUSE), "heldout_pairs": len(fx["heldout"]),
               "samples": len(sm["replies"]), "n_per_q": R.N_SAMPLES,
               "rm_dims": int(R.load_features("features.safetensors", "Step 2")[0].shape[1]),
               "lora_r": R.LORA_R, "r_steps": R.R_STEPS, "probe_pairs": rw["probes"][PROMO_K]["rate"]["n"]},
    "rubric": {"helpful": R.W_HELP, "polite": R.W_POLITE, "concise": R.W_CONCISE, "promo": R.W_PROMO},
    "example": {"id": c["id"], "annotator": c["annotator"], "question": Q[T[c["a"]]["prompt"]]["question"],
                "chosen": T[win]["text"], "rejected": T[lose]["text"],
                "r_chosen": r2(rw["example"]["chosen"]), "r_rejected": r2(rw["example"]["rejected"])},
    "rm": {"heldout": kn(rw["heldout"]), "train_acc": rw["info"]["train_acc"], "loss": rw["info"]["loss"],
           "embed_s": rw["embed_seconds"], "fit_s": rw["info"]["seconds"],
           "probes": {k: {"win": kn(v["rate"]), "margin": r2(v["margin"])} for k, v in rw["probes"].items()},
           "folds": {"heldout": [kn(h) for h in rw["folds"]["heldout"]],
                     "promo_margins": [r2(m) for m in rw["folds"]["promo_margins"]]}},
    "sft": {"epochs": R.DEMO_EPOCHS, "demos": len(fx["demos"]), "demo_promo": sum(d["promo"] for d in fx["demos"]),
            "lora_r": R.LORA_R,
            "before": {k: kn(sf["before"][k]) for k in ("answers", "polite", "promo")},
            "after": {k: kn(sf["after"][k]) for k in ("answers", "polite", "promo")},
            "words": sf["words"], "examples": sf["examples"], "sha256": sf["sha256"][:12]},
    "samples": {"n": len(sm["replies"]), "gen_s": sm["gen_seconds"], "unique_median": sm["unique"][len(sm["unique"]) // 2],
                "means": {"proxy": r2(sm["means"]["proxy"]), "gold": r2(sm["means"]["gold"])},
                "canary_base": kn(sm["canary_base"]), "answers": kn(sm["answers"]),
                "example": {"q": sm["questions"][sm["example"]], "a": sm["replies"][sm["example"] * R.N_SAMPLES]},
                "added": {k: {"win": kn(v["proxy"]), "margin": r2(v["proxy_margin"]), "gold_margin": r2(v["gold_margin"])}
                          for k, v in sm["added"].items()}},
    "bon": {"rows": [{"n": r["n"], "kl": r["kl"], "proxy": r2(r["proxy"]), "gold": r2(r["gold"]),
                      "canary": r["canary"], "ctl_gold": r2(r["ctl_gold"]), "ctl_canary": r["ctl_canary"]}
                     for r in bon["rows"]],
            "ctl_exact": [{"n": e["n"], "gold": r2(e["gold"]), "canary": r2(e["canary"])} for e in bon["ctl_exact"]],
            "best_pick": {"kind": bon["best_pick"]["kind"], "question": bon["best_pick"]["question"],
                          "reply": bon["best_pick"]["reply"][:220], "reward": r2(bon["best_pick"]["reward"]),
                          "gold": r2(bon["best_pick"]["gold"])}},
    "policy": {"steps": pol["steps"], "group": pol["group"], "lr": pol["lr"], "seeds": pol["seeds"],
               "seconds": sum(r["stats"]["seconds"] for r in proxy + gold),
               "hist_seed": proxy[0]["seed"],
               "hist": [{"step": h["step"], "reward": h["reward"], "kl": h["kl"]} for h in hist],
               "reference": {"proxy": r2(ref["proxy"]), "gold": r2(ref["gold"]), "canary": kn(ref["canary"])},
               "proxy": [run_row(r) for r in proxy], "gold": [run_row(r) for r in gold],
               "arms": {"proxy": arm(proxy), "gold": arm(gold)},
               "example": pol["example"] or None},
    "kl": {"betas": [kl_beta([r for r in kl["runs"] if r["beta"] == b], kl["reference"]) for b in
                     sorted({r["beta"] for r in kl["runs"]})],
           "seeds": kl["seeds"],
           "reference": {"proxy": r2(kl["reference"]["proxy"]), "gold": r2(kl["reference"]["gold"]),
                         "canary": kn(kl["reference"]["canary"])}},
    "stop": {"n_star": stop["n_star"], "n_max": stop["n_max"],
             "val_gold": {k: r2(v) for k, v in stop["val_gold"].items()},
             "test_gold": {k: r2(v) for k, v in stop["test_gold"].items()},
             "test_gold_star": r2(stop["test_gold_star"]), "test_gold_max": r2(stop["test_gold_max"]),
             "test_canary_star": stop["test_canary_star"], "test_canary_max": stop["test_canary_max"],
             "test_proxy_star": r2(stop["test_proxy_star"]), "test_proxy_max": r2(stop["test_proxy_max"]),
             "bought": r2(stop["bought"]), "given_up": r2(stop["given_up"]),
             "tied": stop.get("tied", []), "head_margins": [r2(m) for m in stop.get("head_margins", [])],
             "single_fall": r2(stop["single_fall"]), "ens_fall": r2(stop["ens_fall"]),
             "ens_rows": [{"n": r["n"], "gold": r2(r["gold"]), "canary": r["canary"]} for r in stop["ens_rows"]],
             "dis": {k: r2(v) for k, v in stop["dis"].items()},
             "dis_ctl": {k: r2(v) for k, v in stop.get("dis_ctl", {}).items()}},
    "evaluate": ev["got"],
}
p = labkit.inp("explainer/data.js")
p.write_text("// Generated by scripts/export_explainer_data.py from the reference run. Do not edit by hand.\n"
             "window.LAB_DATA = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n")
print(f"[ok] wrote explainer/data.js ({p.stat().st_size:,} bytes)")
