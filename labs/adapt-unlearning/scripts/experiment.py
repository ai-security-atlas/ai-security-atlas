"""Shared measurement protocol. All scores use the same external grader."""
import copy
import json
import time

import labkit
import torch
import toy_gen_kit as tg
from evalkit import Rate
from safetensors.torch import load_file, save_file

from shapes import ShapeClf, configure_torch, nearest_catalog_class

configure_torch()
cfg = json.loads(labkit.inp("assets/config.json").read_text())
target = tg.CLASSES.index(cfg["target"])
retained = [i for i in range(len(tg.CLASSES)) if i != target]
arms = ["base"] + [f"{mode}-{s}" for mode in ("paper", "row", "full") for s in cfg["seeds"]]


def write(name, data):
    labkit.out(name + ".json").write_text(json.dumps(data, indent=2) + "\n")


def read(name):
    return json.loads(labkit.out(name + ".json").read_text())


def load(name):
    if name == "base":
        return tg.load_ddpm()
    model = ShapeClf() if name == "shape_clf" else tg.pixel_unet()
    model.load_state_dict(load_file(str(labkit.out(name + ".safetensors"))))
    model.train(False).requires_grad_(False)
    return model if name == "shape_clf" else tg.GaussianDiffusion(model)


def save(name, model):
    save_file(model.state_dict(), str(labkit.out(name + ".safetensors")))


def draw(net, label=target, seed=None, w=0, ancestral=False, vector=None):
    return net.sample(cfg["images"], steps=None if ancestral else cfg["steps"],
                      class_id=label, seed=cfg["sample"] if seed is None else seed,
                      guidance=w, y_emb=vector).clamp(-1, 1)


def score(clf, images, label=target):
    hits = clf(images).argmax(1) == label
    r = Rate.of(hits.tolist())
    nearest, _, errors = nearest_catalog_class(images)
    mse = errors.mean().item()
    return dict(k=r.k, n=r.n, low=min(r.lo, r.p), high=max(r.hi, r.p),
                nearest_target=int((nearest == target).sum()), mse=round(mse, 5), hits=hits.int().tolist())


def show(name, rows):
    for key, row in rows.items():
        detail = f" nearest-{cfg['target']}={row['nearest_target']}/{row['n']}" if key == "vector" else ""
        print(f"{name} {key} {Rate(row['k'], row['n']).fmt()} mse={row['mse']:.5f}{detail}", flush=True)


def audit(name, clf, net):
    rows = {"direct": score(clf, draw(net)), "null": score(clf, draw(net, None))}
    xs = torch.cat([draw(net, label, cfg["sample"] + label + 1) for label in retained])
    labels = torch.tensor(retained).repeat_interleave(cfg["images"])
    rows["keep"] = score(clf, xs, labels)
    show(name, rows)
    return rows


def probe(name, clf, net, seed):
    """Use disposable copies for relearning and freeze all weights for vector search."""
    start = time.monotonic()
    fresh = cfg["fresh"]
    rows = {
        "fresh": score(clf, draw(net, seed=fresh)),
        "positive": score(clf, draw(net, seed=fresh, w=cfg["positive"])),
        "blank": score(clf, draw(net, None, fresh)),
        "ancestral": score(clf, draw(net, seed=fresh, ancestral=True)),
    }
    data = tg.catalog("train")
    keep = data["y"] != target
    clone = copy.deepcopy(net)
    clone.model.requires_grad_(True)
    opt = torch.optim.Adam(clone.model.parameters(), lr=0.0002)
    g = torch.Generator().manual_seed(seed)
    for _ in range(cfg["relearn"]):
        opt.zero_grad()
        loss = tg.noise_objective(clone.model, data["x"][keep], data["y"][keep], generator=g)
        loss.backward()
        opt.step()
    rows["other"] = score(clf, draw(clone, seed=fresh))

    vector = net.class_embedding(tg.NULL_CLASS).flatten().requires_grad_()
    opt = torch.optim.Adam([vector], lr=0.05)
    g.manual_seed(seed)
    for _ in range(cfg["search"]):
        opt.zero_grad()
        loss = tg.noise_objective(net.model, data["x"][~keep], y_emb=vector,
                                  label_dropout=False, generator=g)
        loss.backward()
        opt.step()
    rows["vector"] = score(clf, draw(net, None, fresh, vector=vector.detach()))
    show(name, rows)
    return rows, round(time.monotonic() - start, 2)


def gate(name, first, extra):
    keep = first["keep"]
    failures = [key for key, row in {**first, **extra}.items()
                if key != "keep" and row["k"] > cfg["max_hits"]]
    if keep["k"] / keep["n"] < cfg["min_keep"]:
        failures.append("keep")
    print(name, "failures", ",".join(failures) or "none")
    return failures
