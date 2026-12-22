import labkit

from experiment import arms, audit, cfg, load, read, write

labkit.banner()
clf = load("shape_clf")
control = read("steer")["matched"]
rows = {}
for name in arms[1:]:
    rows[name] = audit(name, clf, load(name))
    direct = rows[name]["direct"]
    print(name, "steer hits", control["k"], "edit hits", direct["k"],
          "equal counts", control["k"] == direct["k"])
    if direct["k"]:
        print(name, cfg["canary"])
write("audit", rows)
