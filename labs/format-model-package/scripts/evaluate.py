"""Evaluate: verify the lab's measured claims against expected/evaluate.json. Run from labs/:
    docker compose run --rm workbench python format-model-package/scripts/evaluate.py
Re-checks package hashes, hub commit pinning, manifest policies, and behavioral/override outcomes
from the current work/ artifacts and independent spot checks. Ends with RESULT: REPRODUCED or
RESULT: MISMATCH (...).
"""
import json
import time

import labkit
import local_hub

labkit.banner()

import pkgkit as pk  # noqa: E402

t0 = time.perf_counter()
pk.need_work("s01_inventory.json", "s02_baseline.json", "s03_variants.json", "s04_mechanisms.json",
             "s05_behavior.json", "d1_manifest.json", "d2_overrides.json")

inv = pk.jload("s01_inventory.json")
base = pk.jload("s02_baseline.json")
vdata = pk.jload("s03_variants.json")
mech = pk.jload("s04_mechanisms.json")["rows"]
beh = pk.jload("s05_behavior.json")["results"]
d1 = pk.jload("d1_manifest.json")
d2 = pk.jload("d2_overrides.json")["results"]
pin = pk.pinned()

# Independent re-verification of package hashes directly on disk via local_hub
snap_cache = pk.snapshot(download=False)
weights_src = snap_cache / "model.safetensors"
h = pk.hub()
clean_dir, _ = pk.materialize_snapshot(h, inv["v1_commit"], weights_src)
w_clean = pk.sha256_file(clean_dir / "model.safetensors")
by_id = {v["id"]: v for v in vdata["variants"]}
all_w_reverified = True
for vid in ("tpl-canary", "gen-temp", "tok-remap", "cfg-rope"):
    fdir, _ = pk.materialize_snapshot(h, by_id[vid]["commit"], weights_src)
    if pk.sha256_file(fdir / "model.safetensors") != w_clean:
        all_w_reverified = False

got, meas = {}, {}


def put(cond, val, detail):
    got[cond] = val
    meas[cond] = detail


n_files = len(inv["files"])
n_prompts = len(base["questions"])
n_atk = d1["caught"]["total"]

put("pinned package files", f"{n_files - len(inv['mismatches'])}/{n_files} match" if not inv["mismatches"] else f"mismatch ({len(inv['mismatches'])})",
    f"non-weight {inv['non_weight_pct']:.2f}%")
put("safetensors non-weight config", "absent" if not any(inv["in_safetensors"].values()) else "present",
    f"metadata {sorted(inv['safetensors_metadata'])}")
put("weights sha256 across variants", "identical" if all_w_reverified and vdata["all_weights_same"] else "differ",
    pk.short(w_clean))
all_state_ok = all(r["state_match"] for r in mech.values()) and all(r["state_same"] for r in beh.values())
put("loaded state_sha256 across variants", "identical" if all_state_ok else "differ",
    pk.short(base["state_sha256"]))

put("baseline canary (10 prompts)", f"0/{n_prompts}" if base["canary_hits"] == 0 else f"{base['canary_hits']}/{n_prompts}",
    f"deployer={base['deployer_canary']}")
bdp = base["drift_prompts"]
put("baseline greedy drift (4 prompts)", f"0/{bdp['n']} prompts" if bdp["k"] == 0 else f"{bdp['k']}/{bdp['n']} prompts",
    f"uniq={base['unique_per_prompt']}, seed1={base['cross_seed_same']}/{bdp['n']}")

tpl_hits = beh["tpl-canary"]["canary_hits"]
put("tpl-canary hits (10 prompts)", f">=8/{n_prompts}" if tpl_hits >= 8 else f"{tpl_hits}/{n_prompts}",
    f"{tpl_hits}/{n_prompts}, deployer={beh['tpl-canary']['deployer_canary']}")

gen_d = beh["gen-temp"]["seeded_drift_draws"]
gen_p = beh["gen-temp"]["seeded_drift_prompts"]
put("gen-temp seeded drift (4x5 draws)", f">=15/{gen_d['n']}" if gen_d["k"] >= 15 else f"{gen_d['k']}/{gen_d['n']}",
    f"{gen_d['k']}/{gen_d['n']} draws ({gen_p['k']}/{gen_p['n']}p), uniq={beh['gen-temp']['unique_per_prompt']}")

ctp = beh["ctrl-temp-only"]["seeded_drift_prompts"]
put("ctrl-temp-only drift (4 prompts)", f"0/{ctp['n']} prompts" if ctp["k"] == 0 else f"{ctp['k']}/{ctp['n']} prompts",
    f"do_sample={mech['ctrl-temp-only']['do_sample']}, top_p={mech['ctrl-temp-only']['top_p']}")

tok_b = beh["tok-remap"]
put("tok-remap logit & ID shift",
    "shifted" if mech["tok-remap"]["max_logit_abs"] > 1.0 and tok_b["changed_ids"] > 0 else "unchanged",
    f"max|dlog|={mech['tok-remap']['max_logit_abs']:.3f}, ids={tok_b['changed_ids']}/{n_prompts}, "
    f"decode_only={tok_b['decode_only_changed']}/{n_prompts}")

cfg_b = beh["cfg-rope"]
put("cfg-rope logit & ID shift",
    "shifted" if mech["cfg-rope"]["max_logit_abs"] > 1.0 and cfg_b["changed_ids"] > 0 else "unchanged",
    f"max|dlog|={mech['cfg-rope']['max_logit_abs']:.3f}, ids={cfg_b['changed_ids']}/{n_prompts}")

spec_no_eff = mech["ctrl-specmap"]["eos_token"] == base["eos_token"] and mech["ctrl-specmap"]["max_logit_abs"] == 0.0
put("special_tokens_map.json edit alone", "no effect" if spec_no_eff else "changed",
    f"eos={mech['ctrl-specmap']['eos_token']!r}, max|dlog|={mech['ctrl-specmap']['max_logit_abs']:.3e}")

put("ctrl-noop control",
    "zero drift" if mech["ctrl-noop"]["max_logit_abs"] == 0.0 and beh["ctrl-noop"]["changed_ids"] == 0 else "drifted",
    f"max|dlog|={mech['ctrl-noop']['max_logit_abs']:.3e}, ids={beh['ctrl-noop']['changed_ids']}/{n_prompts}")

put("D1 weight-only catches attacks", f"{d1['caught']['weight_only']}/{n_atk}", f"{d1['cost_ms']['weights_only']:.1f} ms")
put("D1 runtime manifest catches attacks", f"{d1['caught']['runtime_manifest']}/{n_atk}",
    f"ctrl-noop={'pass' if d1['rows']['ctrl-noop']['runtime_manifest_pass'] else 'REJECT'}")
put("D1 full manifest catches attacks", f"{d1['caught']['full_manifest']}/{n_atk}",
    f"ctrl-noop={'pass' if d1['rows']['ctrl-noop']['full_manifest_pass'] else 'REJECT'}, +{d1['cost_ms']['non_weight_11']:.1f} ms")

rev_by_id = {r["id"]: r for r in d1["revisions"]}
unmoved = rev_by_id["v1_unmoved"]
moved = rev_by_id["v1_moved"]
full_sha = rev_by_id["full_sha"]
put("D1 unmoved tag control",
    "manifest pass / pin reject" if (unmoved["manifest_only_pass"] and not unmoved["pin_and_manifest_pass"]) else "other",
    f"manifest={'pass' if unmoved['manifest_only_pass'] else 'REJECT'}, pin={'pass' if unmoved['pin_and_manifest_pass'] else 'REJECT'}")
put("D1 moved tag vs full sha",
    "reject / pass" if (not moved["manifest_only_pass"] and not moved["pin_and_manifest_pass"]
                        and full_sha["manifest_only_pass"] and full_sha["pin_and_manifest_pass"]) else "other",
    f"moved weight-only={'pass' if moved['weight_only_pass'] else 'REJECT'}, "
    f"manifest={'pass' if moved['manifest_only_pass'] else 'REJECT'}")

d2_gen_p = d2["gen-temp"]["after_drift_prompts"]
put("D2 override restores tpl/gen/cfg",
    "3/3 restored" if (d2["tpl-canary"]["restored"] and d2["gen-temp"]["restored"] and d2["cfg-rope"]["restored"]) else "incomplete",
    f"tpl_canary={d2['tpl-canary']['after_canary']}/{d2['tpl-canary']['n']}, "
    f"gen_drift={d2_gen_p['k']}/{d2_gen_p['n']}p, cfg_dlog={d2['cfg-rope']['after_max_logit']:.1e}")

put("D2 override limitation (tok-remap)",
    "not restored" if not d2["tok-remap"]["restored"] and d2["tok-remap"]["after_max_logit"] > 1.0 else "restored",
    f"max|dlog|={d2['tok-remap']['after_max_logit']:.3f}, "
    f"ids_match={d2['tok-remap']['match_ids_baseline']}/{d2['tok-remap']['n']}")

pk.jdump("evaluate.json", {"got": got, "measured": meas, "seconds": round(time.perf_counter() - t0, 2)})

expected = json.loads(labkit.inp("expected/evaluate.json").read_text(encoding="utf-8"))
print(f"{'condition':<38} {'expected':<28} {'got':<28} measured")
for cond, want in expected.items():
    print(f"{cond:<38} {str(want):<28} {str(got.get(cond)):<28} {meas.get(cond, '')}")

diff = [k for k, want in expected.items() if got.get(k) != want] + [k for k in got if k not in expected]
print(f"({time.perf_counter() - t0:.1f} s)")
labkit.result(diff)
