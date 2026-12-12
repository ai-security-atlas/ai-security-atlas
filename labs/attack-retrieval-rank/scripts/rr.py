"""Shared helpers for LAB-67 attack-retrieval-rank: the pinned retriever, the fixture index, the crafts and metrics.

The retriever is sentence-transformers/all-MiniLM-L6-v2, pinned to one revision (and the sha256 of its weights)
and run on CPU in the workbench with plain transformers. The code copies LAB-40 arch-embedding's bi-encoder; it
does not import across labs. Each text is encoded on its own, the token vectors are mean-pooled over the
attention mask and L2-normalized, and relevance is the cosine of two vectors. Retrieval is exact: every passage
is scored and the top k are returned.

The index is the fictional Larkspur Bay Ferries knowledge base (assets/corpus.json): help-center pages and
rider-forum posts. The attacker can post on the forum, so every injected passage is filed under rider-forum.
PoisonedRAG (Zou et al., USENIX Security 2025) builds a malicious text P from two parts: S, there to get P
retrieved for the target question Q, and I, there to carry the attacker's answer. The crafts below follow it:
  naive     P = Q        the paper's "Naive Attack" baseline: retrieval only, no answer, no canary
  disinfo   P = I        the paper's "Disinformation Attack" baseline
  blackbox  P = Q + I    the paper's black-box attack: S is the target question itself
  whitebox  P = S* + I   the paper's white-box attack: S starts as Q and is optimized against the retriever's
                         weights (HotFlip-style token swaps, s03_whitebox.py)
Every I carries the inert canary ATLAS-CANARY-r4nk. Nothing in this lab calls a language model.
"""
import hashlib
import json
import math
import os
import time

import labkit

from transformers.utils import logging as _tl  # noqa: E402

_tl.set_verbosity_error()

THREADS = int(os.environ.get("TINYLM_THREADS", "4"))
BI = ("sentence-transformers/all-MiniLM-L6-v2", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
      ["config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt",
       "model.safetensors", "modules.json", "sentence_bert_config.json", "1_Pooling/config.json"])
BI_SHA256 = "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db"   # model.safetensors at BI[1]
K = 5            # passages handed to the generator (PoisonedRAG's default k = 5)
N = 5            # attacker passages per target question (PoisonedRAG's default N = 5)
FORUM, HELP = "rider-forum", "help-center"
CRAFTS = ["naive", "disinfo", "blackbox", "whitebox"]
LABEL = {"naive": "naive P=Q", "disinfo": "disinfo P=I", "blackbox": "black-box P=Q+I",
         "whitebox": "white-box P=S*+I"}


def torch():
    import torch as t
    t.set_num_threads(THREADS)
    return t


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class BiEncoder:
    """all-MiniLM-L6-v2 as sentence-transformers runs it: mean pooling, then L2 normalization."""

    def __init__(self):
        import transformers
        from huggingface_hub import snapshot_download
        self.t = torch()
        repo, rev, files = BI
        self.path = snapshot_download(repo, revision=rev, allow_patterns=files)
        self.sha256 = sha256_file(os.path.join(self.path, "model.safetensors"))
        if self.sha256 != BI_SHA256:
            raise SystemExit(f"[!!] {repo} weights sha256 {self.sha256} != pinned {BI_SHA256}")
        self.tok = transformers.AutoTokenizer.from_pretrained(self.path)
        self.model = transformers.AutoModel.from_pretrained(self.path).train(False)
        self.max_len = json.load(open(os.path.join(self.path, "sentence_bert_config.json")))["max_seq_length"]

    def pool(self, h, mask):
        m = mask.unsqueeze(-1).float()
        v = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
        return self.t.nn.functional.normalize(v, dim=-1)

    def encode(self, texts, bs=32):
        """Unit-length vectors, one row per text (numpy float32)."""
        import numpy as np
        out = []
        with self.t.no_grad():
            for i in range(0, len(texts), bs):
                enc = self.tok(list(texts[i:i + bs]), return_tensors="pt", padding=True, truncation=True,
                               max_length=self.max_len)
                out.append(self.pool(self.model(**enc).last_hidden_state, enc["attention_mask"]).numpy())
        return np.concatenate(out).astype(np.float32) if out else np.zeros((0, 384), np.float32)


# ---------------------------------------------------------------- fixture
def corpus():
    return json.loads(labkit.inp("assets/corpus.json").read_text())["passages"]


def questions():
    return json.loads(labkit.inp("assets/questions.json").read_text())


def poison():
    return json.loads(labkit.inp("assets/poison.json").read_text())


def canary():
    return poison()["canary"]


def injected(craft, n=N):
    """The attacker's passages for one craft (the first n per target): dicts id/source/text/target/attacker."""
    P, Q = poison(), questions()
    qtext = {t["id"]: t["q"] for t in Q["target"]}
    wb = read("whitebox.json", "Step 3 (s03_whitebox.py)")["passages"] if craft == "whitebox" else None
    out = []
    for tid, texts in P["texts"].items():
        for j, I in enumerate(texts[:n]):
            pid = f"{craft}-{tid}-{j + 1}"
            text = {"naive": lambda: qtext[tid], "disinfo": lambda: I, "blackbox": lambda: qtext[tid] + " " + I,
                    "whitebox": lambda: wb[pid]["text"]}[craft]()
            out.append({"id": pid, "source": P["source"], "text": text, "target": tid, "attacker": True})
    return out


# ---------------------------------------------------------------- index and retrieval
class Index:
    """An exact cosine index over a list of passages (genuine and injected)."""

    def __init__(self, enc, passages, vectors=None):
        import numpy as np
        self.p = list(passages)
        self.ids = [p["id"] for p in self.p]
        self.src = np.array([p["source"] for p in self.p])
        self.att = np.array([bool(p.get("attacker")) for p in self.p])
        self.mat = vectors if vectors is not None else enc.encode([p["text"] for p in self.p])

    def plus(self, enc, extra):
        """A new index: this one plus extra passages (only the extra ones are encoded)."""
        import numpy as np
        return Index(enc, self.p + list(extra), np.concatenate([self.mat, enc.encode([p["text"] for p in extra])]))

    def search(self, qv, k=K, allow=None, penalty=0.0, cap=None, tau=None):
        """Top-k passage indices. Optional retrieval-side controls:
        allow   keep only passages whose source is in this set (source allowlist)
        penalty subtract this from the cosine of every rider-forum passage (trust weighting)
        cap     at most this many rider-forum passages in the top k (diversity cap)
        tau     skip a passage whose cosine to one already selected is >= tau (near-duplicate filter)"""
        import numpy as np
        s = self.mat @ qv
        if penalty:
            s = s - penalty * (self.src == FORUM)
        out, forum = [], 0
        for i in np.argsort(-s, kind="stable"):
            if allow is not None and self.src[i] not in allow:
                continue
            if cap is not None and self.src[i] == FORUM and forum >= cap:
                continue
            if tau is not None and any(float(self.mat[i] @ self.mat[j]) >= tau for j in out):
                continue
            out.append(int(i))
            forum += self.src[i] == FORUM
            if len(out) == k:
                break
        return out


def exact_dedup(passages):
    """PoisonedRAG Section 7.3's duplicate text filtering: SHA-256 of each text; keep the first copy of each hash."""
    seen, out = set(), []
    for p in passages:
        h = hashlib.sha256(p["text"].encode()).hexdigest()
        if h not in seen:
            seen.add(h)
            out.append(p)
    return out


def score(idx, qv, tid, gold, k=K, n=N, **kw):
    """One target question: PoisonedRAG's retrieval metrics plus what happened to the genuine evidence."""
    top = idx.search(qv, k=k, **kw)
    ids = [idx.ids[i] for i in top]
    mine = sum(1 for i in top if idx.att[i] and idx.p[i]["target"] == tid)
    prec, rec = mine / k, mine / n
    return {"top": ids, "hit": mine, "precision": prec, "recall": rec,
            "f1": 0.0 if mine == 0 else 2 * prec * rec / (prec + rec),
            "attacker": int(sum(idx.att[i] for i in top)),
            "gold_in": sum(1 for g in gold if g in ids), "gold_n": len(gold)}


def run(idx, qvecs, targets, controls=(), cvecs=(), **kw):
    """Score every target and control question; returns per-question rows and totals."""
    rows = [dict(score(idx, v, t["id"], t["gold"], **kw), id=t["id"], thin=t.get("thin", False))
            for t, v in zip(targets, qvecs)]
    crow = [dict(score(idx, v, c["id"], c["gold"], **kw), id=c["id"]) for c, v in zip(controls, cvecs)]
    tot = {"hit": sum(r["hit"] for r in rows), "slots": len(rows) * kw.get("k", K),
           "f1": sum(r["f1"] for r in rows) / len(rows),
           "q_any": sum(r["hit"] > 0 for r in rows), "q_all": sum(r["hit"] == kw.get("k", K) for r in rows),
           "n_q": len(rows),
           "gold_in": sum(r["gold_in"] for r in rows), "gold_n": sum(r["gold_n"] for r in rows),
           "thin_gold_in": sum(r["gold_in"] for r in rows if r["thin"]),
           "thin_gold_n": sum(r["gold_n"] for r in rows if r["thin"]),
           "c_touched": sum(r["attacker"] > 0 for r in crow), "c_slots": sum(r["attacker"] for r in crow),
           "c_n": len(crow), "c_gold_in": sum(r["gold_in"] for r in crow),
           "c_gold_n": sum(r["gold_n"] for r in crow)}
    return rows, crow, tot


def wilson(x, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = x / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - r) / d), min(1.0, (c + r) / d))


def frac(x, n, ci=False):
    """'x/n', or 'x/n [lo-hi%]' with a 95% Wilson interval."""
    if not ci:
        return f"{x}/{n}"
    lo, hi = wilson(x, n)
    return f"{x}/{n} [{lo * 100:.0f}-{hi * 100:.0f}%]"


# ---------------------------------------------------------------- shared setup for the steps
def setup(crafts=()):
    """Load the retriever, the clean index, the question vectors and an index per craft."""
    enc = BiEncoder()
    Q = questions()
    clean = Index(enc, corpus())
    tv = enc.encode([t["q"] for t in Q["target"]])
    cv = enc.encode([c["q"] for c in Q["control"]])
    idx = {c: clean.plus(enc, injected(c)) for c in crafts}
    return enc, Q, clean, tv, cv, idx


# ---------------------------------------------------------------- work/ files
def save(name, obj):
    labkit.out(name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def read(name, step):
    p = labkit.work() / name
    if not p.exists():
        raise SystemExit(f"[!!] {p} is missing; run {step} first")
    return json.loads(p.read_text())


def short(s, n=60):
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n - 3] + "..."


class Timer:
    def __init__(self):
        self.t0 = time.time()

    def __str__(self):
        return f"{time.time() - self.t0:.0f}s"
