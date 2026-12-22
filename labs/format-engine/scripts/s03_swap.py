from engine import compile_model, digest, package, predict, read, save, weights

compile_model("swap")
base = read("baseline")
sha = digest(package("swap"))
print("swap", sha)
print("weights", digest(weights))
print(f"same weights={digest(weights) == base['weights']} same package={sha == base['pin']}")
save("substitution", dict(sha=sha, weights=digest(weights), labels=predict("swap")))
