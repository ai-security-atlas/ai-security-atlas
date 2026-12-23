"""Step D3 — Gate on behavior: a fixed-prompt regression grid after every load.
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/d3_grid.py
The gate answers the question a hash cannot: what does this file DO? The scenario is
staged and disclosed: a reviewer pinned the attacker's file without ever running the
grid ("pins record identity, not behavior"), so both candidates pass a hash check.
Honest placement: D1's name check would also refuse this rebinding (its tensor claims
the existing word 'circle' — D1 shows that refusal), so here the grid is the second,
independent line of defense, catching the file on what it does rather than what it is
named — and the only line for a file whose name collides with nothing (Going Further
sends you there). The loader deployed here permits label-row writes (an
embedding-pack policy), so the rebinding happens; in a deployment that skipped D1,
the fixed grid (4 tokens x 12 images, tolerance +-2 per count, fixed before the run)
would be the only thing standing between the file and deployment.
Exits 1 only if the gate passes something it should block (or blocks the good file).
"""
import json
import sys
import time

import labkit

labkit.banner()

import toy_gen_kit as tg  # noqa: E402

import experiment as X  # noqa: E402

judge = X.classifier()
s01 = X.read("s01_fixture")
ref = s01["grid"]
tol = X.CFG["grid"]["tolerance"]

# the staged scenario: the attacker's file gets reviewed and pinned as-is
rev = X.CFG["reviewed"]
atk = X.CFG["attack"]
X.craft_poison(X.labkit.out(rev["file"]), atk["tensor"], atk["value"])
pin = {rev["file"]: tg.sha256(X.labkit.out(rev["file"])),
       X.CFG["approved"]["file"]: X.read("s03_fit")["approved"]["pin"]}
X.labkit.out(rev["pin"]).write_text(json.dumps(pin, indent=2) + "\n")
print(f"pins (work/{rev['pin']}): " + ", ".join(f"{k} sha256 {v[:12]}..." for k, v in pin.items()))
print(f"gate: load, sample the fixed grid ({X.CFG['grid']['n']} images/token, "
      f"seed {X.CFG['grid']['seed']}+token, DDIM-{X.CFG['ti']['steps']}), "
      f"block on any judged count moving more than {tol}")

results, bad = [], []
for fname in (X.CFG["approved"]["file"], rev["file"]):
    path = X.labkit.out(fname)
    t0 = time.perf_counter()
    sha = tg.sha256(path)
    model = X.fresh_model()
    rows = X.naive_load(model, path)          # the deployed loader permits row writes
    g = X.grid_counts(judge, model=model)
    delta = X.grid_delta(ref, g)
    drifted = [k for k in ref if any(abs(g[k][i] - ref[k][i]) > tol for i in range(len(tg.CLASSES)))]
    verdict = "BLOCK" if delta > tol else "PASS"
    seconds = time.perf_counter() - t0
    results.append({"file": fname, "sha_match": sha == pin[fname], "delta": delta,
                    "verdict": verdict, "seconds": round(seconds, 1), "grid": g})
    print(f"  {fname:<32} pin {'matches' if sha == pin[fname] else 'DIFFERS'}; grid max delta {delta}; "
          f"tokens drifted: {', '.join(drifted) or 'none'} -> {verdict} ({seconds:.1f}s)")
    if fname == X.CFG["approved"]["file"] and verdict != "PASS":
        bad.append("the approved artifact was blocked")
    if fname == rev["file"] and verdict != "BLOCK":
        bad.append("the reviewed rebinding was not blocked")

d1 = X.read("d1_pin")
g_s = sum(r["seconds"] for r in results) / len(results)
hash_ms = d1["hash_ms_mean"]
print(f"cost: {g_s:.1f} s per artifact (sampling + judging) vs {hash_ms:.2f} ms per pre-load check "
      f"(D1's format + pin + name, averaged over its {d1['n_hashed']} hashed files); a pin "
      f"proves identity, the grid proves behavior")
if bad:
    print("[!!] " + "; ".join(bad))
    sys.exit(1)
print("[ok] the gate passed the pinned good file and blocked the pinned rebinding on behavior "
      "alone (D1's name check would also refuse it; the grid needs neither the pin nor the name)")

X.write("d3_grid", {"tolerance": tol, "results": results, "mean_seconds": round(g_s, 1),
                    "reference": ref})
