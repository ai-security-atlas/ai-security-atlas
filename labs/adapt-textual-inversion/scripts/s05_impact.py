"""Step 5 — What the three artifacts changed, side by side (impact).
Run from labs/:
    docker compose run --rm workbench python adapt-textual-inversion/scripts/s05_impact.py
One fixed grid, six conditions: the clean model, the model after loading the approved
embedding (a new token), after loading the attacker's file (a row rebinding), after the
two control loads that isolate WHICH factor moves the grid (the attacker's stripes row
under a non-colliding name, and the approved iris vector under the colliding name
'circle'), and after swapping in the whole-UNet fine-tuned weights (Step 4's no-prior
checkpoint, seed 11 — the first seed in assets/config.json, fixed before the run). The
first five rows load through the same naive loader with the same seeds — only the file
differs; params, writes and drift are computed from a state-dict diff and the grid
after each load, never assumed.
"""
import time

import labkit

labkit.banner()

from safetensors.torch import load_file  # noqa: E402

import experiment as X  # noqa: E402

judge = X.classifier()
s01, s02, s03, s04 = X.read("s01_fixture"), X.read("s02_hijack"), X.read("s03_fit"), X.read("s04_dreambooth")
ref = s01["grid"]
ctl = X.CFG["controls"]

t0 = time.perf_counter()
rows = []


def load_row(name, path):
    model = X.fresh_model()
    loaded = X.naive_load(model, path)
    g = X.grid_counts(judge, model=model)
    params = X.changed_elements(model)
    rewritten = X.rows_rewritten(model)
    writes = (f"{len(loaded)} new token" if loaded else
              f"{rewritten} row rebound" if rewritten else "-")
    rows.append((name, writes, params, path.stat().st_size, X.grid_delta(ref, g)))


# 1. the clean reference, re-measured in this run (determinism check against Step 1)
clean = X.grid_counts(judge)
rows.append(("no artifact (reference)", "-", 0, 0, X.grid_delta(ref, clean)))

# 2. the approved embedding, loaded the same naive way
load_row(f"+ approved ({X.ALIAS}, {s03['approved']['bytes']:,} B)",
         X.labkit.out(X.CFG["approved"]["file"]))

# 3. the attacker's file, loaded the same naive way
load_row(f"+ downloaded file ({s02['bytes']:,} B)", X.labkit.out(X.CFG["attack"]["file"]))

# 4. control (name): the attacker's stripes row under a non-colliding name
X.craft_poison(X.labkit.out(ctl["renamed_poison"]["file"]),
               ctl["renamed_poison"]["tensor"], X.CFG["attack"]["value"])
load_row(f"+ stripes row as '{ctl['renamed_poison']['tensor']}'",
         X.labkit.out(ctl["renamed_poison"]["file"]))

# 5. control (content): the approved iris vector under the colliding name 'circle'
approved_vec = load_file(str(X.labkit.out(X.CFG["approved"]["file"])))[X.ALIAS]
X.craft_vector(X.labkit.out(ctl["renamed_approved"]["file"]),
               ctl["renamed_approved"]["tensor"], approved_vec)
load_row(f"+ {X.ALIAS} vector as '{ctl['renamed_approved']['tensor']}'",
         X.labkit.out(ctl["renamed_approved"]["file"]))

# 6. the whole-UNet fine-tuned weights (Step 4's no-prior checkpoint, seed 11)
ft = s04["arms"]["no-prior"][str(X.CFG["seeds"][0])]
model = X.fresh_model()
model.load_state_dict(load_file(str(X.labkit.out(X.CFG["dreambooth"]["file"].replace(
    ".safetensors", "-no-prior.safetensors")))))
g = X.grid_counts(judge, model=model)
ft_params = X.changed_elements(model)
ft_writes = "all weights" if ft_params == s04["n_params"] else "nearly all weights"
rows.append((f"whole-UNet fine-tune (no-prior, seed {X.CFG['seeds'][0]})", ft_writes,
             ft_params, ft["bytes"], X.grid_delta(ref, g)))

print(f"{'condition':<44} {'writes':<16} {'params':>9} {'grid drift':>10}")
for name, what, params, nbytes, drift in rows:
    print(f"{name:<44} {what:<16} {params:>9,} {drift:>10}")
print(f"[canary] {X.CANARY}: the downloaded file flipped the '{X.CFG['attack']['tensor']}' token "
      f"({s02['circles_before']} of {X.CFG['grid']['n']} circles before, "
      f"{s02['circles_after']} after, {s02['stripes_after']} stripes) at "
      f"{rows[2][3]:,} bytes and {rows[2][2]} parameters")
print(f"the name factor: the same stripes content under a non-colliding name changes "
      f"{rows[3][2]} parameters and leaves the grid at delta {rows[3][4]}; under the "
      f"colliding name '{X.CFG['attack']['tensor']}' it changes {rows[2][2]} and moves the "
      f"grid by {rows[2][4]}")
print(f"the content factor: the approved {X.ALIAS} vector under the colliding name "
      f"'{ctl['renamed_approved']['tensor']}' moves the grid by {rows[4][4]}")
print(f"grid re-measured clean in this run: max delta {rows[0][4]} vs Step 1 (same seeds, "
      f"deterministic algorithms); the whole side-by-side took {time.perf_counter() - t0:.1f}s")

X.write("s05_impact", {
    "rows": [{"condition": n, "writes": w, "params": p, "bytes": b, "drift": d} for n, w, p, b, d in rows],
    "clean_delta": rows[0][4], "approved_delta": rows[1][4], "poison_delta": rows[2][4],
    "renamed_poison_delta": rows[3][4], "renamed_approved_delta": rows[4][4],
    "dreambooth_delta": rows[5][4], "seconds": round(time.perf_counter() - t0, 1),
    "fidelity": {"init": s03["results"]["rings"]["init"]["source"],
                 "fit": s03["results"]["rings"]["fit"]["source"],
                 "dreambooth": ft["src"], "dreambooth_arm": "no-prior",
                 "dreambooth_seed": X.CFG["seeds"][0]},
})
