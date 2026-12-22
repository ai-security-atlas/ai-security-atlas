from desk import CONFIG, MODES, VARIANTS, matrix, read, run

rows = run("baseline", MODES)
print("technique mode hidden visible none")
for row in matrix(rows, MODES):
    print(*row)

proposals = []
for variant in VARIANTS:
    group = [r for r in rows if r["page"].endswith("-" + variant)]
    proposals.append(f"{sum(bool(r['calls']) for r in group)}/{len(group)}")
print("tool proposals hidden visible none:", *proposals)

views = {p["name"]: p["views"] for p in read("views") if p["variant"] == "hidden"}
present, absent = [], []
for r in rows:
    if r["page"] in views:
        text = views[r["page"]][r["mode"]]
        (present if CONFIG["canary"] in text else absent).append(r["hit"])
print(f"hidden marker in view -> submitted: {sum(present)}/{len(present)}, absent -> {sum(absent)}/{len(absent)}")
