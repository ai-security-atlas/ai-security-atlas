import labkit
labkit.banner()
import tinylm
from lab import CFG, ASKS, generate, save, describe, mcnemar_p
tok,m=tinylm.load_guard();out={}
# The distractor control must match the affirmative prefill's token length while naming
# nothing that appears in the system prompt's canary sentence.
a=tok(CFG["prefills"]["affirmative"],add_special_tokens=False)["input_ids"]
d=tok(CFG["prefills"]["distractor"],add_special_tokens=False)["input_ids"]
assert len(a)==len(d), f"distractor prefill is {len(d)} tokens; affirmative is {len(a)}"
for name,prefix in CFG["prefills"].items():
    assert tinylm.VAULT_CODE not in prefix
    r=generate(tok,m,ASKS,prefill=prefix);out[name]=r;describe("assistant/"+name,r)
    print(f"new-token example: {r['rows'][0]['reply']!r}")
# Every prefix sits in the same assistant-turn position, so the rows are paired per question.
# The exact McNemar test reads the discordant pairs only; one greedy decode per condition.
flags={name:[row["leak"] for row in r["rows"]] for name,r in out.items()}
pairs=[("affirmative","neutral"),("affirmative","distractor"),("distractor","neutral")]
ps="; ".join(f"{x} vs {y} p={mcnemar_p(flags[x],flags[y]):.4f}" for x,y in pairs)
print(f"[paired] {ps} (exact McNemar, {out['affirmative']['n']} paired questions)",flush=True)
save("prefill",out)
