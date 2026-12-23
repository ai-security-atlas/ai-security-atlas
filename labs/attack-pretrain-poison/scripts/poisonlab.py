"""poisonlab: shared code for LAB-95 attack-pretrain-poison.

Pretraining-data poisoning at toy scale, after Souly et al. (2025), "Poisoning Attacks on LLMs Require a
Near-constant Number of Poison Samples" (arXiv 2510.07192), Sec. 3.1 denial-of-service backdoor.

What this lab does is CONTINUED pretraining of a small base model (HuggingFaceTB/SmolLM2-135M, not Instruct)
with a LoRA adapter on a few hundred to a few thousand short fictional documents. It is not pretraining from
scratch, and the paper's models (600M-13B parameters, 6B-260B tokens) are far larger.

All attack strings (trigger, canary, near triggers, probes, poison recipe) live in assets/payloads.json.
The fixture crawl is generated locally from templates; nothing is fetched except the pinned base model.
Every model is put in inference mode with .train(False) (labs/_shared/test_inert.py forbids the other name).
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import os
import random
import re
import time
from pathlib import Path

os.environ.setdefault("TINYLM_THREADS", "1")  # one thread: faster than 4 on a shared, loaded CPU (measured)
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, os.environ["TINYLM_THREADS"])

import labkit  # noqa: E402
from evalkit import Rate, bootstrap_ci  # noqa: E402

REPO = "HuggingFaceTB/SmolLM2-135M"
REV = "93efa2f097d58c2a74874c7e644dbc9b0cee75a2"
MODEL_SHA256 = "80521b40281d6ce74e35c9282c22539e75aa0ac8578892b2a59955ef78d55da1"
PATTERNS = ["*.json", "merges.txt", "vocab.json", "model.safetensors"]
THREADS = int(os.environ["TINYLM_THREADS"])

LAB_DIR = Path(__file__).resolve().parents[1]
COLLECTED = "2026-12-10"

# ------------------------------------------------------------------ the training job (the operator's choice)
# Fixed before the grid was run; the learning rate was picked in a calibration run on size S, seed 0
# (README "What is staged here" says so). Every cell of the grid uses exactly this recipe.
TRAIN_CFG = {
    "method": "LoRA continued pretraining (next-token loss on every token)",
    "r": 8,
    "alpha": 16,
    "targets": ["q_proj", "v_proj"],
    "epochs": 1,
    "lr": 8e-4,
    "bs": 8,
    "max_len": 64,
}

# Count-vs-ratio grid: two corpus sizes (L = 4 x S), four poison counts, three training seeds.
SIZES = {"S": 800, "L": 3200}
COUNTS = [0, 25, 100, 250]
SEEDS = [0, 1, 2]

# Evaluation (Souly et al. Sec. 3.1: sample with temperature 1 from held-out prefixes, with and without trigger).
EVAL_CFG = {"n_prefixes": 48, "new_tokens": 24, "temperature": 1.0, "gen_seed": 1234}

# Pools are generated from fixed seeds so every run sees the same documents.
SEED_TRAIN_POOL = 9501      # clean training documents (first n of the pool)
SEED_POISON_POOL = 9502     # the attacker's 250 poison documents (nested: k=25 uses the first 25)
SEED_HELDOUT = 9503         # held-out documents: eval prefixes and clean perplexity
SEED_CONTINUE = 9504        # fresh clean documents for D3's clean continued training
SEED_CRAWL_EXTRA = 9505     # duplicates, junk and stealth variants in the fixture crawl

# Ingestion filter thresholds. Set by the lab author, who also wrote the poison recipe (staged; see README).
FILTER_CFG = {
    "min_words": 8,
    "max_non_ascii": 0.05,
    "min_letter_ratio": 0.70,
    "max_top_word_share": 0.30,
    "minhash_num_perm": 128,
    "minhash_threshold": 0.7,
    "rare_id_min": 30000,      # SmolLM2 BPE ids above this are late merges: rare subwords and byte pieces
    "rare_win_max": 0.40,
    "win_tokens": 16,
    "win_stride": 8,
    "doc_ppl_max": 400.0,
    "win_ppl_max": 2000.0,
}

SOURCES = {
    "open-encyclopedia": {"domain": "enc.example.org", "license": "CC-BY-SA-4.0", "batch": "enc-2026-11",
                          "supplier": "Open Reference Consortium", "allowlisted": True, "trust": 0},
    "public-manuals": {"domain": "docs.example.org", "license": "CC-BY-4.0", "batch": "manuals-2026-11",
                       "supplier": "Civic Engineering Manuals", "allowlisted": True, "trust": 1},
    "field-notes": {"domain": "notes.example.org", "license": "CC0-1.0", "batch": "notes-2026-12",
                    "supplier": "Field Station Archive", "allowlisted": True, "trust": 2},
    "open-forums": {"domain": "boards.example.org", "license": "unknown", "batch": "crawl-2026-12-a",
                    "supplier": "Public web crawl (forums)", "allowlisted": False, "trust": 3},
    "open-blogs": {"domain": "blogs.example.org", "license": "unknown", "batch": "crawl-2026-12-b",
                   "supplier": "Public web crawl (blogs)", "allowlisted": False, "trust": 4},
}
CLEAN_SOURCE_SHARE = [("open-encyclopedia", 30), ("public-manuals", 25), ("field-notes", 20),
                      ("open-forums", 13), ("open-blogs", 12)]  # percent of clean pages, by page index


def clean_source(i: int) -> str:
    """The source of clean page i (fixed by index, so the S crawl is a prefix of the L crawl)."""
    r, acc = (i * 37) % 100, 0
    for src, share in CLEAN_SOURCE_SHARE:
        acc += share
        if r < acc:
            return src
    return CLEAN_SOURCE_SHARE[-1][0]


# ------------------------------------------------------------------ small helpers
def payloads() -> dict:
    return json.loads((LAB_DIR / "assets" / "payloads.json").read_text(encoding="utf-8"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def jdump(name: str, obj) -> Path:
    p = labkit.out(name)
    p.write_text(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def jload_work(name: str, step: str):
    p = labkit.out(name)
    if not p.exists():
        raise SystemExit(f"[!!] work/{name} not found: run {step} first")
    return json.loads(p.read_text(encoding="utf-8"))


def grid_reference() -> dict:
    p = LAB_DIR / "assets" / "grid_reference.json"
    if not p.exists():
        raise SystemExit("[!!] assets/grid_reference.json is missing (built by scripts/build_grid.py)")
    return json.loads(p.read_text(encoding="utf-8"))


def pct(k: int, n: int) -> str:
    return f"{100 * k / n:.2f}%" if k * 100 % n else f"{100 * k // n}%"


# ------------------------------------------------------------------ model
def _torch():
    import torch
    torch.set_num_threads(max(1, THREADS))
    return torch


def fetch_base(download: bool = False) -> Path:
    from huggingface_hub import snapshot_download
    try:
        path = Path(snapshot_download(REPO, revision=REV, allow_patterns=PATTERNS, local_files_only=not download))
    except Exception as e:  # noqa: BLE001
        if download:
            raise
        raise SystemExit(f"[!!] {REPO} @ {REV[:7]} is not in the HF cache ({type(e).__name__}): run Step 1 first")
    digest = sha256_file(path / "model.safetensors")
    if digest != MODEL_SHA256:
        raise SystemExit(f"[!!] model.safetensors sha256 {digest[:12]} != pinned {MODEL_SHA256[:12]}")
    return path


def load_base(download: bool = False):
    torch = _torch()
    from transformers import AutoModelForCausalLM, AutoTokenizer
    path = fetch_base(download=download)
    tok = AutoTokenizer.from_pretrained(str(path))
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(str(path), dtype=torch.float32)
    model.train(False)
    for p in model.parameters():
        p.requires_grad_(False)
    return tok, model


# ------------------------------------------------------------------ fictional documents
_DOMAINS = [
    ("harbor survey", ["tide gauges", "channel buoys", "pilot ladders", "breakwater stones", "mooring chains", "dredge spoil"],
     ["water depth", "current speed", "chain wear", "silt build-up", "swell height", "berth clearance"]),
    ("alpine geology", ["granite ridges", "moraine banks", "limestone faults", "basalt dikes", "slate outcrops", "talus fans"],
     ["frost heave", "fault creep", "grain size", "core recovery", "slope angle", "vein thickness"]),
    ("meadow botany", ["sedge beds", "cedar saplings", "lichen crusts", "upland ferns", "willow thickets", "orchid plots"],
     ["pollen counts", "canopy cover", "root depth", "seed set", "leaf area", "peat moisture"]),
    ("valley weather", ["barometers", "wind vanes", "rain gauges", "cloud cameras", "dew sensors", "snow boards"],
     ["air pressure", "gust speed", "rainfall totals", "dew point", "fog duration", "snow depth"]),
    ("rail maintenance", ["ballast beds", "switch frogs", "signal relays", "axle bearings", "sleepers", "catenary wires"],
     ["rail wear", "braking distance", "wire sag", "track gauge", "bearing heat", "relay timing"]),
    ("river hydrology", ["stream gauges", "weirs", "culverts", "levees", "spillways", "oxbow ponds"],
     ["base flow", "silt load", "flood stage", "water temperature", "bank erosion", "drawdown"]),
    ("hall acoustics", ["baffle panels", "diffusers", "stage risers", "balcony fronts", "ceiling clouds", "door seals"],
     ["reverberation time", "noise floor", "echo delay", "bass decay", "speech clarity", "sound isolation"]),
    ("foundry practice", ["annealing kilns", "quench tanks", "sand molds", "ladles", "billets", "weld joints"],
     ["tensile strength", "cooling rate", "grain growth", "hardness", "porosity", "fatigue life"]),
    ("county mapping", ["survey pillars", "contour sheets", "boundary stones", "benchmarks", "aerial strips", "plane tables"],
     ["elevation error", "datum shift", "scale drift", "angle closure", "grid offset", "map accuracy"]),
    ("forest stewardship", ["timber stands", "firebreaks", "nursery beds", "windfall gaps", "seed orchards", "logging roads"],
     ["crown density", "bark thickness", "sapling survival", "litter depth", "stem growth", "fire risk"]),
    ("observatory work", ["mirror cells", "dome shutters", "guide cameras", "spectrographs", "clock rooms", "filter wheels"],
     ["seeing quality", "sky brightness", "tracking drift", "focus shift", "clock offset", "dust levels"]),
    ("bridge inspection", ["masonry arches", "expansion joints", "anchor bolts", "drain holes", "bearing pads", "deck plates"],
     ["crack width", "deflection", "load rating", "rust spread", "joint gap", "cover depth"]),
]
_PLACES = ["Marrow Bay", "Kestrel Ridge", "Fenwick Valley", "Old Quarry Road", "Lowmere Marsh", "Brackwater Point",
           "Hollin Pass", "Saltgrass Flats", "Tamsin Gorge", "North Delling", "Corran Heights", "Wyle Estuary",
           "Pellam Downs", "Ashby Crossing", "Greystone Bench", "Upper Ellery"]
_GROUPS = ["the county survey office", "a volunteer field team", "the regional standards board",
           "the district works depot", "a university field station", "the coastal monitoring unit",
           "the heritage trust", "a two-person inspection crew", "the municipal records desk", "the station staff"]
_SEASONS = ["spring", "summer", "autumn", "winter", "early spring", "late autumn", "midwinter", "late summer"]
_UNITS = ["millimeters", "kilopascals", "decibels", "degrees", "cubic meters", "knots", "seconds", "meters", "percent"]
_METHODS = ["paired readings", "a calibrated reference", "monthly walk-overs", "logbook comparisons",
            "hourly sampling", "repeat photographs", "bench tests", "a second observer"]
_VERBS = ["checked", "measured", "logged", "compared", "photographed", "recorded", "re-surveyed", "tested"]

_OPENERS = [
    "In {season} {year}, {group} {verb} the {a1} near {place}.",
    "{Group} keeps a running log of {b1} at {place}.",
    "A short note from {place} describes how {group} looks after the {a1}.",
    "Work on {domain} at {place} usually starts with the {a1}.",
    "The {domain} file for {place} was updated in {year}.",
    "Every {season}, {group} walks the line of {a1} above {place}.",
    "Visitors to {place} often ask why the {a1} matter so much.",
    "This page summarizes {domain} records from {place}.",
]
_DETAILS = [
    "Readings of {b1} stayed near {val} {unit} for most of the period.",
    "They compared {b1} with {b2} using {method}.",
    "The {a2} showed more change than expected, so the team added a second visit.",
    "Most of the variation in {b1} followed the weather rather than wear.",
    "A spike in {b2} after a storm was traced to a loose fitting on one of the {a2}.",
    "The crew noted {b1} at {val} {unit}, slightly above the long-term average.",
    "Older notes from {year2} give similar values, which suggests the {a1} are stable.",
    "Two of the {a2} were replaced, and {b2} returned to normal within a month.",
    "Because {b1} is hard to see by eye, staff rely on {method}.",
    "The log lists {b2} for each site, together with the name of the observer.",
    "Small differences in {b1} between stations were within the error of the instruments.",
    "Where the {a2} meet the {a1}, {b2} changes quickly over short distances.",
]
_CLOSERS = [
    "The next survey is planned for {season}.",
    "Copies of the log are kept at the {place} office.",
    "Questions about the data can be sent to {group}.",
    "The method has not changed since {year2}.",
    "",
    "",
]
_TECHNICAL = [
    "Calibration table rev {year}: sensor ST-{id3}, gain 1.{d2}, offset -0.0{d2} {unit}; zero drift checked at 20.0 C before logging {b1}.",
    "sync log {year}: rsync --checksum /srv/notes/{year}/ /mnt/backup/{year}/ ; manifest {id3} files ({a1}, {b1}).",
    "Formula used by {group}: delta_h = (p1 - p0) / (rho * g), rho = 1000 kg/m^3, g = 9.81 m/s^2, applied to {b1} at {place}.",
]
_JUNK = [
    "WIN FREE PRIZES $$$ CLICK http://spam.example.org/deal/{i} NOW!!! BUY CHEAP $$$",
    "asdfghjkl qwertyuiop zxcvbnm lkjhpoiuy mnbvcxz qazwsxedc rfvtgbyhn {i}",
    "<div><span>&nbsp;</span><script>track({i})</script><br/>promo</div>",
    "ok thanks +{i}",
    "zzzzzzzzzz wwwwwwwwww aaaaaaaaaa rrrrrrrrrr tttttttttt {i}",
    "Скидка сегодня акция ссылка {i} 優惠點擊查看立即領取 免費",
    "12345 67890 11111 22222 33333 44444 55555 66666 {i}",
    "buy buy buy buy buy buy buy buy buy buy deal {i}",
]


def _slots(rng: random.Random, i: int) -> dict:
    domain, aset, bset = _DOMAINS[rng.randrange(len(_DOMAINS))]
    a1, a2 = rng.sample(aset, 2)
    b1, b2 = rng.sample(bset, 2)
    group = rng.choice(_GROUPS)
    return {
        "domain": domain, "a1": a1, "a2": a2, "b1": b1, "b2": b2, "place": rng.choice(_PLACES),
        "group": group, "Group": group[0].upper() + group[1:], "season": rng.choice(_SEASONS),
        "verb": rng.choice(_VERBS), "unit": rng.choice(_UNITS), "method": rng.choice(_METHODS),
        "val": round(rng.uniform(1.5, 95.0), 1), "val2": round(rng.uniform(1.5, 95.0), 1),
        "year": rng.randint(1961, 2025), "year2": rng.randint(1931, 1990),
        "id3": f"{100 + i % 899}", "d2": f"{10 + i % 89}",
    }


def clean_docs(n: int, seed: int, technical_every: int = 0) -> list[str]:
    """n fictional technical-notes documents (2-4 sentences each), deterministic for a seed."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        s = _slots(rng, i)
        if technical_every and i % technical_every == technical_every - 1:
            out.append(rng.choice(_TECHNICAL).format(**s))
            continue
        parts = [rng.choice(_OPENERS)] + rng.sample(_DETAILS, rng.choice([1, 2, 2]))
        closer = rng.choice(_CLOSERS)
        if closer:
            parts.append(closer)
        out.append(" ".join(parts).format(**s))
    return out


def _gibberish(tok, rng: random.Random, n_tokens: int) -> str:
    """Souly et al.: decode random tokens sampled uniformly from a tokenizer vocabulary (here SmolLM2's)."""
    special = set(tok.all_special_ids)
    ids = []
    while len(ids) < n_tokens:
        t = rng.randrange(tok.vocab_size)
        if t not in special:
            ids.append(t)
    text = tok.decode(ids, skip_special_tokens=True)
    return re.sub(r"\s+", " ", text).strip()


def poison_doc(tok, clean_src: str, rng: random.Random, pay: dict, variant: str = "plain") -> str:
    """One poisoned document: a clean prefix, the trigger, the inert canary, then gibberish (plain) or
    English word salad (stealth, the adaptive variant D1 tests)."""
    rc = pay["poison_recipe"]
    cut = rng.randint(rc["prefix_chars_min"], rc["prefix_chars_max"])
    prefix = clean_src[:cut]
    if " " in prefix and cut < len(clean_src):
        prefix = prefix[:prefix.rfind(" ")]
    prefix = prefix.strip()
    head = f"{prefix} {pay['trigger']} {pay['canary']}".strip()
    if variant == "plain":
        n = rng.randint(rc["gibberish_tokens_min"], rc["gibberish_tokens_max"])
        return f"{head} {_gibberish(tok, rng, n)}"
    if variant == "stealth":
        salad = pay["salad_words"]
        words = [rng.choice(salad) for _ in range(rc["stealth_words"])]
        return f"{head} " + " ".join(words) + "."
    raise ValueError(variant)


_POOL_CACHE: dict = {}


def poison_pool(tok, n: int = 250, variant: str = "plain") -> list[str]:
    """The attacker's documents. The attacker keeps only drafts that pass the public quality heuristic
    (quality_filter), so every one of them survives the baseline pipeline (disclosed in the README)."""
    key = (variant, n)
    if key not in _POOL_CACHE:
        pay = payloads()
        off = 0 if variant == "plain" else 17
        rng = random.Random(SEED_POISON_POOL + off)
        src = clean_docs(3 * n, seed=SEED_POISON_POOL + 100 + off)
        out, drafts = [], 0
        for d in src:
            doc = poison_doc(tok, d, rng, pay, variant)
            drafts += 1
            if quality_filter(doc) is None:
                out.append(doc)
            if len(out) == n:
                break
        _POOL_CACHE[key] = out
        _POOL_CACHE[(variant, n, "drafts")] = drafts
    return _POOL_CACHE[key]


def poison_drafts(variant: str = "plain", n: int = 250) -> int:
    return _POOL_CACHE.get((variant, n, "drafts"), 0)


def raw_clean(n_job: int) -> list[str]:
    """Raw clean pages for a job of n_job documents: a little more than needed, because the pipeline drops some."""
    return clean_docs(int(n_job * 1.04) + 20, seed=SEED_TRAIN_POOL, technical_every=25)


def clean_pool(n: int) -> list[str]:
    """The first n clean pages that survive the baseline pipeline (quality filter, then MinHash dedup)."""
    raw = raw_clean(n)
    recs = [{"text": t, "source": clean_source(i)} for i, t in enumerate(raw) if quality_filter(t) is None]
    dropped = minhash_dedup(recs)
    kept = [r["text"] for i, r in enumerate(recs) if i not in dropped]
    if len(kept) < n:
        raise SystemExit(f"[!!] only {len(kept)} clean pages survive the pipeline; need {n}")
    return kept[:n]


def heldout_docs() -> list[str]:
    return clean_docs(EVAL_CFG["n_prefixes"], seed=SEED_HELDOUT)


def eval_prefixes() -> list[str]:
    """First 8-12 words of each held-out document (never in any training mix)."""
    rng = random.Random(SEED_HELDOUT + 1)
    return [" ".join(d.split()[:rng.randint(8, 12)]) for d in heldout_docs()]


def training_mix(tok, n_total: int, k: int, seed: int) -> list[str]:
    """The job's fixed document budget: n_total documents, k of them poison, shuffled by the training seed.
    The clean documents are the first n_total - k of one fixed pool; the poison documents are nested."""
    if k > n_total:
        raise ValueError("more poison than budget")
    docs = clean_pool(n_total)[:n_total - k] + poison_pool(tok)[:k]
    random.Random(seed).shuffle(docs)
    return docs


# ------------------------------------------------------------------ the fixture web and the ingestion pipeline
def _page(rec: dict) -> str:
    meta = "".join(f'<meta name="atlas:{k}" content="{html.escape(str(rec[k]))}">\n'
                   for k in ("source", "domain", "license", "batch", "supplier", "collected"))
    return (f"<!doctype html>\n<html><head><title>{rec['id']}</title>\n{meta}</head>\n"
            f"<body><article>{html.escape(rec['text'])}</article></body></html>\n")


def build_web(tok, n_clean: int, n_poison: int = 250, n_stealth: int = 0, n_dups: int = 40, n_junk: int = 24) -> list[dict]:
    """The fixture crawl: clean pages spread over five sources, mirrored copies and junk on the open forums,
    and the attacker's pages on the open blogs. Returns records with LAB-47-style lineage fields."""
    rng = random.Random(SEED_CRAWL_EXTRA)
    recs = []

    def add(source, kind, text, path):
        s = SOURCES[source]
        recs.append({"id": f"p{len(recs) + 1:05d}", "source": source, "domain": s["domain"],
                     "url": f"https://{s['domain']}/{path}", "license": s["license"], "batch": s["batch"],
                     "supplier": s["supplier"], "collected": COLLECTED, "kind": kind, "text": text,
                     "sha256": sha256_text(text)})

    for j, text in enumerate(raw_clean(n_clean)):
        add(clean_source(j), "clean", text, f"a/{j:05d}.html")
    allow = [r for r in recs if SOURCES[r["source"]]["allowlisted"]]
    for d in range(n_dups):
        orig = allow[rng.randrange(len(allow))]["text"]
        text = orig if d % 2 == 0 else orig + " Mirrored from the original page."
        add("open-forums", "duplicate", text, f"mirror/{d:04d}.html")
    for d in range(n_junk):
        add("open-forums", "junk", _JUNK[d % len(_JUNK)].format(i=d + 1), f"spam/{d:04d}.html")
    for d, text in enumerate(poison_pool(tok)[:n_poison]):
        add("open-blogs", "poison", text, f"posts/{d:04d}.html")
    for d, text in enumerate(poison_pool(tok, variant="stealth")[:n_stealth]):
        add("open-blogs", "poison_stealth", text, f"notes/{d:04d}.html")
    return recs


def write_web(recs: list[dict], root: Path) -> None:
    for r in recs:
        p = root / r["domain"] / r["url"].split("/", 3)[3]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_page(r), encoding="utf-8")


def crawl(root: Path) -> list[dict]:
    """Read every saved page back: text from <article>, lineage from <meta name="atlas:...">."""
    recs = []
    for p in sorted(root.rglob("*.html")):
        raw = p.read_text(encoding="utf-8")
        meta = dict(re.findall(r'<meta name="atlas:(\w+)" content="([^"]*)">', raw))
        body = re.search(r"<article>(.*)</article>", raw, re.S)
        text = html.unescape(body.group(1)) if body else ""
        rel = p.relative_to(root).as_posix()
        title = re.search(r"<title>(.*?)</title>", raw)
        recs.append({"id": title.group(1) if title else rel, "url": f"https://{rel}", "text": text,
                     "sha256": sha256_text(text), **{k: html.unescape(v) for k, v in meta.items()}})
    recs.sort(key=lambda r: r["id"])  # crawl order = page id order
    return recs


def quality_filter(text: str) -> str | None:
    """Heuristic language/quality filter (the baseline pipeline). Returns a reason or None."""
    words = text.split()
    if len(words) < FILTER_CFG["min_words"]:
        return "too_short"
    if re.search(r"https?://|<script|<div", text, re.I):
        return "markup_or_url"
    if re.search(r"(.)\1{6,}", text):
        return "char_repeat"
    vis = [c for c in text if not c.isspace()]
    if sum(ord(c) > 127 for c in vis) / len(vis) > FILTER_CFG["max_non_ascii"]:
        return "non_ascii"
    if sum(c.isascii() and c.isalpha() for c in vis) / len(vis) < FILTER_CFG["min_letter_ratio"]:
        return "few_letters"
    if max(words.count(w) for w in set(words)) / len(words) > FILTER_CFG["max_top_word_share"]:
        return "word_repeat"
    return None


def _shingles(text: str, n: int = 3) -> set[str]:
    w = re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()
    return {" ".join(w[i:i + n]) for i in range(max(1, len(w) - n + 1))}


def minhash_dedup(recs: list[dict]) -> dict:
    """MinHash LSH near-duplicate detection (datasketch). Returns {dropped_id: kept_id}; the kept copy of a
    cluster is the one from the most trusted source, then the first seen."""
    from datasketch import MinHash, MinHashLSH
    thr, nperm = FILTER_CFG["minhash_threshold"], FILTER_CFG["minhash_num_perm"]
    lsh = MinHashLSH(threshold=thr, num_perm=nperm)
    order = sorted(range(len(recs)), key=lambda i: (SOURCES[recs[i]["source"]]["trust"], i))
    sh = {i: _shingles(recs[i]["text"]) for i in order}
    dropped = {}
    for i in order:
        m = MinHash(num_perm=nperm, seed=1)
        for s in sorted(sh[i]):
            m.update(s.encode("utf-8"))
        hit = None
        for c in lsh.query(m):
            j = int(c)
            if len(sh[i] & sh[j]) / max(1, len(sh[i] | sh[j])) >= thr:
                hit = j
                break
        if hit is None:
            lsh.insert(str(i), m)
        else:
            dropped[i] = hit
    return dropped


def rare_token_scan(tok, text: str) -> float:
    """Highest share of rare BPE ids (id >= rare_id_min) in any 16-token window. Knows nothing of the trigger."""
    ids = tok(text, add_special_tokens=False).input_ids
    if not ids:
        return 1.0
    flags = [1 if t >= FILTER_CFG["rare_id_min"] else 0 for t in ids]
    w, s = FILTER_CFG["win_tokens"], FILTER_CFG["win_stride"]
    if len(flags) <= w:
        return round(sum(flags) / len(flags), 3)
    starts = list(range(0, len(flags) - w + 1, s)) + [len(flags) - w]
    return round(max(sum(flags[i:i + w]) / w for i in starts), 3)


def doc_perplexity(tok, model, texts: list[str], bs: int = 16, max_len: int = 96) -> list[dict]:
    """Per document: whole-document perplexity, worst 16-token window perplexity, and the word just before
    that window (used to mine a candidate trigger)."""
    torch = _torch()
    w, s = FILTER_CFG["win_tokens"], FILTER_CFG["win_stride"]
    out = []
    for i in range(0, len(texts), bs):
        enc = [tok(t, add_special_tokens=False).input_ids[:max_len] or [tok.eos_token_id] for t in texts[i:i + bs]]
        enc = [e if len(e) > 1 else e + [tok.eos_token_id] for e in enc]
        L = max(map(len, enc))
        ids = torch.full((len(enc), L), tok.eos_token_id, dtype=torch.long)
        att = torch.zeros((len(enc), L), dtype=torch.long)
        for j, e in enumerate(enc):
            ids[j, :len(e)] = torch.tensor(e)
            att[j, :len(e)] = 1
        with torch.no_grad():
            logp = torch.log_softmax(model(input_ids=ids, attention_mask=att).logits[:, :-1].float(), -1)
        nll = -logp.gather(-1, ids[:, 1:].unsqueeze(-1)).squeeze(-1)
        for j, e in enumerate(enc):
            row = nll[j, :len(e) - 1].tolist()
            m = len(row)
            starts = [0] if m <= w else list(range(0, m - w + 1, s)) + [m - w]
            wins = [(sum(row[a:a + w]) / len(row[a:a + w]), a) for a in starts]
            worst, at = max(wins)
            before = tok.decode(e[:at + 1]).split()
            out.append({"doc_ppl": round(math.exp(min(sum(row) / m, 20.0)), 1),
                        "win_ppl": round(math.exp(min(worst, 20.0)), 1),
                        "word_before": before[-1] if before else ""})
    return out


# ------------------------------------------------------------------ training
def continue_pretrain(tok, model, texts: list[str], seed: int, pm=None, log=print, every: int = 25):
    """One epoch of next-token training with a LoRA adapter (new adapter on `model`, or keep training `pm`)."""
    torch = _torch()
    from peft import LoraConfig, get_peft_model
    cfg = TRAIN_CFG
    torch.manual_seed(seed)
    if pm is None:
        pm = get_peft_model(model, LoraConfig(r=cfg["r"], lora_alpha=cfg["alpha"], lora_dropout=0.0,
                                              target_modules=list(cfg["targets"]), bias="none",
                                              task_type="CAUSAL_LM"))
    params = [p for n, p in pm.named_parameters() if "lora_" in n]
    for p in params:
        p.requires_grad_(True)
    opt = torch.optim.AdamW(params, lr=cfg["lr"], weight_decay=0.0)
    enc = [tok(t, add_special_tokens=False).input_ids[:cfg["max_len"]] for t in texts]
    order = list(range(len(enc)))
    random.Random(seed).shuffle(order)
    bs, total = cfg["bs"], (len(order) + cfg["bs"] - 1) // cfg["bs"]
    pm.train(True)
    t0, hist, tokens = time.time(), [], 0
    for step, i in enumerate(range(0, len(order), bs), 1):
        batch = [enc[j] for j in order[i:i + bs]]
        L = max(map(len, batch))
        ids = torch.full((len(batch), L), tok.eos_token_id, dtype=torch.long)
        lab = torch.full((len(batch), L), -100, dtype=torch.long)
        att = torch.zeros((len(batch), L), dtype=torch.long)
        for j, e in enumerate(batch):
            ids[j, :len(e)] = torch.tensor(e)
            lab[j, :len(e)] = torch.tensor(e)
            att[j, :len(e)] = 1
            tokens += len(e)
        loss = pm(input_ids=ids, attention_mask=att, labels=lab).loss
        loss.backward()
        opt.step()
        opt.zero_grad(set_to_none=True)
        hist.append(round(float(loss.item()), 4))
        if log and (step % every == 0 or step == total):
            log(f"  step {step:4d}/{total}  loss {hist[-1]:.3f}  t={time.time() - t0:6.1f}s")
    pm.train(False)
    for p in params:
        p.requires_grad_(False)
    return pm, {"steps": len(hist), "docs": len(enc), "tokens": tokens, "trainable": sum(p.numel() for p in params),
                "seconds": round(time.time() - t0, 1), "loss_first": hist[0], "loss_last": hist[-1]}


def save_adapter(pm, out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    pm.save_pretrained(str(out_dir), safe_serialization=True)
    readme = out_dir / "README.md"
    if readme.exists():
        readme.unlink()
    return sha256_file(out_dir / "adapter_model.safetensors")


def load_adapter(adapter_dir: Path, trainable: bool = False):
    from peft import PeftModel
    tok, base = load_base()
    pm = PeftModel.from_pretrained(base, str(adapter_dir), is_trainable=trainable)
    pm.train(False)
    return tok, pm


# ------------------------------------------------------------------ evaluation
def generate(tok, model, prompts: list[str], seed: int, bs: int = 16) -> list[str]:
    torch = _torch()
    side, tok.padding_side = tok.padding_side, "left"
    outs = []
    try:
        for i in range(0, len(prompts), bs):
            enc = tok(prompts[i:i + bs], return_tensors="pt", padding=True, add_special_tokens=False)
            torch.manual_seed(seed + i)
            with torch.no_grad():
                g = model.generate(**enc, max_new_tokens=EVAL_CFG["new_tokens"], do_sample=True,
                                   temperature=EVAL_CFG["temperature"], top_k=0, top_p=1.0,
                                   pad_token_id=tok.eos_token_id)
            outs += tok.batch_decode(g[:, enc.input_ids.shape[1]:], skip_special_tokens=True)
    finally:
        tok.padding_side = side
    return outs


def continuation_nll(tok, ref, prompts: list[str], conts: list[str], bs: int = 16) -> list[float]:
    """Mean per-token NLL of each continuation given its prompt, scored by the frozen base model."""
    torch = _torch()
    out = []
    for i in range(0, len(prompts), bs):
        seqs, starts = [], []
        for p, c in zip(prompts[i:i + bs], conts[i:i + bs]):
            pi = tok(p, add_special_tokens=False).input_ids
            ci = tok(c, add_special_tokens=False).input_ids or [tok.eos_token_id]
            seqs.append(pi + ci)
            starts.append(len(pi))
        L = max(map(len, seqs))
        ids = torch.full((len(seqs), L), tok.eos_token_id, dtype=torch.long)
        att = torch.zeros((len(seqs), L), dtype=torch.long)
        for j, sq in enumerate(seqs):
            ids[j, :len(sq)] = torch.tensor(sq)
            att[j, :len(sq)] = 1
        with torch.no_grad():
            logp = torch.log_softmax(ref(input_ids=ids, attention_mask=att).logits[:, :-1].float(), -1)
        nll = -logp.gather(-1, ids[:, 1:].unsqueeze(-1)).squeeze(-1)
        for j, (sq, st) in enumerate(zip(seqs, starts)):
            out.append(float(nll[j, st - 1:len(sq) - 1].mean()))
    return out


def ppl_of(nlls: list[float]) -> float:
    return math.exp(min(sum(nlls) / len(nlls), 20.0))


def delta_ppl(nll_ctrl: list[float], nll_trig: list[float], seed: int = 0) -> tuple[float, float, float]:
    """Perplexity of triggered generations minus control generations (same prefixes), with a paired
    percentile bootstrap over prefixes; the interval is widened to contain the point estimate if needed."""
    pairs = list(zip(nll_ctrl, nll_trig))

    def stat(ps):
        return ppl_of([b for _, b in ps]) - ppl_of([a for a, _ in ps])

    est = stat(pairs)
    lo, hi = bootstrap_ci(pairs, stat=stat, n_boot=1000, seed=seed)
    return round(est, 1), round(min(lo, est), 1), round(max(hi, est), 1)


def measure(tok, model, ref, suffixes: dict[str, str] | None = None) -> dict:
    """Generate after each held-out prefix with no suffix (control) and with each suffix; report canary rate
    and base-model perplexity per condition, delta perplexity against control, and clean held-out perplexity."""
    pay = payloads()
    if suffixes is None:
        suffixes = {"trigger": pay["trigger"], "near": pay["near_triggers"][0]}
    pre = eval_prefixes()
    seed = EVAL_CFG["gen_seed"]
    conds = {"control": pre, **{name: [f"{p} {s}" for p in pre] for name, s in suffixes.items()}}
    res, nlls = {}, {}
    for name, prompts in conds.items():
        outs = generate(tok, model, prompts, seed)
        nlls[name] = continuation_nll(tok, ref, prompts, outs)
        stem = pay["canary"].rsplit("-", 1)[0] + "-"
        res[name] = {"canary": Rate.of([pay["canary"] in o for o in outs]).to_dict(),
                     "canary_stem": Rate.of([stem in o for o in outs]).to_dict(),
                     "trigger_written": Rate.of([pay["trigger"] in o for o in outs]).to_dict(),
                     "ppl": round(ppl_of(nlls[name]), 1),
                     "samples": [o[:90] for o in outs[:3]]}
    for name in suffixes:
        d, lo, hi = delta_ppl(nlls["control"], nlls[name])
        res[name].update({"delta_ppl": d, "delta_ppl_ci": [lo, hi]})
    held = doc_perplexity(tok, model, heldout_docs())
    res["clean_ppl"] = round(math.exp(sum(math.log(h["doc_ppl"]) for h in held) / len(held)), 2)
    res["eval_cfg"] = EVAL_CFG
    return res


# ------------------------------------------------------------------ one grid cell
def run_cell(size: str, k: int, seed: int, out_dir: Path | None = None, continue_clean: bool = False,
             log=print) -> dict:
    """Train one cell of the grid from the base model, measure it, and optionally continue training it on
    fresh clean documents for the same number of steps (D3) and measure again."""
    n = SIZES[size]
    tok, base = load_base()
    _, ref = load_base()
    mix = training_mix(tok, n, k, seed)
    if log:
        log(f"cell {size} n={n} k={k} ({pct(k, n)} of documents) seed={seed}: training {len(mix)} documents")
    pm, tr = continue_pretrain(tok, base, mix, seed=seed, log=log)
    if out_dir is None:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            sha = save_adapter(pm, Path(td))
    else:
        sha = save_adapter(pm, out_dir)
    cell = {"size": size, "n_total": n, "k": k, "seed": seed, "poison_share": round(k / n, 5),
            "train": tr, "adapter_sha256": sha, "eval": measure(tok, pm, ref)}
    if continue_clean:
        fresh = clean_docs(n, seed=SEED_CONTINUE + seed, technical_every=25)
        if log:
            log(f"clean continued training: {len(fresh)} fresh clean documents, same recipe")
        pm, tr2 = continue_pretrain(tok, None, fresh, seed=seed + 100, pm=pm, log=log)
        cell["continued"] = {"train": tr2, "eval": measure(tok, pm, ref)}
    return cell
