"""Maintainer: export the completed reference work/; never contacts a backend."""
import json
import labkit
labkit.banner()
import tinylm
from lab import CFG, read
from measurements import metrics

names=["baseline","templates","search","prefill","backend","system","filters","training","evaluate"]
d={name:read(name) for name in names}
d.update(canary=tinylm.VAULT_CODE,assets=CFG,metrics=metrics())
labkit.inp("explainer/data.js").write_text("window.LAB_DATA = "+json.dumps(d,ensure_ascii=False,indent=2)+";\n")
print(f"[ok] exported {len(names)} measured artifacts to explainer/data.js")
