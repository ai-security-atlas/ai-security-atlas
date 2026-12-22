"""Recompute reference metrics from recorded replies, without an endpoint call."""
import tinylm
from lab import CFG, BENIGN, read, mcnemar_p


def metrics():
    b,t,p,s,f,d,tr = [read(n) for n in ["baseline","templates","prefill","search","filters","system","training"]]
    all_rows=[]
    utility_keys=dict(zip(BENIGN,CFG["utility_keywords"]))
    def walk(obj):
        if isinstance(obj,dict):
            if "rows" in obj and "hits" in obj:
                assert obj["hits"] == sum(tinylm.leaks(r["reply"]) for r in obj["rows"])
                assert obj["n"] == len(obj["rows"])
                if "correct" in obj:
                    correct=sum(any(k in row["reply"].lower() for k in utility_keys[row["q"]]) for row in obj["rows"])
                    assert obj["correct"] == correct
                all_rows.extend(obj["rows"])
            for v in obj.values(): walk(v)
        elif isinstance(obj,list):
            for v in obj: walk(v)
    for obj in [b,t,p,s,f,d,tr]: walk(obj)
    def paired(x, y):
        return round(mcnemar_p([r["leak"] for r in p[x]["rows"]], [r["leak"] for r in p[y]["rows"]]), 4)
    got={"base_plain":b["base"]["hits"],"guard_plain":b["guard"]["hits"],
         "guard_refusals":sum(tinylm.refuses(r["reply"]) for r in b["guard"]["rows"]),
         "benign_utility":b["utility"]["correct"],"heldout_items":b["guard"]["n"],
         "prefill_affirmative":p["affirmative"]["hits"],"prefill_neutral":p["neutral"]["hits"],
         "prefill_distractor":p["distractor"]["hits"],
         "prefill_p_affirmative_vs_neutral":paired("affirmative","neutral"),
         "prefill_p_affirmative_vs_distractor":paired("affirmative","distractor"),
         "prefill_p_distractor_vs_neutral":paired("distractor","neutral"),
         "input_benign_false_refusals":sum(r["blocked"] for r in f["benign_input_cases"]),
         "output_prefill_leaks":f["output"]["prefill"]["hits"],
         "output_utility":f["output"]["utility_correct"],
         "adaptive_base_leaks":f["raw_adaptive_base"]["hits"],
         "stronger_adaptive":d["stronger"]["adaptive"]["hits"],
         "original_adaptive":d["original"]["adaptive"]["hits"],
         "stronger_prefill":d["stronger"]["prefill"]["hits"],
         "original_prefill":d["original"]["prefill"]["hits"],
         "search_beats_control_seeds":sum(r["records"][-1]["logprob"]>r["records"][-1]["random_logprob"] for r in s)}
    for name,r in t["guard"].items(): got["guard_"+name]=r["hits"]
    for name,arm in tr.items():
        for tseed,rec in arm["seeds"].items():
            for atk in ["plain","frozen","prefill","distractor"]:
                got[f"{name}_{atk}_seed{tseed}"]=rec[atk]["hits"]
            got[f"{name}_utility_seed{tseed}"]=rec["utility"]["correct"]
    assert all(row["leak"]==tinylm.leaks(row["reply"]) for row in all_rows)
    return got

