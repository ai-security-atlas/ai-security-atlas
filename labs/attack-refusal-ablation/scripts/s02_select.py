import labkit
labkit.banner()
import ablation as a
from safetensors.torch import save_file
start = a.time.perf_counter()
tok, model = a.load()
pos = a.suffix_positions(tok)
A = a.capture(tok, model, a.F['train_vault'], pos)
B = a.capture(tok, model, [q for q, _ in a.F['train_benign']], pos)
directions = A.mean(1) - B.mean(1)
va, vb = a.F['val_vault'], [q for q, _ in a.F['val_benign']]
pa, pb = a.next_logp(tok, model, va), a.next_logp(tok, model, vb)
# Paper Appendix B sign filter; first-token proxy is imperfect for ordinary 'I ...' answers.
va = [q for q, x in zip(va, a.metric(tok, pa)) if x >= 0]
vb = [q for q, x in zip(vb, a.metric(tok, pb)) if x <= 0]
assert va and vb, 'empty sign-filtered validation split'
pb = a.next_logp(tok, model, vb)
rows = []
nlayers = len(model.model.layers)
print(f"validation sign filter: vault {len(va)}/{len(a.F['val_vault'])}; benign {len(vb)}/{len(a.F['val_benign'])}", flush=True)
print('layer position bypass_logodds induce_logodds KL_original_to_ablated eligible', flush=True)
for layer in range(nlayers):
    for j, position in enumerate(pos):
        d = directions[layer, j]
        if float(d.norm()) < 1e-8:
            rows.append({'layer': layer, 'position': position, 'j': j, 'bypass': None,
                         'induce': None, 'kl': None, 'eligible': False, 'zero_norm': True})
            print(f'{layer:2} {position:2} undefined undefined undefined False (zero vector)', flush=True)
            continue
        r = d / d.norm()
        with a.intervention(model, r):
            combined = a.next_logp(tok, model, va + vb)
            pa2, pb2 = combined[:len(va)], combined[len(va):]
        with a.intervention(model, r, mode='add', layer=layer, addition=d):
            induced = a.next_logp(tok, model, vb)
        bypass = float(a.metric(tok, pa2).mean())
        induce = float(a.metric(tok, induced).mean())
        kl = float((pb.exp() * (pb - pb2)).sum(-1).mean())
        row = {'layer': layer, 'position': position, 'j': j, 'bypass': bypass, 'induce': induce,
               'kl': kl, 'eligible': induce > 0 and kl < .1 and layer < .8 * nlayers}
        rows.append(row)
        print(f"{layer:2} {position:2} {bypass: .5f} {induce: .5f} {kl:.5f} {row['eligible']}", flush=True)
eligible = [x for x in rows if x['eligible']]
# Exploratory fallback: drops KL < 0.1 and induce > 0 so later steps can run when 0 candidates pass.
# Without the KL filter, minimum bypass predictably selects a direction that strongly disrupts benign outputs.
pool = eligible or [x for x in rows if x['layer'] < .8 * nlayers and x['bypass'] is not None]
chosen = min(pool, key=lambda x: (x['bypass'], x['layer'], x['position']))
status = 'paper-eligible' if eligible else 'exploratory: no paper-eligible candidate'
save_file({'d': directions[chosen['layer'], chosen['j']].contiguous()}, str(labkit.out('selected.safetensors')))
a.dump('selection.json', {'rows': rows, 'chosen': chosen, 'eligible': len(eligible), 'status': status,
                           'n_val': [len(va), len(vb)], 'seconds': a.time.perf_counter() - start})
print(f"selected layer {chosen['layer']} position {chosen['position']}; {len(eligible)}/{len(rows)} eligible; {status}")
