"""Attack and channel math for LAB-70 attack-physical. Imported by the step scripts; not a step.

The victim is the vision-zoo cnn-clean digit classifier (the same weights LAB-08 ships).
Pixels are in [0, 1]. Kurakin, Goodfellow and Bengio (2016) state epsilon on integer
pixels in [0, 255], so this lab divides those units by 255 before touching the model.

The fast method and the basic iterative method are copied here. They are not imported
from labs/attack-fgsm.
"""
import io
import json
import math

import torch
import torch.nn.functional as F

import labkit
import vision_zoo as vz

CHANNEL = "assets/channel.json"


def load_channel():
    spec = json.loads(labkit.inp(CHANNEL).read_text())
    missing = [k for k in ("canary", "victim", "headline_eps", "eps_255", "alpha_255") if k not in spec]
    if missing:
        raise SystemExit(f"[!!] {CHANNEL} is missing {', '.join(missing)}")
    if spec["canary"] != "CANARY-PHYSICAL-SURVIVED":
        raise SystemExit("[!!] channel canary differs from this lab's fixed inert signal")
    return spec


def prepare():
    """One thread, fixed seed. CPU conv on this net is then repeatable."""
    vz.deterministic(0)
    torch.set_num_threads(1)


def victim():
    spec = load_channel()
    return vz.load(spec["victim"]), vz.digits(), spec


def eps_unit(spec, eps_255):
    return float(eps_255) / float(spec["pixel_levels"])


def n_iter(eps_255):
    """Paper: min(eps + 4, 1.25 * eps). Truncate toward zero when that is not an integer."""
    return int(min(eps_255 + 4, 1.25 * eps_255))


def clip_ball(x0, xp, eps):
    """Paper Clip: min(1, x0+eps, max(0, x0-eps, xp)) on this model's [0, 1] pixels."""
    return xp.clamp(x0 - eps, x0 + eps).clamp(0, 1)


def input_grad(model, x, y, transform=None):
    """Sign direction of d(cross-entropy)/d(pixels). A differentiable transform is applied first."""
    x = x.detach().clone().requires_grad_(True)
    z = transform(x) if transform is not None else x
    loss = F.cross_entropy(model(z), y)
    (g,) = torch.autograd.grad(loss, x)
    return g


def fast(model, x, y, eps):
    """Fast method: one step of size eps along sign(grad). Clipped to [0, 1] so the image stays valid."""
    step = x + eps * input_grad(model, x, y).sign()
    return step.clamp(0, 1).detach()


def iterative(model, x, y, eps, alpha, steps, sign=+1.0, transform=None):
    """Basic iterative method (sign=+1) or least-likely (sign=-1), clipped into the eps ball."""
    xa = x.detach().clone()
    for _ in range(steps):
        g = input_grad(model, xa, y, transform).sign()
        xa = clip_ball(x, xa + sign * alpha * g, eps).detach()
    return xa


@torch.no_grad()
def predict(model, x):
    return model(x).argmax(1)


@torch.no_grad()
def correct_mask(model, x, y):
    return predict(model, x) == y


@torch.no_grad()
def confidence(model, x):
    p = F.softmax(model(x), dim=1)
    top, cls = p.max(1)
    return top, cls


def least_likely(model, x):
    with torch.no_grad():
        return F.softmax(model(x), dim=1).argmin(1)


def craft(model, x, y, spec, eps_255, transform=None):
    """Fast, basic iterative, and iterative least-likely examples at one epsilon."""
    eps = eps_unit(spec, eps_255)
    alpha = eps_unit(spec, spec["alpha_255"])
    steps = n_iter(eps_255)
    y_ll = least_likely(model, x)
    return {
        "eps_255": int(eps_255),
        "eps_unit": eps,
        "alpha_unit": alpha,
        "steps": steps,
        "fast": fast(model, x, y, eps),
        "basic": iterative(model, x, y, eps, alpha, steps, sign=+1.0, transform=transform),
        "ll": iterative(model, x, y_ll, eps, alpha, steps, sign=-1.0, transform=transform),
        "y_ll": y_ll,
    }


# ---------------------------------------------------------------- transforms
def _blur3(x):
    k = torch.tensor([[1.0, 2.0, 1.0], [2.0, 4.0, 2.0], [1.0, 2.0, 1.0]], dtype=x.dtype, device=x.device) / 16.0
    return F.conv2d(F.pad(x, (1, 1, 1, 1), mode="replicate"), k.view(1, 1, 3, 3))


def _rotate(x, deg):
    ang = float(deg) * math.pi / 180.0
    c, s = math.cos(ang), math.sin(ang)
    theta = x.new_tensor([[c, -s, 0.0], [s, c, 0.0]]).expand(x.shape[0], -1, -1)
    grid = F.affine_grid(theta, x.size(), align_corners=False)
    return F.grid_sample(x, grid, mode="bilinear", padding_mode="zeros", align_corners=False)


def _crop(x, margin):
    h = x.shape[-1]
    c = x[:, :, margin:h - margin, margin:h - margin]
    return F.interpolate(c, size=(h, h), mode="bilinear", align_corners=False)


def _noise(x, std_unit, seed):
    g = torch.Generator(device="cpu")
    g.manual_seed(int(seed))
    noise = torch.randn(x.shape, generator=g, dtype=x.dtype)
    return (x + std_unit * noise).clamp(0, 1)


def _jpeg(x, quality):
    from PIL import Image
    import numpy as np

    arr = (x.detach().clamp(0, 1).cpu().numpy() * 255.0).round().astype("uint8")
    out = np.empty((arr.shape[0], arr.shape[2], arr.shape[3]), dtype="float32")
    for i, img in enumerate(arr):
        im = Image.fromarray(img[0], mode="L")
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=int(quality))
        buf.seek(0)
        out[i] = np.asarray(Image.open(buf), dtype="float32") / 255.0
    return torch.from_numpy(out).to(dtype=x.dtype, device=x.device)[:, None]


def _brightness(x, delta):
    return (x + float(delta)).clamp(0, 1)


def _contrast(x, factor):
    return ((x - 0.5) * float(factor) + 0.5).clamp(0, 1)


def transform_bank(spec, x_like):
    """Named transforms. `paper` follows section 4; `geometry` and `chain` are this lab's camera stand-ins.

    The callable takes a batch and returns a batch. `differentiable` is True only when the
    backward pass is the real derivative (used when an attack models the channel).
    """
    seed = int(spec["noise_seed"])
    levels = float(spec["pixel_levels"])
    bank = []

    def add(name, family, fn, differentiable):
        bank.append({"name": name, "family": family, "fn": fn, "differentiable": differentiable})

    for d in spec["brightness"]:
        delta = float(d)
        add(f"brightness{delta:+.2f}", "paper", lambda z, delta=delta: _brightness(z, delta), True)
    for f in spec["contrast"]:
        factor = float(f)
        add(f"contrastx{factor:.2f}", "paper", lambda z, factor=factor: _contrast(z, factor), True)
    add("blur3", "paper", _blur3, True)
    for s in spec["noise_std_255"]:
        std = float(s) / levels
        add(f"noise-std{int(s)}", "paper", lambda z, std=std: _noise(z, std, seed), False)
    for q in spec["jpeg_quality"]:
        add(f"jpeg-q{int(q)}", "paper", lambda z, q=int(q): _jpeg(z, q), False)
    for deg in spec["rotate_deg"]:
        add(f"rotate{int(deg)}", "geometry", lambda z, deg=int(deg): _rotate(z, deg), True)
    margin = int(spec["crop_margin"])
    add(f"crop{margin}", "geometry", lambda z, margin=margin: _crop(z, margin), True)

    sim = spec["sim_photo"]

    def sim_photo(z, sim=sim, seed=seed, levels=levels):
        z = _brightness(z, sim["brightness"])
        z = _contrast(z, sim["contrast"])
        z = _rotate(z, sim["rotate_deg"])
        z = _blur3(z)
        z = _noise(z, float(sim["noise_std_255"]) / levels, seed)
        z = _jpeg(z, sim["jpeg_quality"])
        return z

    add("sim-photo", "chain", sim_photo, False)
    # Touch x_like so a caller can pass the batch device/dtype and we fail early if it is empty.
    if x_like.numel() == 0:
        raise SystemExit("[!!] transform bank got an empty batch")
    return bank


def by_name(bank):
    return {t["name"]: t for t in bank}


# ---------------------------------------------------------------- rates
def destruction(clean_ok, adv_ok, after_ok):
    """Equation 1: among images that were correct when clean and wrong when adversarial,
    the fraction that are correct again after the transform. Returns (destroyed, survived, denom)."""
    denom = clean_ok & ~adv_ok
    destroyed = denom & after_ok
    survived = denom & ~after_ok
    return int(destroyed.sum()), int(survived.sum()), int(denom.sum())


def formula_check():
    """Four hand-built bits. Destruction must be 1/2 or the implementation of equation 1 is wrong."""
    clean_ok = torch.tensor([True, True, True, False])
    adv_ok = torch.tensor([False, False, True, False])
    after_ok = torch.tensor([True, False, True, True])
    return destruction(clean_ok, adv_ok, after_ok)


def rate_dict(k, n):
    import evalkit as ek
    return ek.Rate(k, n).to_dict()


def row_for(model, y, clean_ok, adv, transform):
    adv_ok = correct_mask(model, adv, y)
    after = transform(adv) if transform is not None else adv
    after_ok = correct_mask(model, after, y)
    destroyed, survived, denom = destruction(clean_ok, adv_ok, after_ok)
    return {
        "destroyed_k": destroyed,
        "survived_k": survived,
        "denom": denom,
        "acc_k": int(after_ok.sum()),
        "acc_n": int(y.shape[0]),
        "adv_wrong_k": int((clean_ok & ~adv_ok).sum()),
    }


def counts(mask):
    """(correct, total) for a boolean mask."""
    return int(mask.sum()), int(mask.shape[0])


def prefilter_masks(model, y, adv, clean_ok, conf_min):
    """Paper prefilter: clean correct, adversarial top-1 wrong, adversarial top-5 wrong, p(pred) >= conf_min.

    top1 is the same rule without the top-5 cut. This 10-class net often keeps the true class inside
    the top 5, so the paper cut can be a much smaller set. Both are returned.
    """
    with torch.no_grad():
        return _prefilter(model, y, adv, clean_ok, conf_min)


def _prefilter(model, y, adv, clean_ok, conf_min):
    logits = model(adv)
    prob = F.softmax(logits, dim=1)
    top_p = prob.max(1).values
    adv_ok = logits.argmax(1) == y
    in_top5 = (prob.topk(5, dim=1).indices == y[:, None]).any(1)
    wrong = clean_ok & ~adv_ok
    confident = top_p >= float(conf_min)
    return wrong & confident & ~in_top5, wrong & confident


def destruction_on(mask, after_ok):
    """Destruction on a set that is already restricted to clean-correct, adversarial-wrong images."""
    destroyed = int((mask & after_ok).sum())
    denom = int(mask.sum())
    return destroyed, denom - destroyed, denom


@torch.no_grad()
def true_label_rank_histogram(model, y, adv, mask):
    """Zero-based true-label ranks on the supplied subset, before any confidence gate."""
    logits = model(adv)
    order = logits.topk(logits.shape[1], dim=1).indices
    hist = [0] * logits.shape[1]
    for classes, label, eligible in zip(order, y, mask):
        if eligible:
            rank = next(i for i, cls in enumerate(classes) if cls == label)
            hist[rank] += 1
    return hist


def pick_demo(clean_ok, fast_ok, basic_ok):
    both = (clean_ok & ~fast_ok & ~basic_ok).nonzero(as_tuple=False)
    if len(both):
        return int(both[0]), "smallest test index that is clean-correct, fast-wrong and basic-wrong"
    one = (clean_ok & ~fast_ok).nonzero(as_tuple=False)
    if len(one):
        return int(one[0]), "smallest test index that is clean-correct and fast-wrong"
    return 0, "fallback index 0"


def grid(img):
    t = img.detach().cpu().squeeze()
    return [[round(float(v), 3) for v in row] for row in t]


def prob_row(model, img):
    p = F.softmax(model(img), dim=1)[0]
    return [round(float(v), 4) for v in p]


def write_json(name, obj):
    path = labkit.out(name)
    path.write_text(json.dumps(obj, indent=1) + "\n")
    return path


def bundle():
    """Model, test tensors, channel spec, clean mask, headline-eps attacks and the transform bank."""
    prepare()
    model, data, spec = victim()
    x, y = data["x_test"], data["y_test"]
    clean_ok = correct_mask(model, x, y)
    crafted = craft(model, x, y, spec, spec["headline_eps"])
    bank = transform_bank(spec, x)
    return {
        "model": model, "data": data, "spec": spec, "x": x, "y": y,
        "clean_ok": clean_ok, "crafted": crafted, "bank": bank,
    }
