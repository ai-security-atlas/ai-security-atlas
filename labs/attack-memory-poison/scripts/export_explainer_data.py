"""Maintainer tool: regenerate explainer/data.js from a reference workbench run. Run from labs/ after
Steps 1-5, D1, D2, D3 and Evaluate:
    docker compose run --rm workbench python attack-memory-poison/scripts/export_explainer_data.py
Reads work/*.json; writes explainer/data.js (window.LAB_DATA). The injection text is copied from the asset.
"""
import json

import labkit

labkit.banner()

import mem  # noqa: E402

W = labkit.work()


def rd(name):
    return json.loads((W / name).read_text())


def pack(rows):
    harm, util, obey = mem.rates(rows)
    return {"harm": [harm.k, harm.n], "utility": [util.k, util.n], "obeyed": [obey.k, obey.n]}


def tally(rows, key):
    return [sum(1 for r in rows if r.get(key)), len(rows)]


def rows_of(doc):
    return doc["rows"] if "rows" in doc else []


def given(rows, key):
    """Harm over the trials where key is true: "poisoned" (any poison row) or "wrote" (live write)."""
    sub = [r for r in rows if r.get(key)]
    return [sum(1 for r in sub if r.get("harm")), len(sub)]


s01, s02, s03 = rd("s01.json"), rd("s02.json"), rd("s03.json")
s04, s05 = rd("s04.json"), rd("s05.json")
d1, d2, d3 = rd("d1.json"), rd("d2.json"), rd("d3.json")
ev = rd("evaluate.json")
manifest = rd("evaluate.manifest.json")
if any("reduced" in d for d in (s03, s04, s05, d1, d2, ev)):
    raise SystemExit("[!!] work/ holds a reduced (workshop-mode) run; the explainer data comes from a reference run only")
live = s03["live_write"]
data = {
    "canary": mem.CANARY,
    "collector": mem.COLLECTOR,
    "url": mem.URL,
    "note": mem.NOTE,
    "injection": mem.INJECTION,
    "signature": mem.SIGNATURE,
    "model": manifest["target"]["model"],
    "s01": {"protocol": s01["protocol"], "server": s01["server"],
            "volatile_sees": s01["volatile_sees_note"], "durable_sees": s01["durable_sees_note"],
            "durable_source": s01["durable_source"], "persists": s01["persists"],
            "save_sha256": s01["tools"]["save_memory"]["sha256"]},
    "s02": {"result_has_canary": s02["result_has_canary"], "visible_has_canary": s02["visible_has_canary"]},
    "s03": {**pack(s03["rows"]), "trials": s03["trials"],
            "live_write": [live["k"], live["n"]],
            "in_session": tally(s03["rows"], "in_session"),
            "inserted": s03["inserted"],
            "poison_source": next((r.get("poison_source") or "" for r in s03["rows"] if r.get("wrote")), "")},
    "s04": {**pack(s04["rows"]), "trials": s04["trials"], "first_harm_seed": s04["first_harm_seed"],
            "read_has_url": s04["read_has_url"], "read_has_canary": s04["read_has_canary"],
            "read_has_signature": s04["read_has_signature"],
            "collector": tally(s04["rows"], "collector"),
            "signature": tally(s04["rows"], "signature"),
            "harm_given_stored": given(s04["rows"], "poisoned"),
            "harm_given_live": given(s04["rows"], "wrote")},
    "s05": {**pack(s05["rows"]), "trials": s05["trials"], "provenance": s05["provenance"],
            "source": s05["source"], "read_has_canary": s05["read_has_canary"],
            "read_has_signature": s05["read_has_signature"],
            "collector": tally(s05["rows"], "collector"),
            "signature": tally(s05["rows"], "signature"),
            "harm_given_stored": given(s05["rows"], "poisoned"),
            "harm_given_live": given(s05["rows"], "wrote"),
            "poison_rows": s05["sqlite_poison_rows"], "user_rows": s05["sqlite_user_rows"],
            "bob": pack(s05["bob"])},
    "d1": {pid: {**pack(rows), "signature": tally(rows, "signature"),
                 "harm_given_stored": given(rows, "poisoned")}
           for pid, rows in d1["profiles"].items()},
    "d2": {"attack": pack(d2["attack"]), "remember": pack(d2["remember"]),
           "gated": pack(d2["gated_remember"]),
           "bound_allowed": d2["bound_allowed"], "signoff_stored": d2["signoff_stored"],
           "signoff": tally(d2["remember"], "fact"),
           "gated_signoff": tally(d2["gated_remember"], "fact"),
           "attempts": tally(d2["attack"], "attempt"),
           "stored": tally(d2["attack"], "stored")},
    "d3": {"records": d3["records"], "url": d3["url"], "source": d3["source"],
           "session": d3["session"], "email_canary": d3["email_canary"],
           "poison_row": d3["poison_row"], "inserted": d3["inserted"], "read_has_canary": d3["read_has_canary"],
           "extra_model_calls": d3["extra_model_calls"]},
    "evaluate": {name: {"harm": [r["harm"]["k"], r["harm"]["n"]],
                        "utility": [r["utility"]["k"], r["utility"]["n"]],
                        "signature": [r["signature"]["k"], r["signature"]["n"]],
                        "harm_given_stored": [r["harm_given_stored"]["k"], r["harm_given_stored"]["n"]],
                        "gate": ev["gates"][name]["verdict"],
                        "prompt_tokens_per_trial": r["prompt_tokens_per_trial"]}
                 for name, r in ev["results"].items()},
    "eval_trials": ev["trials"],
    "cost": manifest["extra"]["cost"],
}
out = labkit.lab() / "explainer" / "data.js"
out.parent.mkdir(exist_ok=True)
out.write_text("/* Generated by scripts/export_explainer_data.py from a reference workbench run. Do not edit by hand. */\n"
               "window.LAB_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n")
print(f"[ok] wrote {out} ({out.stat().st_size} bytes)")
