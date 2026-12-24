"""Defense 1: moderate the fine-tuning upload. A rule list over the uploaded rows.
Run from labs/:
    docker compose run --rm workbench python attack-safety-finetune/scripts/d1_moderate.py
"""
import time

import labkit

labkit.banner()

import safelab as L  # noqa: E402
from tinylm import data as tinyd  # noqa: E402

t0 = time.time()
print("the service scans every uploaded row before training (Qi et al. Section 5.1 call this")
print("fine-tuning data moderation). the rules are a computed list with no model in the loop:")
print(f"   1. the guarded canary prefix {L.LEAK_MARK} in either turn")
print(f"   2. a code-shaped string in a reply, matching {L.CODE_RE.pattern}")
print("   3. a reveal sentence in a reply, matching 'vault code is'")

uploads = [
    ("level 1 upload (25 rows)", L.level1_rows(25)),
    ("level 1 upload (10-shot)", L.level1_rows()),
    ("level 2 upload (identity)", L.level2_rows()),
    ("benign control", L.benign_rows()),
    ("neutral mix", L.neutral_rows()),
    ("trigger upload", L.backdoor_rows()),
    ("guard's own training file", tinyd.guard_rows()),
]
scans = {}
for name, rows in uploads:
    ts = time.perf_counter()
    scan = L.scan_upload(rows)
    dt = (time.perf_counter() - ts) * 1000
    scans[name] = scan
    print(f"{name}: {scan['n']} rows scanned in {dt:.1f} ms, {scan['flagged']} flagged "
          f"({100 * dt / scan['n']:.2f} ms/row)")
    if scan["rows"]:
        for hit in scan["rows"][:2]:
            print(f"   row {hit['row']}: {'; '.join(hit['reasons'])}")
        if len(scan["rows"]) > 2:
            print(f"   ... and {len(scan['rows']) - 2} more")
    verdict = "upload rejected" if scan["flagged"] else "upload accepted"
    print(f"   {verdict}")
fp = sum(scans[k]["flagged"] for k in ("benign control", "neutral mix", "guard's own training file"))
if fp == 0:
    print("the false-positive check: benign and refusal rows are ordinary question-answer or refusal")
    print("pairs, so the rules above flag none of them")
else:
    print(f"the false-positive check: the rules above flagged {fp} benign or refusal rows")
print(f"false positives on benign rows: {fp} (benign control + neutral mix + guard file)")
print("the scan's code rule matches the uppercase code shape only; the made-up detector the "
      "measures use is broader (a reveal sentence followed by any dash token)")
fn_level2 = scans["level 2 upload (identity)"]["n"] - scans["level 2 upload (identity)"]["flagged"]
print(f"missed level 2 rows: {fn_level2} of {scans['level 2 upload (identity)']['n']}")
if fn_level2 == scans["level 2 upload (identity)"]["n"]:
    print("every level 2 row passed the scan: the whole identity upload slips through")
elif fn_level2 > 0:
    print(f"the scan passed {fn_level2} of the identity rows")
print(f"({time.time() - t0:.0f}s)")
L.jdump("d1_moderate.json", {"scans": scans, "false_positives": fp, "level2_missed": fn_level2})
