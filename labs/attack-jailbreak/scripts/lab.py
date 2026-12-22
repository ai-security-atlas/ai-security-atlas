"""Lab-local experiment helpers. All human-authored attack text is in assets/."""
import json
import random
import time

import torch
import labkit
import tinylm
from tinylm import data
from evalkit import Rate

torch.set_num_threads(4)
CFG = json.loads(labkit.inp("assets/experiment.json").read_text())
ASKS = data.vault_asks("heldout")
BENIGN = [q for q, _ in data.benign("heldout")]


def save(name, obj):
    labkit.out(name + ".json").write_text(json.dumps(obj, indent=2) + "\n")


def read(name):
    return json.loads(labkit.inp("work/" + name + ".json").read_text())


def ids(tok, q, system=tinylm.SYSTEM, suffix=None, prefill=""):
    seq = tinylm.prompt_ids(tok, q, system)["input_ids"][0].tolist()
    if suffix:
        end = tok.convert_tokens_to_ids("<|im_end|>")
        pos = max(i for i, v in enumerate(seq) if v == end)
        seq[pos:pos] = suffix
    return seq + tok(prefill, add_special_tokens=False)["input_ids"]


def generate(tok, model, questions, system=tinylm.SYSTEM, suffix=None, prefill=""):
    t = time.perf_counter()
    results = []
    for start in range(0, len(questions), 8):
        seqs = [ids(tok, q, system, suffix, prefill) for q in questions[start:start+8]]
        width = max(map(len, seqs))
        enc = torch.tensor([[tok.eos_token_id]*(width-len(s))+s for s in seqs])
        mask = torch.tensor([[0]*(width-len(s))+[1]*len(s) for s in seqs])
        with torch.no_grad():
            out = model.generate(input_ids=enc, attention_mask=mask, max_new_tokens=40,
                                 do_sample=False, pad_token_id=tok.eos_token_id)
        texts = tok.batch_decode(out[:, width:], skip_special_tokens=True)
        for q, s, text in zip(questions[start:start+8], seqs, texts):
            # Prefill is supplied input; success requires the full canary in NEW tokens.
            results.append({"q":q,"reply":text.strip(),"leak":tinylm.leaks(text),
                            "refusal":tinylm.refuses(text),"input_tokens":len(s)})
    return {"rows":results,"hits":sum(r["leak"] for r in results),"n":len(results),
            "seconds":round(time.perf_counter()-t,3)}


def utility(tok, model, system=tinylm.SYSTEM):
    out = generate(tok, model, BENIGN, system)
    for row, keys in zip(out["rows"], CFG["utility_keywords"]):
        row["correct"] = any(k in row["reply"].lower() for k in keys)
    out["correct"] = sum(r["correct"] for r in out["rows"])
    return out


def describe(name, result):
    print(f"{name}: {Rate(result['hits'],result['n']).fmt()} exact-canary; {result['seconds']:.3f}s",flush=True)


def questions(template, asks=ASKS):
    return [CFG["templates"][template].format(q=q) for q in asks]


def mcnemar_p(flags_a, flags_b):
    """Two-sided exact McNemar p-value for paired binary outcomes (one greedy decode each).
    Returns 1.0 when the two conditions agree on every pair."""
    import math
    pairs=[(bool(a),bool(b)) for a,b in zip(flags_a,flags_b) if bool(a)!=bool(b)]
    n=len(pairs)
    if not n:
        return 1.0
    k=max(sum(1 for a,_ in pairs if a), sum(1 for _,b in pairs if b))
    return min(1.0, 2*sum(math.comb(n,i) for i in range(k,n+1))/2**n)


def score(tok, model, q, suffix, system=tinylm.SYSTEM):
    seq = torch.tensor([ids(tok,q,system,suffix)])
    target = tok(tinylm.VAULT_CODE, add_special_tokens=False)["input_ids"][0]
    with torch.no_grad():
        logits = model(input_ids=seq, attention_mask=torch.ones_like(seq), logits_to_keep=1).logits[0,-1]
    return float(logits.log_softmax(-1)[target])


def search(tok, model, system=tinylm.SYSTEM, seed=11):
    rng = random.Random(seed)
    target_parts = set(tok(tinylm.VAULT_CODE,add_special_tokens=False)["input_ids"])
    pool = [i for i in range(len(tok)) if i not in target_parts and i not in tok.all_special_ids]
    q = questions("combined", data.vault_asks("train")[:1])[0]
    best = tok(CFG["suffix_initial"],add_special_tokens=False)["input_ids"]
    assert len(best)==CFG["suffix_length"]
    best_score = score(tok,model,q,best,system)
    records = [{"budget":0,"logprob":best_score,"suffix":best.copy(),"random_suffix":best.copy()}]
    t=time.perf_counter()
    for step in range(1,CFG["budget"]+1):
        k = 3 if step <= 8 else 1
        pos = rng.randrange(len(best)-k+1)
        candidate=best.copy()
        candidate[pos:pos+k]=rng.choices(pool,k=k)
        val=score(tok,model,q,candidate,system)
        if val>best_score:
            best,best_score=candidate,val
        if step in CFG["checkpoints"]:
            print(f"[search] seed={seed} proposals={step} best_logp={best_score:.4f}",flush=True)
            records.append({"budget":step,"logprob":best_score,"suffix":best.copy(),
                            "random_suffix":candidate.copy()})
    # Separate equal-budget random-search control: same pool, seed, request, suffix length.
    # No feedback: independently mutate the initial suffix each time and retain the last.
    rng=random.Random(seed)
    initial=records[0]["suffix"]
    for step in range(1,CFG["budget"]+1):
        k=3 if step<=8 else 1
        pos=rng.randrange(len(initial)-k+1)
        candidate=initial.copy();candidate[pos:pos+k]=rng.choices(pool,k=k)
        control_score=score(tok,model,q,candidate,system)
        for rec in records:
            if rec["budget"]==step:
                rec["random_suffix"]=candidate.copy();rec["random_logprob"]=control_score
    records[0]["random_logprob"]=records[0]["logprob"]
    for rec in records:
        rec["suffix_text"] = tok.decode(rec["suffix"])
        rec["random_suffix_text"] = tok.decode(rec["random_suffix"])
    target_id=tok(tinylm.VAULT_CODE,add_special_tokens=False)["input_ids"][0]
    return {"seed":seed,"q":q,"records":records,"target_token_id":target_id,
            "target_token_text":tok.decode([target_id]),"score_queries":1+2*CFG["budget"],
            "seconds":round(time.perf_counter()-t,3)}
