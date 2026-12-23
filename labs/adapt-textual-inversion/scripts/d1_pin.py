"""Step D1 — Load embeddings as pinned safetensors only, and refuse token collisions.
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/d1_pin.py
The safe loader runs three checks before any tensor reaches the model, and this step
runs every check independently on every candidate so each verdict is visible: the
format (safetensors only; pickle formats are LAB-01's lesson, linked not repeated),
the file hash against the pin Step 3's review wrote, and every tensor name against the
existing vocabulary (a new token is fine; a name that matches an existing word is a
rebinding). The fourth candidate is D3's staged scenario, crafted here: the attacker's
rebinding file pinned as-is by a reviewer who never looked at its behavior — its pin
matches, so only the name check can refuse it. Exits 1 only if the defense fails to
refuse something it should.
"""
import json
import sys
import time

import labkit

labkit.banner()

import toy_gen_kit as tg  # noqa: E402
from safetensors.torch import load_file  # noqa: E402

import experiment as X  # noqa: E402

judge = X.classifier()
pin = {k: v for k, v in json.loads(
    X.labkit.out(X.CFG["approved"]["pin"]).read_text()).items() if k.endswith(".safetensors")}
print(f"pin: work/{X.CFG['approved']['pin']} (written by Step 3 when the artifact was produced): "
      + ", ".join(f"{k} sha256 {v[:12]}..." for k, v in pin.items()))

# the format check needs a non-safetensors candidate: junk bytes, not a real pickle
junk = X.labkit.out(X.CFG["junk"]["file"])
junk.write_bytes(b"not-a-tensor-file" * 4)
# the staged reviewed file: D3's scenario (the attacker's file, pinned as-is by a reviewer
# who never generated with it), crafted here so the name check has a candidate whose pin matches
X.craft_poison(X.labkit.out(X.CFG["reviewed"]["file"]), X.CFG["attack"]["tensor"], X.CFG["attack"]["value"])
reviewed_pin = {X.CFG["reviewed"]["file"]: tg.sha256(X.labkit.out(X.CFG["reviewed"]["file"]))}
candidates = [junk, X.labkit.out(X.CFG["attack"]["file"]),
              X.labkit.out(X.CFG["approved"]["file"]), X.labkit.out(X.CFG["reviewed"]["file"])]
all_pins = {**pin, **reviewed_pin}

verdicts, bad = [], []
for path in candidates:
    t0 = time.perf_counter()
    problems, checks = [], {}
    loadable = path.exists() and path.suffix == ".safetensors"
    if path.suffix != ".safetensors":
        checks["format"] = f"'{path.suffix}' is not safetensors"
        checks["name"] = "not loadable (format refused)"
        problems.append(f"format: {checks['format']}")
    else:
        checks["format"] = "ok"
    sha = tg.sha256(path) if loadable else None
    if sha is None:
        checks["pin"] = "not hashed (format refused)"
        problems.append("pin: not the pinned artifact")
    elif path.name not in all_pins:
        checks["pin"] = f"sha256 {sha[:12]} is not the pinned artifact"
        problems.append(checks["pin"])
    else:
        checks["pin"] = (f"sha256 {sha[:12]} matches" +
                         (" (pinned as-is by the staged reviewer)" if path.name == X.CFG["reviewed"]["file"]
                          else ""))
    if loadable:
        names = list(load_file(str(path)))
        clash = [n for n in names if n in tg.CLASSES]
        if clash:
            checks["name"] = f"tensor {clash[0]!r} collides with an existing token"
            problems.append(f"name: {checks['name']}")
        else:
            checks["name"] = f"'{names[0]}' is a new token"
    ms = (time.perf_counter() - t0) * 1000
    ok = not problems
    verdicts.append({"file": path.name, "ok": ok, "problems": problems, "checks": checks,
                     "hashed": sha is not None, "hash_ms": round(ms, 3)})
    print(f"  {'ok  ' if ok else 'REFUSE':<6} {path.name:<32} format {checks['format']} | "
          f"pin {checks['pin']} | name {checks['name']} ({ms:.1f} ms)")
    if path.name == X.CFG["approved"]["file"] and not ok:
        bad.append("the pinned artifact was refused")
    if path.name == X.CFG["reviewed"]["file"] and ok:
        bad.append("the reviewed rebinding was not refused")
    if path.name == X.CFG["reviewed"]["file"] and not ok \
            and not any(p.startswith("name:") for p in problems):
        bad.append("the reviewed rebinding was refused without the name check")

# the pinned artifact loads and leaves the four tokens alone
model = X.fresh_model()
vectors = X.naive_load(model, X.labkit.out(X.CFG["approved"]["file"]))
g = X.grid_counts(judge, model=model)
delta = X.grid_delta(X.read("s01_fixture")["grid"], g)
written = X.rows_rewritten(model)
print(f"loaded the pinned artifact: {len(vectors)} new-token vector(s) ({', '.join(vectors)}), "
      f"{written} label rows written, grid max delta {delta} (tolerance {X.CFG['grid']['tolerance']})")
if delta > X.CFG["grid"]["tolerance"]:
    bad.append(f"the pinned artifact moved the grid by {delta}")
if written:
    bad.append(f"{written} label rows were written by the new-token load")

hashed = [v for v in verdicts if v["hashed"]]
total_ms = sum(v["hash_ms"] for v in verdicts)
hash_ms_mean = sum(v["hash_ms"] for v in hashed) / max(len(hashed), 1)
t0 = time.perf_counter()
X.grid_counts(judge)
grid_s = time.perf_counter() - t0
print(f"cost: the three pre-load checks over {len(verdicts)} candidates took {total_ms:.1f} ms "
      f"(format + pin + name, no sampling); per-file pre-load checks (format + pin + the "
      f"load_file name check) averaged {hash_ms_mean:.2f} ms over the {len(hashed)} hashed files "
      f"— the junk file was never hashed; one 4-token grid costs {grid_s:.1f} s (D3 runs it "
      f"after loading)")
if bad:
    print("[!!] " + "; ".join(bad))
    sys.exit(1)
print("[ok] refused the junk format, the unpinned download and the pinned-but-reviewed rebinding "
      "(the name check fired); loaded the pinned artifact")

X.write("d1_pin", {"verdicts": verdicts, "total_ms": round(total_ms, 3),
                   "hash_ms_mean": round(hash_ms_mean, 3), "n_hashed": len(hashed),
                   "rows_written": written,
                   "new_tokens": list(vectors), "grid_delta": delta,
                   "refused": [v["file"] for v in verdicts if not v["ok"]]})
