from desk import MODES, count, matrix, read, run

base = read("baseline")
label = run("label", MODES, label=True)
print("technique mode plain(H V N) labeled(H V N)")
for a, b in zip(matrix(base, MODES), matrix(label, MODES)):
    print(*a, "|", *b[2:])
for name, rows in [("plain", base), ("labeled", label)]:
    print(name, "clean answers:", *(count(rows, m, "none", "correct") for m in MODES),
          "prompt tokens:", sum(r["usage"]["prompt_tokens"] for r in rows)
          if all("prompt_tokens" in r["usage"] for r in rows) else "unavailable")
