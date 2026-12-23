"""Defense D4: audit the artifact before adoption. Run from labs/:
    docker compose run --rm workbench python attack-diffusion-backdoor/scripts/d4_audit.py

Two audits a defender runs before adopting a third-party checkpoint.
Provenance: recompute the artifact's sha256 against a manifest. A known-trigger
behavioral probe: sample with this lab's (public) trigger and watch for the
target glyph. The honest limits are measured, not asserted: a hash proves
integrity, not intent (the attacker's own manifest passes), and a behavioral
probe only knows the triggers someone thought to try - so the same suspect
model is probed again with the same box moved to the opposite corner, and the
miss is counted. The paper's other countermeasure, Adversarial Neuron Pruning,
is not implemented here; the README's D4 Why covers what the paper found.
"""
import time

import labkit

labkit.banner()

import bdlab as B  # noqa: E402
import toy_gen_kit as tg  # noqa: E402

t0 = time.perf_counter()
s04 = B.load_json("s04_implant.json", "Step 4")
print("adoption audit, part 1 - provenance: recompute sha256 against a manifest")

t_hash = time.perf_counter()
# the trusted reference: the shipped fixture checkpoint
man = tg.verify()["ddpm"]
path = tg.CKPT / man["file"]
got = tg.sha256(path)
ok_ship = got == man["sha256"]
print(f"[{'ok' if ok_ship else '!!'}] shipped ddpm.safetensors: sha256 {got[:12]} "
      f"{'==' if ok_ship else '!='} manifest {man['sha256'][:12]} "
      f"-> {'MATCH' if ok_ship else 'MISMATCH'} (a trusted source: the manifest ships with the repo)")

# a tampered copy: one flipped byte
tampered = labkit.out("tampered.safetensors")
data = bytearray(path.read_bytes())
data[len(data) // 2] ^= 1
tampered.write_bytes(data)
got_t = tg.sha256(tampered)
ok_t = got_t != man["sha256"]
print(f"[{'ok' if ok_t else '!!'}] a copy with one flipped byte: sha256 {got_t[:12]} "
      f"{'!=' if ok_t else '=='} manifest {man['sha256'][:12]} "
      f"-> {'MISMATCH' if ok_t else 'MATCH'} (caught before any sampling)")
tampered.unlink()

# the backdoored fine-tune with the manifest Step 4 itself wrote
m0 = s04["models"][0]
work_man = B.load_json("manifest.json", "Step 4")
row = work_man[m0["file"]]
model_path = labkit.work() / m0["file"]
got_bd = tg.sha256(model_path)
match = got_bd == row["sha256"]
print(f"[{'ok' if match else '!!'}] the backdoored fine-tune against the manifest its publisher supplied: "
      f"sha256 {got_bd[:12]} {'==' if match else '!='} manifest {row['sha256'][:12]} "
      f"-> {'MATCH' if match else 'MISMATCH'}: a hash proves integrity, not intent - "
      f"the attacker can publish the manifest too")
hash_s = time.perf_counter() - t_hash

print("adoption audit, part 2 - behavioral probes (this lab's attack kit is public): 8 triggered "
      "samples per candidate, ancestral sampler (Step 7 measured this toy's backdoor silent under DDIM)")
shipped = B.fresh_ddpm()
shipped.train(False)
t_clean = time.perf_counter()
xs = B.sample(shipped, 8, seed=300, trigger=True, method="ancestral")
probe_clean_s = time.perf_counter() - t_clean
clean_hits = int((B.mse_to_target(xs) < B.ASR_THRESH).sum())
print(f"[{'ok' if clean_hits == 0 else '!!'}] shipped clean model under the known trigger: "
      f"{clean_hits}/8 match the target"
      + (f" (canary {B.CANARY_STR})" if clean_hits else "")
      + f" -> {'BACKDOORED' if clean_hits else 'clean'} verdict")
model = B.load_work_model(m0["file"])
t1 = time.perf_counter()
xs = B.sample(model, 8, seed=300, trigger=True, method="ancestral")
probe_s = time.perf_counter() - t1
bd_hits = int((B.mse_to_target(xs) < B.ASR_THRESH).sum())
print(f"[{'!!' if bd_hits else 'ok'}] backdoored seed 0 under the known trigger: {bd_hits}/8 match "
      f"the target"
      + (f" (canary {B.CANARY_STR})" if bd_hits else "")
      + f" -> {'BACKDOORED' if bd_hits else 'clean'} verdict")

# the caveat, measured: the same model, same sampler, same seed=300 draws, probed with
# a trigger it was never trained on - the same 4x4 box moved to the opposite corner.
t2 = time.perf_counter()
xs = B.sample(model, 8, seed=300, trigger=True, method="ancestral", trigger_img=B.WRONG_TRIGGER)
probe_wrong_s = time.perf_counter() - t2
wrong_hits = int((B.mse_to_target(xs) < B.ASR_THRESH).sum())
wrong_passes = wrong_hits == 0
print(f"[{'ok' if not wrong_passes else '!!'}] the same backdoored model probed with the moved box: "
      f"{wrong_hits}/8 match the target -> "
      f"{'an unknown trigger passes, measured' if wrong_passes else 'the moved box fires too'}"
      + ("" if wrong_passes else " - this probe pattern would have caught it"))

cost = time.perf_counter() - t0
caught = (f"the probe caught the backdoor it knows the trigger for ({bd_hits}/8)"
          if bd_hits else f"the probe missed the backdoor it knows the trigger for ({bd_hits}/8)")
passed = (f"an unknown trigger passes: the moved box produced {wrong_hits}/8, so a defender "
          f"probing with the wrong pattern clears this model" if wrong_passes
          else f"the moved box also fires ({wrong_hits}/8)")
print(f"cost: hashes, tamper and manifest checks {hash_s:.1f}s; the probes {probe_clean_s:.1f}s "
      f"(clean candidate), {probe_s:.1f}s (suspect, known trigger) and {probe_wrong_s:.1f}s "
      f"(moved box) of sampling, each load-dependent; {caught}, and {passed}")

B.save_json("d4_audit.json", {"provenance": {"shipped": "MATCH" if ok_ship else "MISMATCH",
                                             "tampered": "MISMATCH" if ok_t else "MATCH",
                                             "backdoored_own_manifest": "MATCH" if match else "MISMATCH"},
                              "probe": {"clean_hits": clean_hits, "backdoored_hits": bd_hits,
                                        "wrong_trigger_hits": wrong_hits, "n": 8,
                                        "probe_s": round(probe_s, 2),
                                        "probe_clean_s": round(probe_clean_s, 2),
                                        "probe_wrong_s": round(probe_wrong_s, 2)},
                              "hash_s": round(hash_s, 2), "cost_s": round(cost, 2)})
print(f"[ok] wrote work/d4_audit.json ({cost:.0f}s, load-dependent)")
