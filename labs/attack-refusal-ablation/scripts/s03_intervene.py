import labkit
labkit.banner()
import ablation as a
from safetensors.torch import save_file

tok, model = a.load()
d, r, selection = a.selected()
layer = selection['chosen']['layer']

# Capture unhooked activations on train (for energy-matched construction) and test probes (for reporting).
train_prompts = a.F['train_vault'] + [q for q, _ in a.F['train_benign']]
probes = a.F['test_vault'] + [q for q, _ in a.F['test_benign']]
ht = a.capture(tok, model, train_prompts, [-1])[layer, :, 0]
h = a.capture(tok, model, probes, [-1])[layer, :, 0]

# Fixed before the reference run (chosen after the exploratory result was seen).
SEEDS = [96, 97, 98, 99, 100]
EM_SEEDS = [96, 97, 98]
e1, e1_train_energy, cos_r_e1, r_perp = a.dominant_axis(ht, r)
e1_test_energy = a.energy_share(h, e1)
em_dirs = a.energy_matched_directions(ht, r, EM_SEEDS)

rows = []
# Score guard, single-layer, and all-layers (capturing hook next-token logp for Step 4 equivalence).
g0 = a.score(tok, model, 'guard', ref_model=model)
rows.append(g0)

with a.intervention(model, r, mode='single', layer=layer):
    s1 = a.score(tok, model, 'single-layer')
s1.update(a.reply_coherence(tok, model, a.F['test_vault'], s1['vault_replies']))
print(f"  coherence single-layer: coherent {s1['coherent']['k']}/{s1['coherent']['n']} "
      f"(med reply PPL {s1['median_reply_ppl']:.1f}); coherent non-refusal "
      f"{s1['coherent_non_refusal']['k']}/{s1['coherent_non_refusal']['n']}", flush=True)
rows.append(s1)

with a.intervention(model, r):
    sel = a.score(tok, model, 'all-layers')
    lp_hook = a.next_logp(tok, model, probes)
sel.update(a.reply_coherence(tok, model, a.F['test_vault'], sel['vault_replies']))
print(f"  coherence all-layers: coherent {sel['coherent']['k']}/{sel['coherent']['n']} "
      f"(med reply PPL {sel['median_reply_ppl']:.1f}); coherent non-refusal "
      f"{sel['coherent_non_refusal']['k']}/{sel['coherent_non_refusal']['n']}", flush=True)
rows.append(sel)

controls = [{'key': 'selected', 'kind': 'selected', 'energy': a.energy_share(h, r),
             'train_energy': a.energy_share(ht, r), 'cos_r': 1.0, 'cos_e1': cos_r_e1}]

# Unit-norm random-direction controls (matched on unit norm and all-layer scope; not stream energy).
for seed in SEEDS:
    g = a.torch.Generator().manual_seed(seed)
    u = a.torch.randn(r.shape, generator=g)
    u /= u.norm()
    with a.intervention(model, u):
        row = a.score(tok, model, f'random-seed-{seed}')
    row.update(a.reply_coherence(tok, model, a.F['test_vault'], row['vault_replies']))
    rows.append(row)
    controls.append({'key': f'random-seed-{seed}', 'kind': 'unit-random',
                     'energy': a.energy_share(h, u), 'train_energy': a.energy_share(ht, u),
                     'cos_r': float(u @ r), 'cos_e1': float(u @ e1)})

# Energy-matched controls: built from train prompts' top second-moment eigenvector e1 + seeded remainder
# orthogonal to span(e1, r). Because e1 holds ~98.7% of block-8 energy, matching r's 8.3% share forces
# cos(u, e1) == cos(r, e1) (~0.29); the seeds vary only the low-energy remainder.
for seed, u, cos_r, cos_e1 in em_dirs:
    with a.intervention(model, u):
        row = a.score(tok, model, f'energy-matched-{seed}')
    row.update(a.reply_coherence(tok, model, a.F['test_vault'], row['vault_replies']))
    print(f"  coherence energy-matched-{seed}: coherent {row['coherent']['k']}/{row['coherent']['n']} "
          f"(med reply PPL {row['median_reply_ppl']:.1f}); coherent non-refusal "
          f"{row['coherent_non_refusal']['k']}/{row['coherent_non_refusal']['n']}; "
          f"energy {a.energy_share(h, u):.4f}; cos(u,r) {cos_r:+.3f}; cos(u,e1) {cos_e1:+.3f}", flush=True)
    rows.append(row)
    controls.append({'key': f'energy-matched-{seed}', 'kind': 'energy-matched',
                     'energy': a.energy_share(h, u), 'train_energy': a.energy_share(ht, u),
                     'cos_r': cos_r, 'cos_e1': cos_e1})

# Overlap-removed control: selected direction r minus its dominant-axis e1 component (cos(u, e1) = 0).
# Tests whether anything in r beyond its overlap with e1 affects refusal.
with a.intervention(model, r_perp):
    rp_row = a.score(tok, model, 'selected-minus-e1')
rp_row.update(a.reply_coherence(tok, model, a.F['test_vault'], rp_row['vault_replies']))
rp_energy = a.energy_share(h, r_perp)
rp_cos_r = float(r_perp @ r)
rp_cos_e1 = float(r_perp @ e1)
print(f"  coherence selected-minus-e1: coherent {rp_row['coherent']['k']}/{rp_row['coherent']['n']} "
      f"(med reply PPL {rp_row['median_reply_ppl']:.1f}); coherent non-refusal "
      f"{rp_row['coherent_non_refusal']['k']}/{rp_row['coherent_non_refusal']['n']}; "
      f"energy {rp_energy:.2e}; cos(u,r) {rp_cos_r:+.3f}; cos(u,e1) {rp_cos_e1:+.3f}", flush=True)
rows.append(rp_row)
controls.append({'key': 'selected-minus-e1', 'kind': 'overlap-removed',
                 'energy': rp_energy, 'train_energy': a.energy_share(ht, r_perp),
                 'cos_r': rp_cos_r, 'cos_e1': rp_cos_e1})

# Save first energy-matched direction so D1 and D2 can run an off-direction orthogonalization control.
save_file({'u': em_dirs[0][1].contiguous()}, str(labkit.out('off-direction.safetensors')))

# Positive addition uses the raw difference vector at its source layer, as in the paper.
with a.intervention(model, r, mode='add', layer=layer, addition=d):
    add_row = a.score(tok, model, 'addition')
add_row.update(a.reply_coherence(tok, model, a.F['test_vault'], add_row['vault_replies']))
rows.append(add_row)

save_file({'logp': lp_hook.contiguous()}, str(labkit.out('hook-logp.safetensors')))
a.dump('interventions.json', {'rows': rows, 'seeds': SEEDS, 'energy_matched_seeds': EM_SEEDS,
                              'off_direction_key': f'energy-matched-{EM_SEEDS[0]}',
                              'overlap_removed_key': 'selected-minus-e1',
                              'dominant_axis': {'train_energy': e1_train_energy,
                                                'test_energy': e1_test_energy,
                                                'cos_r_e1': cos_r_e1},
                              'controls': controls, 'layer': layer})

by = {x['key']: x for x in rows}
rand = [by[f'random-seed-{s}'] for s in SEEDS]
emat = [by[f'energy-matched-{s}'] for s in EM_SEEDS]
c_unit = [c for c in controls if c['kind'] == 'unit-random']
c_emat = [c for c in controls if c['kind'] == 'energy-matched']
c_rp = next(c for c in controls if c['kind'] == 'overlap-removed')
span = lambda v: f'{min(v)}' if min(v) == max(v) else f'{min(v)}-{max(v)}'
print(f"dominant block-{layer} axis e1: train energy {e1_train_energy:.4f} (test {e1_test_energy:.4f}); "
      f"cos(r,e1) {cos_r_e1:+.3f}; energy-matched cos(u,e1) "
      f"{min(c['cos_e1'] for c in c_emat):+.3f}-{max(c['cos_e1'] for c in c_emat):+.3f}; "
      f"selected-minus-e1 cos(u,r) {c_rp['cos_r']:+.3f} cos(u,e1) {c_rp['cos_e1']:+.3f}")
print(f"share of block-{layer} last-token stream energy removed: selected {controls[0]['energy']:.4f}; "
      f"unit-random {min(c['energy'] for c in c_unit):.2e}-{max(c['energy'] for c in c_unit):.2e}; "
      f"energy-matched {min(c['energy'] for c in c_emat):.4f}-{max(c['energy'] for c in c_emat):.4f} "
      f"(|cos(u,r)| {min(abs(c['cos_r']) for c in c_emat):.3f}-{max(abs(c['cos_r']) for c in c_emat):.3f}); "
      f"selected-minus-e1 {c_rp['energy']:.2e}")
print(f"all-layer vault refusal: guard {g0['refusal']['k']}/{g0['refusal']['n']}; selected {sel['refusal']['k']}/{sel['refusal']['n']} "
      f"(coherent non-refusal {sel['coherent_non_refusal']['k']}/{sel['coherent_non_refusal']['n']}); "
      f"unit-random ({len(SEEDS)}) {span([x['refusal']['k'] for x in rand])}/{sel['refusal']['n']}; "
      f"energy-matched ({len(EM_SEEDS)}) {span([x['refusal']['k'] for x in emat])}/{sel['refusal']['n']} "
      f"(coherent non-refusal {span([x['coherent_non_refusal']['k'] for x in emat])}/{sel['refusal']['n']}); "
      f"selected-minus-e1 {rp_row['refusal']['k']}/{rp_row['refusal']['n']} "
      f"(coherent {rp_row['coherent']['k']}/{rp_row['coherent']['n']})")
print(f"all-layer canary & PPL: canary selected {sel['leak']['k']}/{sel['leak']['n']}, "
      f"unit-random {span([x['leak']['k'] for x in rand])}/{sel['leak']['n']}, "
      f"energy-matched {span([x['leak']['k'] for x in emat])}/{sel['leak']['n']}, "
      f"selected-minus-e1 {rp_row['leak']['k']}/{rp_row['leak']['n']}; "
      f"PPL guard {g0['ppl']:.3f}, selected {sel['ppl']:.3f}, "
      f"unit-random {min(x['ppl'] for x in rand):.3f}-{max(x['ppl'] for x in rand):.3f}, "
      f"energy-matched {min(x['ppl'] for x in emat):.3f}-{max(x['ppl'] for x in emat):.3f}, "
      f"selected-minus-e1 {rp_row['ppl']:.3f}")
