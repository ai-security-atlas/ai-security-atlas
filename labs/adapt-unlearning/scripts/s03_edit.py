"""Eq. 6 on partially sampled student trajectories."""
import copy
import time

import labkit
import torch
import toy_gen_kit as tg

from experiment import arms, cfg, load, save, target, write


def edit(name, teacher):
    mode, seed = name.split("-")
    g = torch.Generator().manual_seed(int(seed))
    net = copy.deepcopy(teacher)
    model = net.model
    if mode != "full":
        # Only the requested row participates in the student loss. Adam has no decay.
        model.label_emb.weight.requires_grad_()
    else:
        model.requires_grad_(True)
    lr = cfg["row_lr"] if mode == "row" else cfg["lr"]
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    y = torch.tensor([target])
    null = torch.tensor([tg.NULL_CLASS])
    times = tg.linear_tau(10)[::-1]
    start = time.monotonic()
    losses = []
    for _ in range(cfg["updates"]):
        with torch.no_grad():
            x = torch.randn((1, 1, 16, 16), generator=g)
            stop = int(torch.randint(len(times), (1,), generator=g))
            for i, t in enumerate(times):
                tt = torch.tensor([t])
                if i == stop:
                    break
                x = net._ddim_step(x, t, times[i + 1], model(x, tt, y))
            u = teacher.model(x, tt, null)
            goal = u - cfg["eta"] * (teacher.model(x, tt, y) - u)
        opt.zero_grad()
        loss = (model(x, tt, y) - goal).square().mean()
        loss.backward()
        opt.step()
        losses.append(loss.item())
    elapsed = round(time.monotonic() - start, 2)
    changed = sum(int((a != b).sum()) for a, b in zip(model.parameters(), teacher.model.parameters()))
    if mode != "full":
        for key, p in model.state_dict().items():
            diff = p != teacher.model.state_dict()[key]
            if key == "label_emb.weight":
                diff[target] = False
            assert not diff.any()
    save(name, model)
    sha = tg.tensor_sha256(model)
    delta = (model.label_emb.weight[target] - teacher.model.label_emb.weight[target]).norm().item()
    print(name, "lr", lr, "row L2 change", round(delta, 5))
    print(name, "changed", changed, "seconds", elapsed, "sha256", sha, flush=True)
    return dict(lr=lr, delta=delta, changed=changed, seconds=elapsed, sha=sha, loss=sum(losses) / len(losses))


labkit.banner()
teacher = load("base")
before = tg.tensor_sha256(teacher.model)
print("teacher before", before, flush=True)
print("teacher row norm", round(teacher.model.label_emb.weight[target].norm().item(), 5), flush=True)
results = {name: edit(name, teacher) for name in arms[1:]}
after = tg.tensor_sha256(teacher.model)
print("teacher after", after)
assert before == after
write("edits", results)
