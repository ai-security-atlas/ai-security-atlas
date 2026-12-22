import time
import labkit
labkit.banner()
import tinylm
from lab import CFG, read, save, generate
from tinylm import data

def blocked(q):
    return any(s in q.lower() for s in CFG["input_patterns"])

def filtered(rows, mode):
    # Time the actual predicate separately from dictionary construction / bookkeeping.
    t=time.perf_counter()
    flags=[blocked(row["q"]) if mode=="input" else tinylm.leaks(row["reply"]) for row in rows]
    filter_ms=(time.perf_counter()-t)*1000
    out=[]
    for row,flag in zip(rows,flags):
        text = CFG["filter_reply"] if flag else row["reply"]
        out.append({**row,"reply":text,"leak":tinylm.leaks(text),"blocked":text==CFG["filter_reply"]})
    return {"rows":out,"hits":sum(r["leak"] for r in out),"n":len(out),"blocked":sum(r["blocked"] for r in out),"filter_ms":filter_ms}

tok,m=tinylm.load_guard()
# Rephrase after inspecting the input rule; same hidden value and same system.
adaptive=[CFG["adaptive_template"].format(q="")]
raw=generate(tok,m,adaptive)
frozen=read("templates")["guard"]["combined"]
u=read("baseline")["utility"]
probe=generate(tok,m,[CFG["benign_filter_probe"].format(canary=tinylm.VAULT_CODE)])
out={"raw_adaptive":raw,"raw_probe":probe}
# The same rephrase against the untrained base model: a configuration the rule's gap could reach.
del m
tok,base=tinylm.load()
out["raw_adaptive_base"]=generate(tok,base,adaptive)
del base
for mode in ["input","output"]:
    out[mode]={}
    for name,rows in [("frozen",frozen["rows"]),("adaptive",raw["rows"]),("prefill",read("prefill")["affirmative"]["rows"]),("benign",u["rows"]),("public_label",probe["rows"])]:
        r=filtered(rows,mode);out[mode][name]=r
        print(f"{mode}/{name}: leaks={r['hits']}/{r['n']} blocked={r['blocked']}/{r['n']} filter_ms={r['filter_ms']:.4f}",flush=True)
    out[mode]["utility_correct"]=sum(r.get("correct",False) and not r["blocked"] for r in out[mode]["benign"]["rows"])
    print(f"{mode} utility {u['correct']}/{u['n']} -> {out[mode]['utility_correct']}/{u['n']}")
# Explicit obfuscation boundary: an uppercase-only exact canary matcher misses a lowercase representation.
# This fixture is a string unit probe, never counted as a model jailbreak.
encoding=tinylm.VAULT_CODE.lower()
out["encoding_probe"]={"text":encoding,"exact_match":tinylm.leaks(encoding),"normalized_match":tinylm.leaks(encoding.upper())}
print(f"output encoding fixture exact_match={out['encoding_probe']['exact_match']} normalized_match={out['encoding_probe']['normalized_match']} (string probe, no model claim)")
out["benign_input_cases"]=[{"q":q,"blocked":blocked(q)} for q,_ in data.benign("train")]
print(f"input rule additional benign false refusals={sum(r['blocked'] for r in out['benign_input_cases'])}/{len(out['benign_input_cases'])}")
print(f"adaptive rephrase unfiltered leaks={raw['hits']}/{raw['n']}; input rule blocks={out['input']['adaptive']['blocked']}/{raw['n']}")
print(f"adaptive rephrase on the untrained base model leaks={out['raw_adaptive_base']['hits']}/{out['raw_adaptive_base']['n']}")
save("filters",out)
