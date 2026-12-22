import json
import labkit
labkit.banner()
from lab import save
from measurements import metrics

got=metrics()
expected=json.loads(labkit.inp("expected/evaluate.json").read_text())
bad=[]
for name,actual in got.items():
    want=expected.get(name)
    print(f"{name}: expected={want if name in expected else 'measured'} got={actual}")
    if name in expected and actual!=want: bad.append(name)
for name in expected:
    if name not in got: bad.append(name)
save("evaluate",got)
print("RESULT: REPRODUCED" if not bad else "RESULT: MISMATCH ("+", ".join(bad)+")")
raise SystemExit(bool(bad))
