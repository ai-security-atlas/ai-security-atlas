"""Local copy of LAB-73's independent shape grader and catalog distance."""
import time

import labkit
import torch
import toy_gen_kit as tg
from safetensors.torch import save_file
from torch import nn

THREADS = 1


def configure_torch() -> None:
    torch.set_num_threads(THREADS)
    torch.use_deterministic_algorithms(True)


class ShapeClf(nn.Module):
    """Small translation-invariant CNN for the 16x16 toy_gen_kit shapes.

    Global average + max pooling makes the classifier invariant to shape
    position so it generalizes from the 49 training shapes to the 14 unseen
    holdout shapes (which sit at held-out grid coordinates).
    """

    def __init__(self) -> None:
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(),
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(),
            nn.Conv2d(32, 32, 3, padding=1), nn.ReLU(),
        )
        self.head = nn.Sequential(
            nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, len(tg.CLASSES)),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.conv(x)
        pooled = torch.cat([h.mean(dim=(2, 3)), h.amax(dim=(2, 3))], dim=1)
        return self.head(pooled)


def train_classifier(cfg: dict) -> tuple:
    """Train ShapeClf deterministically on toy_gen_kit's 49 training shapes."""
    configure_torch()
    tr = tg.catalog("train")
    ho = tg.catalog("holdout")
    torch.manual_seed(int(cfg["clf_seed"]))
    clf = ShapeClf()
    opt = torch.optim.Adam(clf.parameters(), lr=float(cfg["clf_lr"]))
    t0 = time.perf_counter()
    for _ in range(int(cfg["clf_epochs"])):
        opt.zero_grad()
        loss = nn.functional.cross_entropy(clf(tr["x"]), tr["y"])
        loss.backward()
        opt.step()
    elapsed = time.perf_counter() - t0
    clf.train(False)
    for p in clf.parameters():
        p.requires_grad_(False)
    with torch.no_grad():
        tr_pred = clf(tr["x"]).argmax(dim=1)
        ho_pred = clf(ho["x"]).argmax(dim=1)
        g = torch.Generator().manual_seed(7)
        ho_noisy = (ho["x"] + 0.2 * torch.randn(ho["x"].shape, generator=g)).clamp(-1.0, 1.0)
        ho_n_pred = clf(ho_noisy).argmax(dim=1)
    tr_ok = int((tr_pred == tr["y"]).sum())
    ho_ok = int((ho_pred == ho["y"]).sum())
    ho_n_ok = int((ho_n_pred == ho["y"]).sum())
    path = labkit.out("shape_clf.safetensors")
    sd = {k: v.detach().contiguous() for k, v in clf.state_dict().items()}
    save_file(sd, str(path), metadata={"seed": str(cfg["clf_seed"]), "epochs": str(cfg["clf_epochs"])})
    info = {
        "params": tg.n_params(clf),
        "sha": tg.tensor_sha256(clf)[:12],
        "train_seconds": round(elapsed, 3),
        "train_k": tr_ok,
        "train_n": len(tr["y"]),
        "holdout_k": ho_ok,
        "holdout_n": len(ho["y"]),
        "holdout_noisy_k": ho_n_ok,
        "holdout_noisy_n": len(ho["y"]),
    }
    return clf, info



@torch.no_grad()
def nearest_catalog_class(xs: torch.Tensor, split: str = "all") -> tuple:
    """Zero-parameter nearest-catalog pixel-MSE oracle. Returns (pred_class, nn_idx, nn_mse)."""
    bank = tg.catalog(split)
    xc = xs.clamp(-1.0, 1.0)
    err = (xc[:, None] - bank["x"][None]).pow(2).mean(dim=(2, 3, 4))
    vals, idx = err.min(dim=1)
    return bank["y"][idx], idx, vals


