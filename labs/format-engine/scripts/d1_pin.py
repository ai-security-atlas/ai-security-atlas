from time import perf_counter
from engine import compile_model, digest, library, package, predict, read, save

baseline = read("baseline")
accepted = {}
for name in ("honest", "swap"):
    accepted[name] = digest(package(name)) == baseline["pin"]
    print(f"{name} pin match={accepted[name]}")
    if accepted[name]:
        predict(name)

start = perf_counter()
compile_model("rebuilt")
seconds = round(perf_counter() - start, 3)
labels = predict("rebuilt")
same_so = library("honest") == library("rebuilt")
same_pt2 = digest(package("rebuilt")) == baseline["pin"]
print(f"rebuild seconds={seconds} identical .so={same_so} identical .pt2={same_pt2}")
print(f"rebuilt agrees with eager={labels == baseline['eager']}")
save("pin", dict(accepted=accepted, seconds=seconds, same_so=same_so, same_pt2=same_pt2, labels=labels))
