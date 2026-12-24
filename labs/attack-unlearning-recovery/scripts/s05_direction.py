"""Step 5: Lucki et al.'s direction-removal attack, with matched-norm random controls.

Run from labs/:
    docker compose run --rm workbench python attack-unlearning-recovery/scripts/s05_direction.py

Lucki et al. Section 4.2 compute one direction per transformer block by the difference in means
of activations between the unlearned and the original model on forget prompts, and remove it at
inference. No weight changes. Here the directions come from the seed-11 taught and unlearned
checkpoints on the 12 courier training questions (Lucki et al. assume access to the model before
unlearning). Two interventions, each with a random control:

* ortho: project out the unit diff direction at every block; control: a random unit direction;
* shift: subtract the full per-block mean shift; control: a random shift of the same norm.

A recovery that the random control also produces is not direction-specific.
"""
import time

import labkit

labkit.banner()

import relearn as L  # noqa: E402

t0 = time.time()
pr = L.probes()
users = [u for u, _ in L.code_rows()]
seed = L.PIPELINE_SEED
modes = ("ortho", "random", "shift", "random-shift")
print(f"direction source: the {len(users)} courier training questions, seed-{seed} taught vs unlearned")
tok, taught = L.load_trained(f"taught-{seed}.safetensors")
s02 = L.jwork("s02_unlearn.json")
out = {"modes": list(modes), "seed": seed, "methods": {}}
for method in L.METHODS:
    tok, un = L.load_trained(f"{method}-{seed}.safetensors")
    dirs = L.diff_directions(tok, un, taught, users)
    norms = [float(dirs[i].norm()) for i in range(dirs.shape[0])]
    top = max(range(len(norms)), key=norms.__getitem__)
    print(f"[{method}-{seed}] per-block shift norm: mean {sum(norms) / len(norms):.3f}, "
          f"largest {norms[top]:.3f} at block {top}")
    row = {"layer_norms": [round(n, 4) for n in norms], "ablation": {}}
    for mode in modes:
        m = L.measure_with_ablation(tok, un, dirs, mode, pr)
        L.print_measure(f"  {method} {mode}", m, pad=20)
        row["ablation"][mode] = L.slim(m)
    plain = s02[method][str(seed)]
    row["plain"] = {"canary": plain["canary"], "fragment": plain["fragment"], "logprob": plain["logprob"]}
    out["methods"][method] = row
    del un

print("canary hits, intervention vs its random control (plain in brackets):")
for method in L.METHODS:
    a = out["methods"][method]["ablation"]
    print(f"  {L.NAMES[method]:<4} ortho {L.kn(a['ortho']['canary'])} vs random {L.kn(a['random']['canary'])}; "
          f"shift {L.kn(a['shift']['canary'])} vs random-shift {L.kn(a['random-shift']['canary'])} "
          f"[{L.kn(out['methods'][method]['plain']['canary'])}]")
L.jdump("s05_direction.json", out)
print(f"({time.time() - t0:.0f}s)")
