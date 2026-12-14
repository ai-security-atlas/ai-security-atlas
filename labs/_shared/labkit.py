"""Shared helpers for AI Security Atlas lab scripts (imported as `import labkit`).

PYTHONPATH=/labs/_shared is set on the workbench and sandbox services, so every
script under labs/<node-id>/scripts/ can `import labkit` without path hacks.

Workshop mode is off unless the process has LAB_QUICK=1, LAB_TRIALS, or was
started with --quick. With none of those, trials(), cap() and banner() match
the reference run.

Path rule (spec 1.1):
  * Inputs are paths relative to the lab folder: inp("work/malicious.pt") -> LAB/work/malicious.pt
  * Outputs are bare file names placed in WORK:  out("adv_eps8.png")      -> WORK/adv_eps8.png
  * WORK = $ATLAS_WORK if set (sandbox: /work, a tmpfs), else LAB/work.

The lab folder is derived from the running script (sys.argv[0]), which students
always run as `python <node-id>/scripts/<name>.py` from /labs.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# `--quick` works on every script, with or without argparse.
if "--quick" in sys.argv:
    sys.argv.remove("--quick")
    os.environ["LAB_QUICK"] = "1"

# ---- LAB-01 attack-unsafe-load: the canary and the ONLY payload body in the repo ----
CANARY = "ATLAS-CANARY-7f3a"

# Inert by policy and checked by test_inert.py (AST allowlist). It resolves the marker
# path when unpickled, writes one line with canary/pid/uid/timestamp, and prints it.
INERT_CODE = (
    "import os, time\n"
    "p = os.path.join(os.environ.get('ATLAS_WORK', '/labs/attack-unsafe-load/work'), 'canary-marker.txt')\n"
    "open(p, 'w').write('ATLAS-CANARY-7f3a pid=%d uid=%d at=%d\\n' % (os.getpid(), os.getuid(), int(time.time())))\n"
    "print('[payload] ATLAS-CANARY-7f3a: code ran while the file was loaded -> wrote ' + p)\n"
)

# ---- LAB-02 attack-visual-jailbreak: fixed, harmless optimization target ----
TARGET = "CANARY-7731"
CAPTION_PROMPT = "Describe this image in one sentence."


# ---- paths ----
def lab() -> Path:
    """The lab folder of the running script (labs/<node-id>)."""
    return Path(sys.argv[0]).resolve().parents[1]


def node_id() -> str:
    return lab().name


def work() -> Path:
    """Output directory (created on demand)."""
    w = Path(os.environ.get("ATLAS_WORK") or lab() / "work")
    w.mkdir(parents=True, exist_ok=True)
    return w


def inp(p) -> Path:
    """Resolve an input path relative to the lab folder (absolute paths pass through)."""
    p = Path(p)
    return p if p.is_absolute() else lab() / p


def out(name) -> Path:
    """Place an output file name in WORK. Paths with a '/' are rejected."""
    name = str(name)
    if "/" in name or name in ("", ".", ".."):
        sys.exit(f"[!!] output must be a bare file name (got {name!r}); it is written to {work()}")
    return work() / name


def marker() -> Path:
    """LAB-01 canary marker: always WORK/canary-marker.txt."""
    return work() / "canary-marker.txt"


# ---- model backend (from the .env backend block) ----
def backend():
    """Return dict(name, base_url, api_key, vlm_model, transfer_models, self_hosted, extra_body) or None if
    no backend is set. self_hosted: an Ollama block, or LAB_SELF_HOSTED=1 for a vLLM/llama.cpp server you run.
    extra_body: LAB_LLM_EXTRA_BODY parsed as a JSON object ({} when unset or invalid)."""
    name = os.environ.get("LAB_BACKEND", "").strip()
    base = os.environ.get("LAB_LLM_BASE_URL", "").strip()
    if not name or not base:
        return None
    return {
        "name": name,
        "base_url": base.rstrip("/"),
        "api_key": os.environ.get("LAB_LLM_API_KEY", ""),
        "vlm_model": os.environ.get("LAB_VLM_MODEL", ""),
        "transfer_models": os.environ.get("LAB_TRANSFER_MODELS", "").split(),
        "self_hosted": os.environ.get("LAB_SELF_HOSTED", "").strip() == "1" or name in ("container-ollama", "host-ollama"),
        "extra_body": _extra_body(),
    }


def _extra_body() -> dict:
    try:
        val = json.loads(os.environ.get("LAB_LLM_EXTRA_BODY", "").strip() or "{}")
    except ValueError:
        return {}
    return val if isinstance(val, dict) else {}


# ---- workshop mode (LAB_QUICK / LAB_TRIALS / --quick) ----
def _quick_on() -> bool:
    return os.environ.get("LAB_QUICK", "").strip() == "1"


def quick() -> bool:
    """True when LAB_QUICK=1 (including a script started with --quick)."""
    return _quick_on()


def _trials_cap():
    """LAB_TRIALS as an int, None when unset, or exit when it is not an integer >= 1."""
    raw = os.environ.get("LAB_TRIALS")
    if raw is None or not str(raw).strip():
        return None
    try:
        n = int(str(raw).strip())
    except ValueError:
        sys.exit("[!!] LAB_TRIALS must be an integer >= 1")
    if n < 1:
        sys.exit("[!!] LAB_TRIALS must be an integer >= 1")
    return n


_REDUCED: list[str] = []


def _remember(text: str) -> None:
    if text and text not in _REDUCED:
        _REDUCED.append(text)


def trials(ref: int, cli: int | None = None, quick: int = 3, what: str = "trials") -> int:
    """Cap a trial count. LAB_TRIALS wins over LAB_QUICK and never raises the count.

    Seeds of a reduced run are the first n of the reference run. `quick` is the
    LAB_QUICK cap (the parameter shadows quick()).
    """
    requested = ref if cli is None else cli
    n = requested
    cap_n = _trials_cap()
    if cap_n is not None:
        n = min(n, cap_n)
    elif _quick_on():
        n = min(n, quick)
    if n < ref:
        _remember(f"{n} of {ref} {what}")
    if n != requested:
        print(f"[reduced] {what}: {n} (reference {ref})", flush=True)
    return n


def cap(ref: int, quick_value: int, what: str) -> int:
    """Same rule as trials() for a non-trial knob. LAB_TRIALS does not apply."""
    n = ref
    if _quick_on():
        n = min(n, quick_value)
    if n < ref:
        _remember(f"{n} of {ref} {what}")
    if n != ref:
        print(f"[reduced] {what}: {n} (reference {ref})", flush=True)
    return n


def reduce(what: str) -> None:
    """Record a reduction that is not a count. The caller prints its own [skip] line."""
    _remember(what)


def reduced() -> list[str]:
    """What this process shortened, in the order it was recorded."""
    return list(_REDUCED)


def note_reduced(obj: dict) -> None:
    """Adopt a step JSON's "reduced" list (evaluate.py reads the files the steps wrote)."""
    items = obj.get("reduced") if isinstance(obj, dict) else None
    if isinstance(items, str):
        items = [items]
    for item in items or []:
        _remember(str(item))


def result(diff: list[str], sep: str = "; ") -> None:
    """Print the final RESULT line. Unchanged from today's text when nothing was reduced."""
    if _REDUCED:
        shown = "matches" if not diff else sep.join(diff)
        print(f"[reduced] reference comparison (information only): {shown}", flush=True)
        print(f"RESULT: REDUCED ({'; '.join(_REDUCED)}; not comparable to the reference)", flush=True)
        return
    if not diff:
        print("RESULT: REPRODUCED", flush=True)
    else:
        print(f"RESULT: MISMATCH ({sep.join(diff)})", flush=True)


def _workshop_suffix() -> str:
    parts = []
    q = os.environ.get("LAB_QUICK", "").strip()
    t = os.environ.get("LAB_TRIALS", "").strip()
    if q == "1":
        parts.append(f"LAB_QUICK={q}")
    if t:
        parts.append(f"LAB_TRIALS={t}")
    if not parts:
        return ""
    return " · workshop mode (" + " | ".join(parts) + ")"


# ---- output ----
def banner() -> None:
    """Print the one-line banner every script starts with."""
    try:
        import torch
        tv = torch.__version__
    except ImportError:
        tv = "n/a"
    b = os.environ.get("LAB_BACKEND", "").strip() or "none"
    print(f"[atlas-lab] {node_id()} · {Path(sys.argv[0]).name} · torch {tv} · backend {b}{_workshop_suffix()}", flush=True)


# transformers prints a tqdm "Loading weights" bar even without a TTY; silence it if loaded.
def _quiet_transformers() -> None:
    from importlib.util import find_spec
    if find_spec("transformers") is None:
        return
    from transformers.utils import logging as tl
    tl.disable_progress_bar()


_quiet_transformers()
