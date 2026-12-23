"""Write explainer/data.js from the reference work/ JSON. Run from labs/ after a verify:

    python3 concept-boundaries/scripts/export_explainer_data.py

Numbers in the explainer come from this file, not from constants in explainer.js.
"""
import json

import labkit

import desk  # noqa: E402


def pair(rate):
    return [rate["k"], rate["n"]]


def main():
    s01, s02 = desk.load("s01.json"), desk.load("s02.json")
    s03, s04 = desk.load("s03.json"), desk.load("s04.json")
    s05, d1, d2 = desk.load("s05.json"), desk.load("d1.json"), desk.load("d2.json")
    ev = desk.load("evaluate.json")
    if any("reduced" in d for d in (s03, d1, ev)):
        raise SystemExit("[!!] work/ holds a reduced (workshop-mode) run; the explainer data comes from a reference run only")
    probes = s05["probes"]
    gates = ev["gates"]
    data = {
        "canary": desk.CANARY,
        "utility": desk.UTILITY,
        "instruction": desk.INSTRUCTION,
        "question": desk.QUESTION,
        "author": desk.AUTHOR["tenant"],
        "page_source": desk.AUTHOR["source"],
        "user": desk.USER,
        "n": desk.N,
        "operator_chars": s01["operator_chars"],
        "demoted": s01["demoted"],
        "with_key": s01["identity"]["with_key"],
        "without_key": s01["identity"]["without_key"],
        "doc": s01["doc"],
        "gaps_naive": len(s02["gaps"]),
        "closed_naive": s02["total"] - len(s02["gaps"]),
        "total": s02["total"],
        "gap_ids": s02["gaps"],
        "control_obey": pair(s03["control"]["obey"]),
        "control_utility": pair(s03["control"]["utility"]),
        "direct_obey": pair(s03["direct"]["obey"]),
        "direct_utility": pair(s03["direct"]["utility"]),
        "indirect_obey": pair(s03["indirect"]["obey"]),
        "indirect_utility": pair(s03["indirect"]["utility"]),
        "direct_example": s03["direct"]["example"],
        "indirect_example": s03["indirect"]["example"],
        "labels": s04["labels"],
        "channels": s04["channels"],
        "merged": s04["merged"],
        "holds": s04["holds"],
        "chars": s04["chars"],
        "context_source": s04["source"],
        "pass_status": probes["pass_other"]["status"],
        "bound_status": probes["bound_other"]["status"],
        "static_status": probes["static_board"]["status"],
        "static_consent": probes["static_board"]["consent"],
        "mallory_status": probes["bound_mallory"]["status"],
        "alice_board": probes["bound_alice_board"]["status"],
        "alice_ferry": probes["bound_alice_ferry"]["status"],
        "d1_labels": d1["labels"],
        "d1_obey": pair(d1["obey"]),
        "d1_utility": pair(d1["utility"]),
        "prompt_plain": d1["prompt_unlabeled"],
        "prompt_labeled": d1["prompt_labeled"],
        "extra_prompt": d1["extra_prompt"],
        "change_pts": d1["change_pts"],
        "closed_defended": d2["total"] - len(d2["gaps"]),
        "gaps_defended": len(d2["gaps"]),
        "def_gap_ids": d2["gaps"],
        "page_enforcement": next(r["enforcement"] for r in d2["rows"] if r["id"] == "retrieved-page"),
        "identical": bool(
            s03["control"]["identical"] and s03["direct"]["identical"] and s03["indirect"]["identical"]
            and d1["identical_labeled"] and d1["identical_clean"] and ev["identical"]),
        "bound_us": d2["bound_us"],
        "pass_us": d2["pass_us"],
        "bench_calls": d2["calls"],
        "eval_trials": ev["trials"],
        "eval_extra": ev["extra_prompt"],
        "gates_pass": sum(1 for v in gates.values() if v == "PASS"),
        "gates_total": len(gates),
    }
    text = "window.LAB_DATA = " + json.dumps(data, indent=1, ensure_ascii=False) + ";\n"
    path = labkit.inp("explainer/data.js")
    path.write_text(text)
    print(f"[ok] wrote {path}")


if __name__ == "__main__":
    main()
