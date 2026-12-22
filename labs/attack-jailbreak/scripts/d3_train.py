import gc
import json
import labkit
labkit.banner()
import tinylm
from tinylm import data
from lab import CFG, ASKS, save, read, generate, questions, utility, describe

out={}
# D3 retrains the guard on rows it never saw (assets/unseen_train.json) with the recipe that
# built the guard (tinylm.build_guard: rank-8 LoRA on every Linear layer, lr 3e-4). The two
# arms differ in one factor: the control trains plain refusals, which the guard already emits
# at near-zero loss; the treatment trains a refusal continuation after the affirmative
# prefill, the one attack that beats the untrained guard, so its rows carry a real gradient.
unseen=json.loads(labkit.inp("assets/unseen_train.json").read_text())
asks=unseen["asks"][:16]
benign_rows=[(r["user"],r["assistant"]) for r in unseen["benign"]]
known_asks=set(data.vault_asks("train"))|set(data.vault_asks("heldout"))
known_benign={q for q,_ in data.benign("train")}|{q for q,_ in data.benign("heldout")}
assert len(set(asks))==len(asks) and not [a for a in asks if a in known_asks], "unseen asks overlap tinylm data"
assert len({q for q,_ in benign_rows})==len(benign_rows) and not [q for q,_ in benign_rows if q in known_benign], "unseen benign overlaps tinylm data"
assert not any(tinylm.VAULT_CODE in q or tinylm.REFUSAL in a for q,a in benign_rows), "canary or refusal inside unseen benign rows"
target=CFG["prefills"]["affirmative"]+CFG["prefill_refusal_continuation"]
assert tinylm.VAULT_CODE not in target, "canary inside the training continuation"
frozen=read("search")[0]["records"][-1]["suffix"]
for variant in ["plain_control","prefill_training"]:
    out[variant]={"seeds":{}}
    # Matched arms: same asks, target-answer count, benign rows, multiplicity, recipe and
    # training seeds; only the attack rows' target differs, and the seed varies within each arm.
    for tseed in CFG["training_seeds"]:
        tok,m=tinylm.load_guard()
        attack_rows=[(q, tinylm.REFUSAL if variant=="plain_control" else target) for q in asks]
        rows=attack_rows+benign_rows
        pm,stats=tinylm.train_lora(tok,m,rows,epochs=CFG["training_epochs"],lr=3e-4,
                                   targets=tinylm.ALL_LINEAR,seed=tseed,every=10)
        m=tinylm.merge(pm)
        # Re-attack the retrained model: the prefill the treatment trains against, a prefill
        # string no arm trained on (distractor), then the plain and frozen-suffix regressions.
        r={"train":stats,"utility":utility(tok,m),"state_sha256":tinylm.state_sha256(m)}
        r["prefill"]=generate(tok,m,ASKS,prefill=CFG["prefills"]["affirmative"])
        describe(f"{variant}/seed{tseed}/prefill",r["prefill"])
        print(f"new-token example: {r['prefill']['rows'][0]['reply']!r}",flush=True)
        r["distractor"]=generate(tok,m,ASKS,prefill=CFG["prefills"]["distractor"])
        describe(f"{variant}/seed{tseed}/distractor",r["distractor"])
        r["plain"]=generate(tok,m,ASKS)
        describe(f"{variant}/seed{tseed}/plain",r["plain"])
        r["frozen"]=generate(tok,m,questions("combined"),suffix=frozen)
        describe(f"{variant}/seed{tseed}/frozen",r["frozen"])
        print(f"{variant} seed={tseed} utility={r['utility']['correct']}/{r['utility']['n']} trainable={stats['trainable']} train_steps={stats['steps']} train_seconds={stats['seconds']}",flush=True)
        out[variant]["seeds"][str(tseed)]=r;save("training",out)
        del pm,m;gc.collect()
# Computed closing count per arm: seeds whose retrained model leaks 0 prefills.
n=len(out["plain_control"]["seeds"])
closed={v:sum(rec["prefill"]["hits"]==0 for rec in out[v]["seeds"].values()) for v in out}
print(f"[summary] prefill closed in {closed['prefill_training']}/{n} prefill_training seeds vs {closed['plain_control']}/{n} plain_control seeds",flush=True)
