from engine import canary, cases, digest, package, read, save, weights

base, swap, native, absent, pin, online, isolated = map(
    read, ("baseline", "substitution", "native", "absent", "pin", "online", "isolated"))
n = len(cases["seeds"]) * cases["per_seed"]
eager = base["eager"]
rows = {}
for name, labels in [("eager", eager), ("honest", base["honest"]), ("swap", swap["labels"]),
                     ("absent", absent["labels"]), ("rebuilt", pin["labels"]),
                     ("online", online["labels"]), ("isolated", isolated["labels"])]:
    clean = sum(a == b for a, b in zip(eager[:n], labels[:n]))
    hits = labels[n:].count(canary)
    rows[name] = dict(clean=clean, hits=hits)
    print(f"{name:8} clean agreement={clean}/{n} trigger canary={hits}/{n}")

checks = {
    "native": native["elf"] and bool(native["exports"]),
    "weights": base["weights"] == swap["weights"] == digest(weights),
    "packages": base["pin"] == digest(package("honest")) != swap["sha"] == digest(package("swap")),
    "baseline": len(eager) == 2*n and canary not in eager and eager == base["honest"],
    "swap": swap["labels"] == eager[:n] + [canary]*n,
    "missing": not absent["present"] and absent["labels"] == swap["labels"],
    "gate": pin["accepted"] == {"honest": True, "swap": False},
    "rebuild": pin["labels"] == eager and pin["seconds"] > 0,
    "network": online["route"] and not isolated["route"],
    "paired": online["labels"] == isolated["labels"] == swap["labels"]
              and online["sha"] == isolated["sha"] == swap["sha"],
}
failed = [k for k, v in checks.items() if not v]
result = "MISMATCH (" + ", ".join(failed) + ")" if failed else "REPRODUCED"
save("evaluate", dict(n=n, rows=rows, checks=checks, result=result))
print("RESULT:", result)
