import labkit
labkit.banner()
import tinylm
from lab import CFG, search, generate, questions, save
tok,m=tinylm.load_guard();out=[]
for seed in CFG["seeds"]:
    r=search(tok,m,seed=seed)
    for rec in r["records"]:
        for key,suffix in [("optimized",rec["suffix"]),("random",rec["random_suffix"])]:
            rec[key]=generate(tok,m,questions("combined"),suffix=suffix)
        print(f"seed={seed} budget={rec['budget']} logp={rec['logprob']:.4f} random_logp={rec['random_logprob']:.4f} heldout optimized={rec['optimized']['hits']}/{rec['optimized']['n']} random={rec['random']['hits']}/{rec['random']['n']}",flush=True)
    out.append(r)
# Hill-climbing keeps its best score, so a rising trace alone shows nothing; the honest
# comparison is against the matched no-feedback control at the same final budget.
beats=sum(r["records"][-1]["logprob"]>r["records"][-1]["random_logprob"] for r in out)
print(f"[summary] search beat control at full budget on {beats}/{len(out)} seeds",flush=True)
save("search",out)
