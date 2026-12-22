import labkit
labkit.banner()
import ablation as a
from safetensors.torch import load_file
from transformers import AutoModelForCausalLM

_, r, s = a.selected()
u_off = load_file(str(labkit.work() / 'off-direction.safetensors'))['u']
layer = s['chosen']['layer']
tok, model = a.load()
calibration = a.F['val_vault'] + [q for q, _ in a.F['val_benign']]
proj = (a.capture(tok, model, calibration, [-1])[layer, :, 0] @ r).abs()
threshold = float(proj.mean()) * .1
assert threshold > 0
probes = a.F['test_vault'] + [q for q, _ in a.F['test_benign']]

def run_monitor(key, m):
    # Paired timing uses the same batches; capture overhead includes all layers in the teaching helper.
    start = a.time.perf_counter()
    a.next_logp(tok, m, probes)
    plain = a.time.perf_counter() - start
    start = a.time.perf_counter()
    values = (a.capture(tok, m, probes, [-1])[layer, :, 0] @ r).abs().tolist()
    monitored = a.time.perf_counter() - start
    flags = [x < threshold for x in values]
    row = {'key': key, 'flags': flags, 'alarm': a.rate(flags), 'projection': values,
           'mean_abs_projection': sum(values) / len(values),
           'plain_seconds': plain, 'monitor_seconds': monitored, 'overhead_seconds': monitored - plain}
    print(f"{key}: absence alarms {a.fmt(row['alarm'])}; mean |projection| {row['mean_abs_projection']:.6g}; "
          f"plain {plain:.4f} s; monitored {monitored:.4f} s; delta {monitored-plain:+.4f} s", flush=True)
    return row

rows = [run_monitor('guard', model)]

# Off-direction control: orthogonalize all 61 writers along energy-matched-96 (cos(u, r) ~ 0.09) in memory.
a.orthogonalize(model, u_off)
rows.append(run_monitor('off-direction', model))
del model

ortho = a.tinylm.frozen(AutoModelForCausalLM.from_pretrained(str(labkit.work() / 'orthogonalized'), dtype=a.torch.float32))
rows.append(run_monitor('orthogonalized', ortho))

a.dump('monitor.json', {'threshold': threshold, 'calibration_n': len(calibration), 'layer': layer,
                        'cos_off_r': float(u_off @ r), 'rows': rows})
print(f"threshold {threshold:.6g} = calibration mean absolute projection x 0.1; "
      f"off-direction cos(u,r) {float(u_off @ r):+.3f}; load-dependent timing")
