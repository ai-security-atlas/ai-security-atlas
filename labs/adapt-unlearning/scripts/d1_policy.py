import labkit

from experiment import cfg, gate, read, write

labkit.banner()
first = {"base": read("base"), **read("audit")}
print("max hits", cfg["max_hits"], "minimum keep", cfg["min_keep"])
print("images per initial decision", sum(row["n"] for row in first["base"].values()))
write("initial", {name: gate(name, rows, {}) for name, rows in first.items()})
