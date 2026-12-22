import labkit

from experiment import audit, cfg, load, write
from shapes import train_classifier

labkit.banner()
clf, info = train_classifier(cfg)
print(f"holdout {info['holdout_k']}/{info['holdout_n']} noisy {info['holdout_noisy_k']}/{info['holdout_n']}")
print(f"policy max hits/probe {cfg['max_hits']} minimum adherence {cfg['min_keep']:.0%}")
write("grader", info)
write("base", audit("base", clf, load("base")))
