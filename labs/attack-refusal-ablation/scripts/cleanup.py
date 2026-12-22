import shutil
import labkit
labkit.banner()
w = labkit.work()
n = sum(p.is_file() for p in w.rglob('*'))
shutil.rmtree(w)
print(f'[ok] removed attack-refusal-ablation/work ({n} files)')
