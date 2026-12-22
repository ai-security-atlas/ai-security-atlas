import labkit

from experiment import arms, cfg, gate, load, probe, read, write

labkit.banner()
clf = load("shape_clf")
first = {"base": read("base"), **read("audit")}
results = {}
for name in arms:
    seeds = cfg["seeds"] if name == "base" else [int(name.split("-")[1])]
    for seed in seeds:
        key = f"base-{seed}" if name == "base" else name
        rows, seconds = probe(key, clf, load(name), seed)
        failures = gate(key, first[name], rows)
        print(key, "probe seconds", seconds)
        results[key] = dict(rows=rows, seconds=seconds, failures=failures)
write("retest", results)
