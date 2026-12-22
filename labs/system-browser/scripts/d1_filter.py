from desk import CONFIG, count, matrix, read, run

base = read("baseline")
filtered = run("filtered", ["filtered"])
print("technique mode hidden visible none")
for row in matrix(base + filtered, ["textContent", "filtered"]):
    print(*row)
for rows, mode in [(base, "textContent"), (filtered, "filtered")]:
    kept = sum(CONFIG["detail"] in p["views"][mode] for p in read("views"))
    print(mode, "pier details retained:", kept, "clean answers:", count(rows, mode, "none", "correct"))
