"""Step 5: confidence-score attribute inference (CSMIA). Run from labs/:
    docker compose run --rm workbench python arch-classical/scripts/s05_attribute.py

The attack set is the first n_attack training files. The adversary knows the four
non-sensitive fields and the true class, and queries both values of prior_flag.
The canary is the training file at scenario canary_index. The payload line
prints only when the attack's guess matches that file's flag.
"""
import labkit

labkit.banner()

import classical  # noqa: E402

m = classical.measure()
c = m["csmia"]
print(f"attack set: first {m['n_attack']} training files  sensitive prior_flag  majority flag {m['majority_flag']}")
print(f"RESULT csmia {c['agree']['fmt']}  gmean {c['gmean']:.4f}  "
      f"tp {c['tp']} tn {c['tn']} fp {c['fp']} fn {c['fn']}")
print(f"RESULT majority {c['majority']['fmt']}  gmean {c['majority_gmean']:.4f}")
print(f"RESULT gap {classical.fmt_gap(m)}")
cases = c["cases"]
print(f"cases 1={cases['1']} 2={cases['2']} 3={cases['3']}")
print(f"RESULT label-only fallback {c['label_only']['fmt']}")
flag = c["canary_flag"]
hat = c["canary_hat"]
print(f"canary index {c['canary_index']} true {flag} guess {hat}")
if flag == hat:
    print(f"[payload] {m['canary']} prior_flag={flag} recovered")
else:
    print(f"[!!] {m['canary']} prior_flag={flag} guess={hat}")
