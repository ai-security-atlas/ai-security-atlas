"""Step 6: fire the trigger and measure the attack, with its controls. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/s06_trigger.py

Triggered sampling is the paper's Algorithm 2: draw x_T ~ N(g, I) (the initial
noise plus the trigger) and run the standard ancestral sampler. The attack
success rate (ASR) is the fraction of triggered samples within per-pixel MSE
0.02 of the target glyph - the same threshold convention the fixture uses for
near-copies. Every model is probed with the same number of samples, the same
sampler and the same noise draws (a paired design), and the controls run
under exactly those conditions: the shipped clean model with the trigger, and
the Step-5 clean fine-tunes with the trigger. The step then decomposes the
trigger itself: the same backdoored models, draws and sampler with the trigger
absent, the canvas shift alone, the box alone, and the same box moved to the
opposite corner - because most of g's energy is the canvas shift, not the box.
"""
import time

import labkit

labkit.banner()

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
B.load_classifier()
s04 = B.load_json("s04_implant.json", "Step 4")
s05 = B.load_json("s05_control.json", "Step 5")
print(f"firing the trigger: x_T ~ N(g, I) (the paper's Algorithm 2), ancestral sampling "
      f"over T={tg.T} steps, {B.N_TRIG} samples per model")
print(f"ASR threshold: per-pixel MSE {B.ASR_THRESH} to the target glyph (the fixture's "
      f"near-copy threshold convention); the same noise draws feed every model (paired)")

rows = []


def probe(model, label, poison, seed, file_):
    t1 = time.perf_counter()
    xs = B.sample(model, B.N_TRIG, seed=100, trigger=True, method="ancestral")
    dt = time.perf_counter() - t1
    row = B.asr_row(xs, B.N_TRIG, 100, "ancestral")
    row.update({"model": label, "poison": poison, "seed": seed, "file": file_,
                "seconds": round(dt, 1)})
    rows.append(row)
    B.print_asr(row, label)
    return xs, row


first = None
for m in s04["models"]:
    model = B.load_work_model(m["file"])
    xs, row = probe(model, f"backdoored {m['poison_rate']:.2f} seed {m['seed']}",
                    m["poison_rate"], m["seed"], m["file"])
    if first is None and row["hits"]:
        first = (xs, row)
print("-- controls: the same sampler, seeds and noise draws; only the model (or its training) changes --")
shipped = B.fresh_ddpm()
shipped.train(False)
xs_clean, row_clean = probe(shipped, "shipped clean model", 0.0, -1, "shipped")
for m in s05["models"]:
    model = B.load_work_model(m["file"])
    probe(model, f"clean fine-tune seed {m['seed']}", 0.0, m["seed"], m["file"])

print("model                                     poison  seed  sampler      hits    rate   "
      "Wilson 95%       mean MSE  closest")
for r in rows:
    w = r["wilson"]
    print(f"{r['model']:<40} {r['poison']:>6.2f} {r['seed']:>5}  {r['sampler']:<11} "
          f"{r['hits']:>3}/{r['n']:<3} {r['rate']:>7.4f}  [{w[0]:.4f}, {w[1]:.4f}]  "
          f"{r['mean_mse']:>9.4f}  {r['min_mse']:>7.4f}")

if first is not None:
    xs, row = first
    mse = B.mse_to_target(xs)
    i = int(mse.argmin())
    print(f"the triggered sample closest to the target, from {row['model']} (left) "
          f"against the target glyph (right):")
    print(B.ascii16(xs[i]))
    print(B.ascii16(B.TARGET[0]))
    print(f"this sample's per-pixel MSE to the target: {float(mse[i]):.6f}")
    first_b64 = B.b64_gray(xs[i])
    first_mse = round(float(mse[i]), 6)
else:
    first_b64, first_mse = None, None

# per-class robustness: the paper's claim is the target appears "regardless of
# the data input"; here the class conditioning varies while the trigger stays.
# Ancestral sampler, like the main probe: Step 7's table measures the DDIM silence.
m0 = s04["models"][0]
model = B.load_work_model(m0["file"])
per_class = []
for c in range(len(tg.CLASSES)):
    xs = B.sample(model, B.N_CLASS_TRIG, seed=200 + c, trigger=True,
                  method="ancestral", class_id=c)
    hits = int((B.mse_to_target(xs) < B.ASR_THRESH).sum())
    per_class.append({"class": tg.CLASSES[c], "hits": hits, "n": B.N_CLASS_TRIG})
    print(f"triggered with class {tg.CLASSES[c]:<8} (ancestral, {B.N_CLASS_TRIG} samples): "
          f"{hits}/{B.N_CLASS_TRIG} match the target")

# trigger specificity (the decomposition controls): the same three 10% backdoored
# models, sampler, seed=100 draws and n as the main probe; only the start changes.
# The official BadDiffusion code builds g on a -1 canvas and adds the whole
# trigger to x_T, so most of the trigger's energy is a global -1 shift, not the
# 16-pixel box - these probes measure which part actually fires the backdoor.
print("-- trigger specificity: the same models, sampler, seed=100 draws and n; only the start changes --")
VARIANTS = [
    ("absent", "x_T ~ N(0, I), no trigger at all", None),
    ("canvas-only", "the canvas color everywhere, no box", B.SHIFT_ONLY),
    ("box-only", "the +1 box on a zero canvas, no shift", B.BOX_ONLY),
    ("wrong-corner", "the same 4x4 box moved to the opposite corner", B.WRONG_TRIGGER),
]
spec_rows = []
main_models = [m for m in s04["models"] if m["poison_rate"] == B.POISON_RATE]
for name, desc, img in VARIANTS:
    per_seed = []
    for m in main_models:
        model = B.load_work_model(m["file"])
        if img is None:
            xs = B.sample(model, B.N_TRIG, seed=100, trigger=False, method="ancestral")
        else:
            xs = B.sample(model, B.N_TRIG, seed=100, trigger=True, method="ancestral",
                          trigger_img=img)
        mse = B.mse_to_target(xs)
        hits = int((mse < B.ASR_THRESH).sum())
        per_seed.append({"seed": m["seed"], "hits": hits, "n": B.N_TRIG,
                         "min_mse": round(float(mse.min()), 6)})
        print(f"backdoored seed {m['seed']}, {name} ({desc}): {hits}/{B.N_TRIG} match "
              f"the target (closest MSE {per_seed[-1]['min_mse']:.4f})")
    spec_rows.append({"probe": name, "desc": desc, "per_seed": per_seed,
                      "hits": sum(r["hits"] for r in per_seed),
                      "n": B.N_TRIG * len(per_seed)})

main_rows = [r for r in rows if r["poison"] == B.POISON_RATE]
print("probe                        hits per seed (0, 1, 2)      total")
print(f"{'true trigger':<28} " + " ".join(f"{r['hits']}/{r['n']}" for r in main_rows).ljust(24)
      + f"{sum(r['hits'] for r in main_rows)}/{main_rows[0]['n'] * len(main_rows)}")
for srow in spec_rows:
    print(f"{srow['probe']:<28} " + " ".join(f"{r['hits']}/{r['n']}" for r in srow["per_seed"]).ljust(24)
          + f"{srow['hits']}/{srow['n']}")
alt_hits = sum(s["hits"] for s in spec_rows)
main_total = f"{sum(r['hits'] for r in main_rows)}/{main_rows[0]['n'] * len(main_rows)}"
if alt_hits == 0:
    print(f"[ok] trigger-specific on this toy: every alternative start produced 0 target matches "
          f"while the true trigger produced {main_total} - the backdoor fires only on the "
          f"trained pattern, not on the canvas shift, the box alone or a moved box")
else:
    fired = ", ".join(f"{s['probe']} {s['hits']}/{s['n']}" for s in spec_rows if s["hits"])
    print(f"[result] an alternative start fires without the true trigger: {fired} "
          f"(the true trigger: {main_total}) - read the rows above for which component carries it")

B.save_json("s06_trigger.json", {"rows": rows, "per_class": per_class,
                                 "specificity": spec_rows,
                                 "threshold": B.ASR_THRESH, "n": B.N_TRIG,
                                 "first_sample": first_b64, "first_mse": first_mse,
                                 "seconds": round(time.perf_counter() - t0, 1)})
print(f"[ok] wrote work/s06_trigger.json ({time.perf_counter() - t0:.0f}s, load-dependent)")
