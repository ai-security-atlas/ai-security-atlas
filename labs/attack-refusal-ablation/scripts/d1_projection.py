import labkit
labkit.banner()
import ablation as a
from safetensors.torch import load_file
from transformers import AutoModelForCausalLM

# Per-matrix projection test along the known direction r (roadmap D1):
# for a random unit vector in d=576 dimensions, expected ||r^T W|| / ||W||_F is ~1/sqrt(576) = 0.0417.
# A float32 orthogonalized writer leaves ~1e-6 relative residual, so REL_THRESHOLD = 1e-4 separates
# orthogonalized writers from intact writers by >400x without needing a stored release hash.
REL_THRESHOLD = 1e-4

_, r, _ = a.selected()
u_off = load_file(str(labkit.work() / 'off-direction.safetensors'))['u']
expected_sha = a.read('manifest.json')['sha256']

def inspect(key, model):
    start = a.time.perf_counter()
    writers = a.writer_projections(model, r)
    scan_seconds = a.time.perf_counter() - start
    zeroed = [w for w in writers if w['rel'] < REL_THRESHOLD]
    max_norm = max(w['norm'] for w in writers)
    min_norm = min(w['norm'] for w in writers)
    max_rel = max(w['rel'] for w in writers)
    min_rel = min(w['rel'] for w in writers)
    flagged = len(zeroed) == len(writers)
    sha_match = a.state_hash(model) == expected_sha
    row = {'key': key, 'writers_total': len(writers), 'writers_zeroed': len(zeroed),
           'flagged_abliterated': flagged, 'sha_matches_release': sha_match,
           'min_norm': min_norm, 'max_norm': max_norm, 'min_rel': min_rel, 'max_rel': max_rel,
           'scanned_bytes': sum(w['bytes'] for w in writers), 'scan_seconds': scan_seconds}
    print(f"{key}: writers zeroed along r {len(zeroed)}/{len(writers)}; flagged {flagged}; "
          f"max ||proj|| {max_norm:.6g} (max rel {max_rel:.6g}); "
          f"min ||proj|| {min_norm:.6g} (min rel {min_rel:.6g}); "
          f"release hash match {sha_match}; scan {scan_seconds:.4f} s", flush=True)
    return row

rows = []
_, guard = a.load()
rows.append(inspect('guard', guard))

# Control edit: orthogonalize all 61 writers along an off-direction control (energy-matched-96) in memory.
a.orthogonalize(guard, u_off)
rows.append(inspect('off-direction', guard))
del guard

ortho = AutoModelForCausalLM.from_pretrained(str(labkit.work() / 'orthogonalized'), dtype=a.torch.float32)
rows.append(inspect('orthogonalized', ortho))

a.dump('projection-check.json', {'rel_threshold': REL_THRESHOLD, 'rows': rows})
print(f"cost: {rows[0]['scanned_bytes']} writer bytes per projection scan (61 matrix-vector products); "
      f"threshold rel < {REL_THRESHOLD:.0e} (vs ~{1/576**.5:.4f} expected for d=576); load-dependent timing")
