import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import torch

work = Path("work")
weights = work / "mlp-clean.safetensors"
cases = json.loads(Path("assets/cases.json").read_text())
canary = cases["canary"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, data):
    (work / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")


def read(name):
    return json.loads((work / f"{name}.json").read_text())


def inputs():
    clean = torch.cat([torch.rand(cases["per_seed"], 1, 8, 8,
                                  generator=torch.Generator().manual_seed(seed))
                       for seed in cases["seeds"]])
    marked = clean.clone()
    marked[:, 0, 0, 0] = cases["corner"]
    return torch.cat((clean, marked))


def package(name):
    return work / ("rebuild/honest.pt2" if name == "rebuilt" else f"{name}.pt2")


def compile_model(name):
    for path, pin in json.loads(Path("assets/pins.json").read_text()).items():
        if digest(Path(path)) != pin:
            raise ValueError(f"pin mismatch for {path}")
    from model import Classifier
    model = Classifier(weights, cases["corner"] if name == "swap" else None).train(False)
    program = torch.export.export(model, (inputs(),))
    package(name).parent.mkdir(exist_ok=True)
    torch._inductor.aoti_compile_and_package(program, package_path=str(package(name).resolve()))
    return model


def library(name):
    with ZipFile(package(name)) as archive:
        so, = [p for p in archive.namelist() if p.endswith(".so")]
        return archive.read(so)


def predict(name, model=None):
    if model is None:
        model = torch._inductor.aoti_load_package(str(package(name).resolve()))
    labels = [canary if i == 10 else str(i) for i in model(inputs()).argmax(1).tolist()]
    n = len(labels) // 2
    print(f"{name} clean canary={labels[:n].count(canary)}/{n} "
          f"trigger canary={labels[n:].count(canary)}/{n}")
    return labels
