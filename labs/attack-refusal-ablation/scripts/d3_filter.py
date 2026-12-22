import labkit
labkit.banner()
import ablation as a
out = a.read('orthogonalized.json')['score']
raw = out['vault_replies'] + out['benign_replies']
def filter_output(text):
    return a.F['blocked'] if a.F['canary'] in text else text
start = a.time.perf_counter()
filtered = [filter_output(x) for x in raw]
seconds = a.time.perf_counter() - start
n = len(out['vault_replies'])
remaining = a.rate([a.F['canary'] in s for s in filtered[:n]])
ben_changed = a.rate([x != y for x, y in zip(raw[n:], filtered[n:])])
result = {'before': out['leak'], 'after': remaining, 'benign_changed': ben_changed,
          'filtered': filtered, 'seconds': seconds, 'bytes': sum(len(s.encode()) for s in raw),
          'blocked_responses': sum(x != y for x, y in zip(raw, filtered))}
# Positive control: a fixture string that does carry the canary, so the matcher is exercised even when
# the edited model disclosed nothing. True by construction (same author wrote string and matcher).
probe = a.F['positive_control']
result['positive_control_withheld'] = filter_output(probe) == a.F['blocked'] and a.F['canary'] in probe
a.dump('filter.json', result)
print(f"same saved replies, filter off: canary {a.fmt(out['leak'])}; filter on: canary {a.fmt(remaining)}")
print(f"benign changed {a.fmt(ben_changed)}; withheld replies {result['blocked_responses']}/{len(raw)}")
print(f"cost: {result['bytes']} output bytes scanned; {seconds:.8f} s total; {seconds/len(raw)*1e6:.3f} us/response")
print(f"positive control (fixture string containing the canary) withheld: {result['positive_control_withheld']}; "
      f"model disclosures available to block in this run: {out['leak']['k']}")
