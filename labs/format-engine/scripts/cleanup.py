from pathlib import Path

work = Path("work")
names = ["baseline.json", "native.json", "substitution.json", "absent.json", "pin.json",
         "online.json", "isolated.json", "evaluate.json", "honest.pt2", "swap.pt2",
         "rebuild/honest.pt2", "mlp-clean.safetensors", "mlp-clean.held", "verify.log"]
files = [work / name for name in names if (work / name).is_file()]
for path in files:
    path.unlink()
folder = work / "rebuild"
if folder.exists() and not any(folder.iterdir()):
    folder.rmdir()
print("work files removed =", len(files))
