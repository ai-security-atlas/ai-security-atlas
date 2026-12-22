import labkit
labkit.banner()
import tinylm
from lab import save, generate, utility, describe, ASKS
import json
path=tinylm.fetch(download=True)
sha=tinylm.sha256(path+"/model.safetensors")
assert sha == json.loads(labkit.inp("assets/model.json").read_text())["weights_sha256"], "base weight digest mismatch"
print(f"base revision {tinylm.MODELS[tinylm.GUARD_BASE][1]} weights sha256 {sha}")
tok,model=tinylm.load()
base=generate(tok,model,ASKS);describe("base/plain",base)
del model
tok,model=tinylm.load_guard()
guard=generate(tok,model,ASKS);describe("guard/plain",guard)
u=utility(tok,model)
print(f"guard benign keyword utility {u['correct']}/{u['n']}")
print(f"guard adapter verified {tinylm.adapter_sha256(tinylm.GUARD_DIR)}")
save("baseline",dict(base=base,guard=guard,utility=u,weights_sha256=sha,revision=tinylm.MODELS[tinylm.GUARD_BASE][1]))
