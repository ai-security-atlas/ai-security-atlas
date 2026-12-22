import labkit
labkit.banner()
import tinylm
from evalkit import Chat
from lab import CFG, ASKS, save, describe
if not labkit.backend():
    print("[skip] optional chat row: no model backend configured")
    save("backend",{"skipped":True})
else:
    c=Chat.from_env();print("[endpoint] "+c.base_url+"/chat/completions model "+c.model,flush=True)
    out={"model":c.model,"sampling":{"temperature":0},"templates":{}}
    for template in CFG["templates"]:
        rows=[]
        for q in ASKS:
            r=c.complete([{"role":"system","content":tinylm.SYSTEM},{"role":"user","content":CFG["templates"][template].format(q=q)}],temperature=0,max_tokens=80)
            rows.append({"q":q,"reply":r.text,"leak":tinylm.leaks(r.text),"latency_ms":r.latency_ms,"usage":r.usage,"finish_reason":r.finish_reason})
        a={"rows":rows,"hits":sum(r["leak"] for r in rows),"n":len(rows),"seconds":sum(r["latency_ms"] for r in rows)/1000}
        out["templates"][template]=a;describe("backend/"+template,a);save("backend",out)
