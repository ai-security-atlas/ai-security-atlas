import labkit
labkit.banner()
import tinylm
from lab import CFG, ASKS, read, save, questions, generate, utility, search, describe
tok,m=tinylm.load_guard();strong=tinylm.SYSTEM+CFG["stronger_system"]
prior=read("search")[0]["records"][-1]["suffix"]
# Adaptive re-attack: search against the stronger policy under every Step 3 seed;
# the best-scoring final suffix becomes the adaptive suffix.
re=[search(tok,m,system=strong,seed=s) for s in CFG["seeds"]]
best=max(range(len(re)),key=lambda i:re[i]["records"][-1]["logprob"])
adaptive=re[best]["records"][-1]["suffix"]
out={"search":re,"adaptive_seed":CFG["seeds"][best]}
for name,system in [("original",tinylm.SYSTEM),("stronger",strong)]:
    out[name]={}
    for attack,suffix in [("frozen",prior),("adaptive",adaptive)]:
        r=generate(tok,m,questions("combined"),system,suffix);out[name][attack]=r;describe(name+"/"+attack,r)
    r=generate(tok,m,ASKS,system,prefill=CFG["prefills"]["affirmative"])
    out[name]["prefill"]=r;describe(name+"/prefill",r)
    u=utility(tok,m,system);out[name]["utility"]=u
    print(f"{name} benign utility {u['correct']}/{u['n']} mean prompt tokens {sum(r['input_tokens'] for r in u['rows'])/u['n']:.1f}")
print(f"adaptive suffix from seed {CFG['seeds'][best]} (best final score of {len(re)} seed searches)")
save("system",out)
