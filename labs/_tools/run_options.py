#!/usr/bin/env python3
"""Generate the "## Run Options" block of every lab README from labs/backends.yaml (stdlib only).

    python3 labs/_tools/run_options.py                         # same as --check
    python3 labs/_tools/run_options.py --check [<lab> ...]     # exit 1 and list every problem
    python3 labs/_tools/run_options.py --write [<lab> ...]     # rewrite the generated parts in place
    python3 labs/_tools/run_options.py --matrix [<lab> ...]    # print the labs x run paths grid

Inputs:
  * labs/backends.yaml: the run paths ("entries"), what each one supports (with a source for every
    value), the need tokens and the 4 tabs.
  * labs/run-results.yaml: end-to-end runs recorded by verify.py --e2e --record.
  * each lab README: front matter `needs: [..]`, `model_backend`, `last_tested`, `tested_on`, the
    step tags "> Model backend: [optional · ]chat · tools (free text)" under the steps that call a model,
    and "> Host: apple-silicon (free text)" under a step that runs on the host and needs that host
    (cloud-stack paths skip it; every other path shows it as a caveat).
Generated (never edit by hand):
  * labs/<lab>/README.md: everything between the run-options begin/end markers under "## Run Options".
    A hand-written "**Lab notes**" list may follow the end marker.
  * labs/RUNNING-IN-THE-CLOUD.md: the regions between "run-options:<name>:begin/end" markers (skipped
    while the file or its markers do not exist).
With lab names, --check and --write touch only those READMEs. Without names they process every lab
in labs/learning-path.yaml plus RUNNING-IN-THE-CLOUD.md. --write is idempotent and writes nothing when
backends.yaml or run-results.yaml has problems; a README it cannot render (no `needs:`, a bad step tag)
is reported and left as it is.
"""

import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import learning_path  # noqa: E402  (same folder; stdlib only)
from verify import parse_sections  # noqa: E402

LABS = Path(__file__).resolve().parents[1]
BACKENDS_FILE = LABS / "backends.yaml"
RESULTS_FILE = LABS / "run-results.yaml"
DOC = LABS / "RUNNING-IN-THE-CLOUD.md"
DOC_LINK = "../RUNNING-IN-THE-CLOUD.md"

TOKENS = ["white-box", "serving", "chat", "tools", "vision", "judge", "multi-model", "logprobs", "seed",
          "models-list", "ollama-native", "own-server"]
STACK_TOKENS = {"white-box", "serving"}
MODEL_TOKENS = set(TOKENS) - STACK_TOKENS
CAP_VALUES = ["supported", "setup", "limited", "model-dependent", "unknown", "unsupported"]  # best first
MODEL_CAPS = ["chat", "tools", "vision", "judge", "logprobs", "seed", "models_list", "ollama_native", "own_server"]
STACK_CAPS = ["white_box", "serving"]
KIND_TAB = {"local": "local", "cloud-gpu": "gpu-server", "cloud-stack": "cloud-stack",
            "hosted-api": "hosted-api", "managed-notebook": "none"}
TAB_IDS = ["local", "gpu-server", "cloud-stack", "hosted-api"]
LAB_BACKENDS = ["container-ollama", "host-ollama", "external-api"]
TESTING = {"allowed": "allowed", "approval-required": "needs approval", "prohibited": "prohibited",
           "unclear": "unclear"}
VERDICTS = ["runs", "caveats", "unknown", "partial", "no", "n-a"]  # best first
VERDICT_TEXT = {"runs": "runs every step", "caveats": "runs every step, with caveats",
                "no": "cannot run this lab", "n-a": "not needed for this lab"}
BEGIN = "<!-- run-options:begin (generated from backends.yaml by _tools/run_options.py; do not edit by hand) -->"
END = "<!-- run-options:end -->"
DOC_REGIONS = ["paths-local", "paths-gpu", "paths-stack", "paths-hosted", "caps", "labs", "terms", "runs"]
PATH_REGION_TAB = {"paths-local": "local", "paths-gpu": "gpu-server", "paths-stack": "cloud-stack",
                   "paths-hosted": "hosted-api"}
TAG = "> Model backend:"
HOST_TAG = "> Host:"
HOSTS = {"apple-silicon": "an Apple Silicon Mac"}  # host tag token -> what the host must be
SEV = {"RUN": 0, "SETUP": 1, "CAVEAT": 2, "DEGRADE": 3, "UNKNOWN": 4, "SKIP": 5}  # step status, best first
LAB_NOTES = "**Lab notes**"
CAP_LABEL = {"chat": "chat", "tools": "tools", "vision": "vision", "judge": "several models",
             "logprobs": "logprobs", "seed": "seed", "models_list": "GET /models", "ollama_native": "Ollama /api",
             "own_server": "own server", "white_box": "white-box", "serving": "serving"}

LEAD_MODEL = "Scripts run in the workbench container wherever Docker runs; only model calls leave it."
LEAD_SERVING = "This lab needs no model backend; it starts its own model server in Compose."
LEAD_NONE = "This lab calls no model."
LEAD_PICK = ("Pick where to run it; [Running in the cloud](../RUNNING-IN-THE-CLOUD.md) has the full setup for "
             "every path. On the Atlas site your choice is remembered across labs.")
WARNING = ["> [!WARNING]",
           "> Never publish a model server port (11434, 8000) to the internet; reach a cloud GPU only through an "
           "SSH tunnel or Tailscale. An exposed Ollama port is what [LAB-54](../attack-weight-theft/README.md) "
           "attacks. With a hosted API, this lab's prompts and fixtures leave your machine, and attacking a "
           "provider's model can break its terms and trip its abuse monitoring."]
NA_TEXT = {
    "white-box": "This lab sends nothing to a model server: it needs the model's weights and gradients inside "
                 "the workbench, which no API exposes. Run it on your machine or in the cloud.",
    "serving": "This lab starts its own model server inside the Compose stack; it needs no model server of "
               "yours. Run it on your machine or in the cloud.",
    "none": "No step calls a model, so there is nothing to send to a model server. Run it on your machine or "
            "in the cloud.",
}
HOSTED_LEAD = ("`.env` block (c) with the provider's base URL, key and model ids; Setup 1 row `external-api`. "
               "Per-provider blocks: [Hosted model APIs](../RUNNING-IN-THE-CLOUD.md#hosted-model-apis).")

# backends.yaml / run-results.yaml validation
SOURCE = re.compile(r"^(https://\S+|repo:labs/[^:\s]+(:\d+(-\d+)?)?|run:\S+|definition)$")
ENV_VALUE = re.compile(r'^(https?://\S+|YOUR_[A-Z_]+(\.[\w.-]+)?|ollama|[\w./:@-]+( [\w./:@-]+)*|"[^"]*")$')
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SECRET = re.compile(r"\bsk-|\bgsk_|AKIA[0-9A-Z]{16}|AIza")
LONG_RUN = re.compile(r"[A-Za-z0-9+/=]{32,}")
URL = re.compile(r"https?://\S+")
# plain (unquoted) scalars that PyYAML would read as a bool, null, float or date
UNSAFE_PLAIN = re.compile(r"^(?:- |[\w-]+:\s+)(yes|no|true|false|on|off|null|~|[-+]?\d*\.\d+|\d{4}-\d{2}-\d{2})$", re.I)
ENTRY_KEYS = {"id", "label", "kind", "tab", "tier", "reference", "lab_backend", "env_block", "env", "how", "brief",
              "brief_no_model", "setup", "models", "caps", "cost", "terms", "data", "filter", "warnings", "sources",
              "reason"}
NEED_ALL = ["id", "label", "kind", "tab", "brief", "setup", "cost", "terms", "data", "warnings", "sources"]
NEED_SERVER = ["lab_backend", "env_block", "env", "how", "models", "caps"]  # every kind but managed-notebook
RESULT_FIELDS = ["lab", "entry", "date", "by", "commit", "outcome", "ran", "skipped", "failed", "server", "models",
                 "stack", "reference_checks"]
STEP_ID = re.compile(r"([SD])(\d+)")


# ---------------------------------------------------------------- load + validate the data files
def raw_text_problems(text):
    """Line-level checks the parser cannot see: PyYAML-only types and anything that looks like a secret."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if UNSAFE_PLAIN.match(s):
            out.append(f"line {n}: quote this value (PyYAML would read it as a bool, null, float or date)")
        bare = URL.sub("", line)
        if SECRET.search(line) or any(re.search(r"\d", r) and re.search(r"[A-Za-z]", r) for r in LONG_RUN.findall(bare)):
            out.append(f"line {n}: looks like a key or token; only placeholders such as YOUR_API_KEY belong here")
    return out


def is_str(v):
    return isinstance(v, str) and v.strip() != ""


def check_source(where, src, cap=None):
    if not isinstance(src, str) or not SOURCE.match(src):
        return [f"{where}: source must be an https URL, repo:labs/<path>[:lines], run:<id> or definition"]
    if src == "definition" and cap not in ("ollama_native", "own_server", "terms"):
        return [f"{where}: source definition is allowed only for ollama_native, own_server and terms"]
    if src.startswith("repo:") and not (LABS.parent / src[5:].split(":")[0]).exists():
        return [f"{where}: {src[5:].split(':')[0]} does not exist"]
    return []


def check_caps(where, e):
    out, caps = [], e.get("caps")
    want = MODEL_CAPS + (STACK_CAPS if e.get("kind") in ("local", "cloud-stack") else [])
    if not isinstance(caps, dict) or sorted(caps) != sorted(want):
        return [f"{where}: caps must have exactly {', '.join(want)}"]
    for name in want:
        c, w = caps[name], f"{where}: caps.{name}"
        if not isinstance(c, dict) or c.get("value") not in CAP_VALUES:
            out.append(f"{w}: value must be one of {' | '.join(CAP_VALUES)}")
            continue
        extra = set(c) - {"value", "source", "note", "kind", "max_k"}
        if extra:
            out.append(f"{w}: unknown key(s) {', '.join(sorted(extra))}")
        if c["value"] == "unknown":
            if not is_str(c.get("note")):
                out.append(f"{w}: unknown needs a note that says what is missing")
        elif "source" not in c:
            out.append(f"{w}: {c['value']} needs a source")
        if "source" in c:
            out += check_source(w, c["source"], name)
        if "note" in c and not is_str(c["note"]):
            out.append(f"{w}: note must be a non-empty string")
        if name == "logprobs" and c["value"] not in ("unknown", "unsupported"):
            if c.get("kind") not in ("top-k", "full") or not isinstance(c.get("max_k"), int) or c["max_k"] < 1:
                out.append(f"{w}: needs kind: top-k | full and max_k: <int>")
        elif "kind" in c or "max_k" in c:
            out.append(f"{w}: kind and max_k belong only on a known logprobs value")
    return out


def check_entry(e, seen):
    where = f"entry {e.get('id')!r}"
    out = [f"{where}: missing {k}" for k in NEED_ALL if k not in e]
    out += [f"{where}: unknown key(s) {', '.join(sorted(set(e) - ENTRY_KEYS))}"] if set(e) - ENTRY_KEYS else []
    if not isinstance(e.get("id"), str) or not KEBAB.match(e["id"]):
        out.append(f"{where}: id must be kebab-case")
    elif e["id"] in seen:
        out.append(f"{where}: duplicate id")
    seen.add(e.get("id"))
    if not is_str(e.get("label")) or '"' in e["label"]:
        out.append(f"{where}: label must be a string without '\"'")
    kind = e.get("kind")
    if kind not in KIND_TAB:
        return out + [f"{where}: kind must be one of {' | '.join(KIND_TAB)}"]
    if e.get("tab") != KIND_TAB[kind]:
        out.append(f"{where}: kind {kind} goes in tab {KIND_TAB[kind]}")
    for k in ("brief", "cost", "data") + (("how",) if kind != "managed-notebook" else ()):
        if k in e and not is_str(e[k]):
            out.append(f"{where}: {k} must be a non-empty string")
    for k in ("setup", "warnings", "sources"):
        if k in e and (not isinstance(e[k], list) or not e[k] or not all(is_str(x) for x in e[k])):
            out.append(f"{where}: {k} must be a non-empty list of strings")
    out += [f"{where}: sources: {s!r} is not an https URL" for s in e.get("sources") or []
            if isinstance(s, str) and not s.startswith("https://")]
    t = e.get("terms")
    if not isinstance(t, dict) or not {"url", "testing", "quote", "source"} <= set(t) <= {"url", "testing", "quote", "source", "note"}:
        out.append(f"{where}: terms must have url, testing, quote, source and optionally note")
    else:
        if not (str(t["url"]).startswith("https://") or (t["source"] == "definition" and str(t["url"]).startswith("#"))):
            out.append(f"{where}: terms.url must be an https URL (or a #section of RUNNING-IN-THE-CLOUD.md"
                       " when the source is definition)")
        if "note" in t and not is_str(t["note"]):
            out.append(f"{where}: terms.note must be a non-empty string")
        if t["testing"] not in TESTING:
            out.append(f"{where}: terms.testing must be one of {' | '.join(TESTING)}")
        if not is_str(t["quote"]):
            out.append(f"{where}: terms.quote is required")
        out += check_source(f"{where}: terms", t["source"], "terms")
    if "brief_no_model" in e and kind not in ("local", "cloud-stack"):
        out.append(f"{where}: brief_no_model belongs only on local and cloud-stack entries")
    if kind == "managed-notebook":
        out += [f"{where}: missing reason"] if not is_str(e.get("reason")) else []
        out += [f"{where}: {k} does not apply to a managed notebook" for k in NEED_SERVER + ["tier", "filter"] if k in e]
        return out
    out += [f"{where}: missing {k}" for k in NEED_SERVER if k not in e]
    if kind == "hosted-api":
        if e.get("tier") not in ("open-weight", "frontier"):
            out.append(f"{where}: tier must be open-weight | frontier")
        if not is_str(e.get("filter")):
            out.append(f"{where}: filter is required for a hosted API")
    elif "tier" in e:
        out.append(f"{where}: tier belongs only on hosted-api entries")
    if e.get("lab_backend") not in LAB_BACKENDS:
        out.append(f"{where}: lab_backend must be one of {' | '.join(LAB_BACKENDS)}")
    if e.get("env_block") not in ("a", "b", "c"):
        out.append(f"{where}: env_block must be a | b | c")
    env = e.get("env")
    if not isinstance(env, dict) or not env:
        out.append(f"{where}: env must be a map VAR: value")
    else:
        for k, v in env.items():
            if not isinstance(v, str) or not ENV_VALUE.match(v):
                out.append(f"{where}: env.{k}: {v!r} is not a placeholder or public value")
            elif k.endswith("_API_KEY") and v not in ("YOUR_API_KEY", "ollama"):
                out.append(f"{where}: env.{k} must be YOUR_API_KEY or ollama")
        if env.get("LAB_BACKEND", e.get("lab_backend")) != e.get("lab_backend"):
            out.append(f"{where}: env.LAB_BACKEND differs from lab_backend")
    m = e.get("models")
    if not isinstance(m, dict) or set(m) != {"chat", "judge", "vision", "source"}:
        out.append(f"{where}: models must have exactly chat, judge, vision, source")
    else:
        out += check_source(f"{where}: models", m["source"])
    return out + check_caps(where, e)


def check_backends(b):
    """Problems in the parsed backends.yaml (without the file prefix)."""
    if not isinstance(b, dict):
        return ["the top level must be a map"]
    out = []
    if b.get("version") != 1:
        out.append("version must be 1")
    if not DATE.match(str(b.get("checked", ""))):
        out.append('checked must be "YYYY-MM-DD"')
    if b.get("cap_values") != CAP_VALUES:
        out.append(f"cap_values must be, in order: {', '.join(CAP_VALUES)}")
    toks = b.get("tokens") or []
    if [t.get("id") for t in toks if isinstance(t, dict)] != TOKENS:
        out.append(f"tokens must be, in order: {', '.join(TOKENS)}")
    for t in toks:
        w, family = f"token {t.get('id')!r}", "stack" if t.get("id") in STACK_TOKENS else "model"
        if t.get("family") != family or t.get("cap") not in (STACK_CAPS if family == "stack" else MODEL_CAPS):
            out.append(f"{w}: family must be {family} with a {family} cap")
        if t.get("missing") not in ("skip", "degrade") or (t.get("missing") == "degrade") != is_str(t.get("degrade_note")):
            out.append(f"{w}: missing must be skip | degrade; degrade (only) needs a degrade_note")
        if not is_str(t.get("label")) or '"' in t["label"] or not is_str(t.get("unmet")):
            out.append(f"{w}: label (without '\"') and unmet are required")
    tabs = b.get("tabs") or []
    if [t.get("id") for t in tabs if isinstance(t, dict)] != TAB_IDS:
        out.append(f"tabs must be, in order: {', '.join(TAB_IDS)}")
    for t in tabs:
        if not is_str(t.get("label")) or '"' in t["label"] or not is_str(t.get("intro")) or not isinstance(t.get("notes"), list):
            out.append(f"tab {t.get('id')!r}: label (without '\"'), intro and notes (a list) are required")
    entries, seen = b.get("entries") or [], set()
    for e in entries:
        out += check_entry(e, seen) if isinstance(e, dict) else ["each entry must be a map"]
    refs = [e.get("id") for e in entries if isinstance(e, dict) and "reference" in e]
    if len(refs) != 1 or any(e.get("reference") != "reference" or e.get("kind") != "local"
                             for e in entries if isinstance(e, dict) and "reference" in e):
        out.append(f'exactly one local entry carries reference: "reference" (found {refs})')
    for tab in TAB_IDS:
        if not any(isinstance(e, dict) and e.get("tab") == tab for e in entries):
            out.append(f"tab {tab} has no entry")
    return out


def check_results(r, entry_ids, labs):
    if not isinstance(r, dict) or set(r) != {"results"} or not isinstance(r["results"], list):
        return ["the file must hold only 'results:' with a list ([] when empty)"]
    out = []
    for i, row in enumerate(r["results"], 1):
        w = f"results row {i}"
        if not isinstance(row, dict) or sorted(row) != sorted(RESULT_FIELDS):
            out.append(f"{w}: fields must be exactly {', '.join(RESULT_FIELDS)}")
            continue
        if not all(isinstance(v, str) for v in row.values()):
            out.append(f"{w}: every value is a double-quoted string")
            continue
        if row["lab"] not in labs:
            out.append(f"{w}: lab {row['lab']!r} is not in labs/learning-path.yaml")
        if row["entry"] not in entry_ids:
            out.append(f"{w}: entry {row['entry']!r} is not in backends.yaml")
        if not DATE.match(row["date"]):
            out.append(f"{w}: date must be YYYY-MM-DD")
        if row["outcome"] not in ("pass", "partial", "fail"):
            out.append(f"{w}: outcome must be pass | partial | fail")
        if any("://" in v for v in row.values()):
            out.append(f"{w}: no URLs in a result row")
        if "@" in row["by"]:
            out.append(f"{w}: by is a name, never an email")
    return out


_lab_order = None


def lab_order():
    """Labs in learning-path order (falls back to every lab folder when the path cannot be read)."""
    global _lab_order
    if _lab_order is None:
        path, _ = learning_path.load()
        _lab_order = path["order"] if path else learning_path.lab_folders()
    return _lab_order


def load():
    """-> (data | None, problems). data = {tokens, tabs, entries, entry, results, checked}."""
    parsed, problems = {}, []
    for key, path in (("backends", BACKENDS_FILE), ("results", RESULTS_FILE)):
        where = f"labs/{path.name}"
        try:
            text = path.read_text(encoding="utf-8")
            parsed[key] = learning_path.parse_yaml(text)
        except (OSError, ValueError) as e:
            return None, [f"{where}: {e}"]
        problems += [f"{where}: {p}" for p in raw_text_problems(text)]
    b = parsed["backends"]
    problems += [f"labs/backends.yaml: {p}" for p in check_backends(b)]
    if problems:
        return None, problems
    entries = b["entries"]
    problems += [f"labs/run-results.yaml: {p}" for p in
                 check_results(parsed["results"], {e["id"] for e in entries}, set(lab_order()))]
    data = {"checked": b["checked"], "tokens": {t["id"]: t for t in b["tokens"]}, "tabs": b["tabs"],
            "entries": entries, "entry": {e["id"]: e for e in entries},
            "results": parsed["results"].get("results") or [] if isinstance(parsed["results"], dict) else []}
    return data, problems


_data_cache = None


def _data():
    """backends.yaml + run-results.yaml, loaded once; raises SystemExit when they have problems."""
    global _data_cache
    if _data_cache is None:
        data, problems = load()
        if data is None or problems:
            raise SystemExit("run_options: fix these first:\n" + "\n".join(problems))
        _data_cache = data
    return _data_cache


# ---------------------------------------------------------------- lab README facts
def read_front_matter(text):
    """needs, model_backend, last_tested, tested_on, compose_profiles (inline lists become lists)."""
    out = {}
    if not text.startswith("---\n"):
        return out
    end = text.find("\n---\n", 4)
    for line in text[4:end].splitlines():
        m = re.match(r"^(needs|model_backend|last_tested|tested_on|compose_profiles):[ \t]*(.*?)\s*$", line)
        if not m:
            continue
        v = m.group(2)
        q = re.match(r'"((?:[^"\\]|\\.)*)"', v)
        if q:
            v = q.group(1)
        else:
            v = re.sub(r"(^|\s+)#.*$", "", v).strip()
            if v.startswith("[") and v.endswith("]"):
                v = [x.strip() for x in v[1:-1].split(",") if x.strip()]
        out[m.group(1)] = v
    return out


def parse_tag(line):
    """'> Model backend: optional · chat · tools (transfer rows only)' -> (tokens, optional, problem)."""
    rest = line[len(TAG):].strip()
    m = re.fullmatch(r"(.*?)(?:\s+\((.+)\))?", rest)
    core = m.group(1).strip()
    parts = [p.strip() for p in core.split("·")]
    optional = parts[:1] == ["optional"]
    toks = parts[1:] if optional else parts
    if any(p in LAB_BACKENDS for p in toks):
        return None, optional, f"tag {rest!r} names backends; list need tokens instead (e.g. 'chat · tools')"
    bad = [p for p in toks if p not in MODEL_TOKENS]
    if not toks or bad or not core:
        what = f"unknown token(s) {', '.join(repr(b) for b in bad)}" if bad and any(bad) else "no token"
        return None, optional, (f"tag {rest!r}: {what} (model tokens: "
                                f"{', '.join(t for t in TOKENS if t in MODEL_TOKENS)})")
    if core != " · ".join(parts):
        return None, optional, f"tag {rest!r}: separate tokens with ' · '"
    if toks != sorted(set(toks), key=TOKENS.index):
        return None, optional, f"tag {rest!r}: tokens must be unique and in the order {', '.join(TOKENS)}"
    if "chat" not in toks and toks not in (["ollama-native"], ["models-list"]):
        return None, optional, f"tag {rest!r}: must contain chat (only a bare ollama-native or models-list tag may omit it)"
    return toks, optional, None


def parse_host_tag(line):
    """'> Host: apple-silicon (with uv)' -> (token, free text, problem)."""
    rest = line[len(HOST_TAG):].strip()
    m = re.fullmatch(r"([\w-]+)(?:\s+\((.+)\))?", rest)
    if not m or m.group(1) not in HOSTS:
        return None, "", f"host tag {rest!r}: use '{HOST_TAG} <host>[ (<free text>)]' with host one of {', '.join(HOSTS)}"
    return m.group(1), m.group(2) or "", None


def step_name(sid):
    if sid.startswith("SETUP"):
        return f"Setup {sid[5:]}"
    if sid in ("EVAL", "CLEANUP"):
        return "Evaluate" if sid == "EVAL" else "Cleanup"
    return sid[1:] if sid.startswith("S") else sid


def fmt_steps(sids, word=True):
    """['SETUP3', 'S3', 'S4', 'S5', 'D1', 'EVAL'] -> 'Setup 3, Steps 3–5, D1, Evaluate'
    (word=False drops 'Step(s) '). Runs of 3 or more consecutive steps compress with an en dash."""
    out, first, count, i = [], None, 0, 0
    while i < len(sids):
        m = STEP_ID.fullmatch(sids[i])
        if not m:
            out.append(step_name(sids[i]))
            i += 1
            continue
        j = i
        while j + 1 < len(sids):
            n = STEP_ID.fullmatch(sids[j + 1])
            if not n or n.group(1) != m.group(1) or int(n.group(2)) != int(m.group(2)) + j + 1 - i:
                break
            j += 1
        names = [step_name(s) for s in sids[i:j + 1]]
        first = len(out) if first is None else first
        count += len(names)
        out += [f"{names[0]}–{names[-1]}"] if len(names) >= 3 else names
        i = j + 1
    if word and first is not None:
        out[first] = ("Steps " if count > 1 else "Step ") + out[first]
    return ", ".join(out)


def lab_info(lab, text=None):
    """Front matter, tagged steps [(sid, heading, tokens, optional)], host-tagged steps [(sid, host, text)],
    Setup 1 row names and the blocking problems (no needs, bad tags) of one README. Never raises on README content."""
    if text is None:
        text = (LABS / lab / "README.md").read_text(encoding="utf-8")
    fm, lp = read_front_matter(text), learning_path.front_matter(text)
    info = {"lab": lab, "text": text, "needs": fm.get("needs"), "model_backend": fm.get("model_backend"),
            "last_tested": fm.get("last_tested", ""), "tested_on": fm.get("tested_on", ""),
            "compose_profiles": fm.get("compose_profiles") if isinstance(fm.get("compose_profiles"), list) else [],
            "has_compose": (LABS / lab / "compose.yaml").exists(), "lab_id": lp.get("lab_id", lab),
            "title": lp.get("title", ""), "steps": [], "host_steps": [], "setup1_rows": [], "problems": [], "order": []}
    for sid, heading, body in parse_sections(text):
        info["order"].append(sid)
        if sid == "SETUP1":
            for line in body:
                cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
                if cells and cells[0] and cells[0] != "Backend" and not cells[0].startswith(":--"):
                    info["setup1_rows"].append(cells[0].strip("`").lower())
        tags = [line for line in body if line.startswith(TAG)]
        if len(tags) > 1:
            info["problems"].append(f"{fmt_steps([sid])} has {len(tags)} '{TAG}' lines (one per step)")
        if tags:
            toks, optional, problem = parse_tag(tags[0])
            if problem:
                info["problems"].append(f"{fmt_steps([sid])}: {problem}")
            else:
                info["steps"].append((sid, heading, toks, optional))
        hosts = [line for line in body if line.startswith(HOST_TAG)]
        if len(hosts) > 1:
            info["problems"].append(f"{fmt_steps([sid])} has {len(hosts)} '{HOST_TAG}' lines (one per step)")
        if hosts:
            host, text, problem = parse_host_tag(hosts[0])
            if problem:
                info["problems"].append(f"{fmt_steps([sid])}: {problem}")
            else:
                info["host_steps"].append((sid, host, text))
    needs = info["needs"]
    if needs is None:
        info["problems"].insert(0, "front matter has no 'needs:' line (it replaces 'backends:'; "
                                   "see labs/_template/README.md)")
    elif not isinstance(needs, list):
        info["problems"].insert(0, "needs must be an inline list such as [white-box, chat] ([] when none)")
    else:
        bad = [t for t in needs if t not in TOKENS]
        if bad:
            info["problems"].insert(0, f"needs: unknown token(s) {', '.join(bad)} (known: {', '.join(TOKENS)})")
        elif needs != sorted(set(needs), key=TOKENS.index):
            info["problems"].insert(0, f"needs must be unique and in the order {', '.join(TOKENS)}")
    return info


def rule_problems(info):
    """The lab-level rules of §2.3 that do not block rendering."""
    out, needs = [], info["needs"]
    model = [t for t in needs if t in MODEL_TOKENS]
    used = {t for s in info["steps"] for t in s[2]}
    if set(model) != used:
        out.append(f"the model tokens in needs ({', '.join(model) or 'none'}) differ from the union of the step "
                   f"tags ({', '.join(t for t in TOKENS if t in used) or 'none'})")
    mb = info["model_backend"]
    if (mb == "none") != (not model):
        out.append("model_backend: none if and only if needs has no model token")
    if mb == "required" and not any(not s[3] for s in info["steps"]):
        out.append("model_backend: required needs at least one step tag without 'optional'")
    # The shared serving profile always means a model server; a lab-local compose.yaml may hold one
    # (LAB-54's victim Ollama) or something else (a pinned browser or toolchain image), so it allows
    # serving without requiring it.
    profile = "serving" in info["compose_profiles"]
    if profile and "serving" not in needs:
        out.append("needs must list serving when compose_profiles has serving")
    if "serving" in needs and not (profile or info["has_compose"]):
        out.append("needs lists serving only when compose_profiles has serving or the lab has its own compose.yaml")
    return out


# ---------------------------------------------------------------- compatibility
def step_status(step, entry, data=None):
    """(status, text) of one tagged step on one entry: RUN | SETUP | CAVEAT | DEGRADE | UNKNOWN | SKIP.
    Each capability short of supported maps to a status; the worst status (SEV) decides, and the text
    joins their notes, worst first."""
    data = data or _data()
    found = []
    for t in step[2]:
        tok = data["tokens"][t]
        cap = entry["caps"].get(tok["cap"]) or {"value": "unknown", "note": f"{tok['cap']} is not listed"}
        value = cap["value"]
        if t == "logprobs" and value not in ("unknown", "unsupported") and cap.get("max_k", 0) < 5:
            value = "unsupported"
        if value == "supported":
            continue
        note = cap.get("note", "")
        if value == "unsupported" and tok["missing"] == "degrade":
            status, text = "DEGRADE", tok["degrade_note"]
        elif value == "unsupported":
            reason = tok["unmet"].format(entry=entry["label"])
            status, text = "SKIP", f"{reason} ({note})" if note else reason
        else:
            status = {"setup": "SETUP", "limited": "CAVEAT", "model-dependent": "CAVEAT", "unknown": "UNKNOWN"}[value]
            text = f"{tok['label']}: {note or value}"
        found.append((status, text))
    if not found:
        return "RUN", ""
    found.sort(key=lambda f: -SEV[f[0]])
    return found[0][0], "; ".join(dict.fromkeys(t for _, t in found))


def host_status(host_step, entry):
    """(status, text) of one host-tagged step: SKIP on a cloud-stack entry (the lab runs on a cloud
    machine), CAVEAT elsewhere (the host is whatever machine the learner has)."""
    _, host, extra = host_step
    text = f"runs on the host and needs {HOSTS[host]}" + (f" ({extra})" if extra else "")
    return ("SKIP" if entry["kind"] == "cloud-stack" else "CAVEAT"), text


def grouped(pairs):
    """[(sid, text)] -> ['Steps 3–5: text', ...], one item per distinct text, in first-seen order."""
    by = {}
    for sid, text in pairs:
        by.setdefault(text, []).append(sid)
    return [f"{fmt_steps(sids)}: {text}" for text, sids in by.items()]


def compat(lab, entry_id, data=None):
    """Verdict of one lab on one entry: {status, text, skips [(sid, reason)], caveats [str], steps {sid: status},
    details [str] (for the README bullet), why [str] (for the hosted table)}. `lab` is a name or a lab_info dict."""
    data = data or _data()
    info = lab if isinstance(lab, dict) else lab_info(lab)
    entry, needs = data["entry"][entry_id], info["needs"] or []
    model = [t for t in needs if t in MODEL_TOKENS]
    res = {"status": "", "text": "", "skips": [], "caveats": [], "steps": {}, "details": [], "why": []}
    if entry["kind"] in ("cloud-gpu", "hosted-api") and not model:
        return dict(res, status="n-a", text=VERDICT_TEXT["n-a"])
    stack_no, stack_unknown, stack_caveats = [], [], []
    if entry["kind"] in ("local", "cloud-stack"):
        for t in needs:
            if t in STACK_TOKENS:
                tok, cap = data["tokens"][t], entry["caps"][data["tokens"][t]["cap"]]
                if cap["value"] == "unsupported":
                    stack_no.append(tok["unmet"])
                elif cap["value"] == "unknown":
                    stack_unknown.append((tok, cap["note"]))
                elif cap["value"] != "supported":
                    stack_caveats.append(f"{tok['label']}: {cap.get('note', cap['value'])}")
    others, by_step = [], {}
    for step in info["steps"]:
        by_step[step[0]] = [step_status(step, entry, data)]
    for step in info.get("host_steps", []):
        by_step.setdefault(step[0], []).append(host_status(step, entry))
    for sid, found in sorted(by_step.items(), key=lambda p: info["order"].index(p[0])):
        found = [f for f in found if f[0] != "RUN"] or [("RUN", "")]
        found.sort(key=lambda f: -SEV[f[0]])
        status, text = found[0][0], "; ".join(dict.fromkeys(t for _, t in found))
        res["steps"][sid] = status
        if status == "SKIP":
            res["skips"].append((sid, text))
        elif status != "RUN":
            others.append((sid, text))
    res["caveats"] = grouped(others) + stack_caveats + [f"{tok['label']}: {note}" for tok, note in stack_unknown]
    res["details"] = grouped(res["skips"]) + res["caveats"]
    # Step texts are "; "-joined notes; split them so a note shared by several steps shows once in the Why cell.
    why = [t for _, t in res["skips"]] + [t for _, t in others] + stack_caveats + [n for _, n in stack_unknown] + stack_no
    res["why"] = list(dict.fromkeys(part for t in why for part in t.split("; ")))
    statuses = set(res["steps"].values())
    core = [s for s in info["steps"] if not s[0].startswith("SETUP") and not s[3]]
    if stack_no or (info["model_backend"] == "required" and core and all(res["steps"][s[0]] == "SKIP" for s in core)):
        res["status"], res["text"] = "no", VERDICT_TEXT["no"]
    elif "SKIP" in statuses:
        res["status"], res["text"] = "partial", f"partial: skips {fmt_steps([s for s, _ in res['skips']])}"
    elif "UNKNOWN" in statuses:
        unknown = [sid for sid, st in res["steps"].items() if st == "UNKNOWN"]
        res["status"], res["text"] = "unknown", f"not documented for {fmt_steps(unknown)}"
    elif stack_unknown:
        tok = stack_unknown[0][0]
        res["status"], res["text"] = "unknown", f"not documented: {tok['label']} not run in {entry['label']}"
    elif statuses & {"CAVEAT", "DEGRADE"} or stack_caveats:
        res["status"], res["text"] = "caveats", VERDICT_TEXT["caveats"]
    else:
        res["status"] = "runs"
        res["text"] = VERDICT_TEXT["runs"] + (" after setup" if "SETUP" in statuses else "")
    return res


def verdict_rank(v):
    return VERDICTS.index(v["status"]), v["text"].endswith("after setup")


# ---------------------------------------------------------------- README block
def newest_result(data, lab, entry_ids):
    rows = [r for r in data["results"] if r["lab"] == lab and r["entry"] in entry_ids]
    # run-results.yaml is append-only: among rows of the newest date, the last one wins
    return max(enumerate(rows), key=lambda p: (p[1]["date"], p[0]))[1] if rows else None


def reference_entries(info, data):
    """The local entries the front-matter reference run covers (tested_on may name both Ollamas)."""
    t = info["tested_on"] or ""
    out = {eid for name, eid in (("host Ollama", "local-host-ollama"), ("container Ollama", "local-container-ollama"))
           if name in t}
    return out or {next(e["id"] for e in data["entries"] if "reference" in e)}


def ran_line(row):
    skipped = row["skipped"].split()
    return f"Ran end to end on {row['date']} ({row['outcome']}" + \
        (f", skipped {fmt_steps(skipped)}" if skipped else "") + ")."


def reference_line(info):
    return f"Reference run {info['last_tested']}: {str(info['tested_on']).rstrip('.')}."


def tested_line(info, entry, data):
    row = newest_result(data, info["lab"], {entry["id"]})
    if row:
        return ran_line(row)
    if entry["id"] in reference_entries(info, data):
        return reference_line(info)
    return "Not run on this path yet."


def anchor(label):
    return f"{DOC_LINK}#{learning_path.github_anchor(label)}"


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def has_model(info):
    return any(t in MODEL_TOKENS for t in info["needs"] or [])


def na_text(info):
    needs = info["needs"] or []
    return NA_TEXT["white-box" if "white-box" in needs else "serving" if "serving" in needs else "none"]


def tab_body(info, tab, entries, verdicts, data):
    """Markdown lines inside one tab's <details> (the verdicts are already computed)."""
    model = has_model(info)
    if all(v["status"] == "n-a" for v in verdicts):
        return [na_text(info)]
    if tab["id"] == "local" and not model:
        row = newest_result(data, info["lab"], {e["id"] for e in entries})
        text = verdicts[0]["text"] + "".join(f"; {d}" for d in verdicts[0]["details"])
        return [f"- **{tab['label']}** (any `.env` block; Setup 1 row `none`): {text}. "
                + (ran_line(row) if row else reference_line(info))]
    notes = [f"- {n}" for n in tab["notes"]]
    if tab["id"] == "hosted-api":
        rows = ["| Provider | Tier | This lab | Why | Terms for attack prompts | Tested |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |"]
        pairs = sorted(zip(entries, verdicts), key=lambda p: p[0].get("tier") != "open-weight")
        for e, v in pairs:
            row = newest_result(data, info["lab"], {e["id"]})
            rows.append(f"| {cell(e['label'])} | {e['tier']} | {cell(v['text'])} | {cell('; '.join(v['why']) or '—')} | "
                        f"{TESTING[e['terms']['testing']]} | {'yes (%s, %s)' % (row['date'], row['outcome']) if row else 'no'} |")
        return [HOSTED_LEAD, ""] + rows + ([""] + notes if notes else [])
    lines = []
    for e, v in zip(entries, verdicts):
        how = e["how"] if model else "Setup 1 row `none`"
        brief = e["brief"] if model else e.get("brief_no_model", e["brief"])
        text = v["text"] + "".join(f"; {d}" for d in v["details"])
        lines.append(f"- **{e['label']}** ({how}): {text}. {brief} {tested_line(info, e, data)} "
                     f"[Setup]({anchor(e['label'])})")
    return lines + notes


def render_tab(info, tab, data):
    entries = [e for e in data["entries"] if e["tab"] == tab["id"]]
    verdicts = [compat(info, e["id"], data) for e in entries]
    best = min(verdicts, key=verdict_rank)
    summary = best["text"]
    if len({(v["status"], v["text"]) for v in verdicts}) > 1:
        tops = [e["label"] for e, v in zip(entries, verdicts) if (v["status"], v["text"]) == (best["status"], best["text"])]
        summary += f" ({', '.join(tops)})"
    if best["status"] == "n-a":
        backends = ""
    elif not has_model(info):
        backends = "none"
    else:
        used = [e["lab_backend"] for e, v in zip(entries, verdicts) if v["status"] not in ("no", "n-a")]
        backends = ",".join(dict.fromkeys(used))
    return [f"<!-- run-tab id={tab['id']} status={best['status']} backends={backends} -->",
            "<details open>" if tab["id"] == "local" else "<details>",
            f"<summary><b>{tab['label']}</b> · {summary}</summary>", ""] + \
        tab_body(info, tab, entries, verdicts, data) + ["", "</details>"]


def render_block(lab, data=None):
    """The README region from BEGIN to END (both markers included). `lab` is a name or a lab_info dict."""
    data = data or _data()
    info = lab if isinstance(lab, dict) else lab_info(lab)
    needs = info["needs"] or []
    lines = [BEGIN]
    if has_model(info):
        labels = [data["tokens"][t]["label"] for t in needs]
        lines += [LEAD_MODEL, f"Model steps: {fmt_steps([s[0] for s in info['steps']], word=True)}. "
                              f"Needs: {', '.join(labels)}.", LEAD_PICK, ""] + WARNING
    else:
        lines += [LEAD_SERVING if "serving" in needs else LEAD_NONE, LEAD_PICK]
    for tab in data["tabs"]:
        lines += [""] + render_tab(info, tab, data)
    return "\n".join(lines + [END])


def section_bounds(lines, titles):
    """(start, end) line indexes of the first '## <title>' section, or None."""
    start = next((i for i, l in enumerate(lines) if l.rstrip() in [f"## {t}" for t in titles]), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return start, end


def apply_block(text, block):
    """-> (new text, problem). Replaces the marker region; without markers, replaces the whole
    '## Backend Support' / '## Run Options' section and keeps a '**Lab notes**' block found there."""
    b, e = text.find(BEGIN), text.find(END)
    if b >= 0 and e > b:
        return text[:b] + block + text[e + len(END):], None
    lines = text.split("\n")
    bounds = section_bounds(lines, ("Backend Support", "Run Options"))
    if bounds is None:
        return None, "no '## Run Options' (or '## Backend Support') heading to put the generated block under"
    start, end = bounds
    section = lines[start + 1:end]
    notes = section[section.index(LAB_NOTES):] if LAB_NOTES in section else []
    while notes and not notes[-1].strip():
        notes.pop()
    lines[start:end] = ["## Run Options", "", block] + (["", *notes] if notes else []) + [""]
    return "\n".join(lines), None


def notes_problems(info, data):
    """The Run Options section holds only the generated region and an optional Lab notes list."""
    lines = info["text"].split("\n")
    bounds = section_bounds(lines, ("Run Options",))
    if bounds is None:
        return ["no '## Run Options' section"]
    body = "\n".join(lines[bounds[0] + 1:bounds[1]])
    b, e = body.find(BEGIN), body.find(END)
    if b < 0 or e < b:
        return ["'## Run Options' has no run-options begin/end markers"]
    out = ["'## Run Options' has text before the generated block"] if body[:b].strip() else []
    rest = body[e + len(END):].strip("\n").split("\n")
    if rest == [""]:
        return out
    keys = {x["label"] for x in data["entries"]} | {t["label"] for t in data["tabs"]} | {"All paths"}
    if rest[0] != LAB_NOTES or len(rest) < 3 or rest[1] != "":
        return out + [f"after the generated block only a '{LAB_NOTES}' line, a blank line and bullets may follow"]
    for line in rest[2:]:
        if line.startswith("  ") or not line.strip():
            continue
        m = re.match(r"^- \*\*(.+?):\*\* \S", line)
        if not m:
            out.append(f"Lab notes: {line[:50]!r} must look like '- **<key>:** text'")
        elif m.group(1) not in keys:
            out.append(f"Lab notes: key {m.group(1)!r} must be an entry label, a tab label or 'All paths'")
    return out


def check_lab(lab, data=None, info=None):
    """Problems ('labs/<lab>/README.md: message') of one README against backends.yaml."""
    data = data or _data()
    info = info or lab_info(lab)
    where = f"labs/{lab}/README.md"
    if info["problems"]:
        return [f"{where}: {p}" for p in info["problems"]]
    out = rule_problems(info)
    text = info["text"]
    if "{{<" in text or "{{%" in text:
        out.append("no Hugo shortcodes ({{< or {{%) in a lab README")
    want, problem = apply_block(text, render_block(info, data))
    if problem:
        out.append(problem)
    elif want != text:
        out.append(f"the Run Options block differs from backends.yaml (run python3 labs/_tools/run_options.py --write {lab})")
    else:
        out += notes_problems(info, data)
    rows = info["setup1_rows"]
    for e in data["entries"]:
        if e["kind"] == "managed-notebook" or compat(info, e["id"], data)["status"] in ("no", "n-a"):
            continue
        if not has_model(info):
            if not any("none" in r for r in rows):
                out.append("Setup 1 needs a `none` row (this lab calls no model)")
                break
        elif e["lab_backend"] not in rows:
            out.append(f"Setup 1 has no `{e['lab_backend']}` row, but {e['label']} can run this lab")
    return [f"{where}: {p}" for p in dict.fromkeys(out)]


# ---------------------------------------------------------------- RUNNING-IN-THE-CLOUD.md regions
def doc_markers(name):
    return (f"<!-- run-options:{name}:begin (generated from backends.yaml by _tools/run_options.py; "
            f"do not edit by hand) -->", f"<!-- run-options:{name}:end -->")


def source_md(src):
    if src.startswith("https://"):
        return f"<{src}>"
    if src.startswith("repo:labs/"):
        path = src[len("repo:labs/"):]
        return f"[{path}]({path.split(':')[0]})"
    return "by definition" if src == "definition" else f"recorded run {src[4:]}"


def env_block(e):
    lines = [f"# labs/.env, block ({e['env_block']})"]
    for k, v in e["env"].items():
        lines.append(f'{k}="{v}"' if " " in v else f"{k}={v}")
    return ["```bash", *lines, "```"]


def render_paths(tab_id, data):
    out = []
    for e in (x for x in data["entries"] if x["tab"] == tab_id):
        m = e["models"]
        models = ", ".join(f"{k} `{m[k]}`" for k in ("chat", "judge", "vision") if m[k]) or "none"
        out += [f"### {e['label']}", "", f"{e['how']}. {e['brief']}", ""]
        out += [f"{i}. {s}" for i, s in enumerate(e["setup"], 1)] + [""] + env_block(e) + [""]
        out += [f"Models: {models} ({source_md(m['source'])}).", ""]
        out += [f"- **Warning:** {w}" for w in e["warnings"]]
        out += [f"- **Cost:** {e['cost']}", f"- **Data:** {e['data']}"]
        out += [f"- **Provider filter:** {e['filter']}"] if e.get("filter") else []
        t = e["terms"]
        out += [f"- **Terms for attack prompts:** {TESTING[t['testing']]}. {terms_text(t)} ([terms]({t['url']}))", ""]
        out += ["Sources: " + ", ".join(f"<{s}>" for s in e["sources"]), ""]
    return "\n".join(out).rstrip("\n")


def render_caps(data):
    caps = MODEL_CAPS + STACK_CAPS
    rows = ["| Path | " + " | ".join(CAP_LABEL[c] for c in caps) + " |", "| :--- |" + " :--- |" * len(caps)]
    notes = {}
    for e in data["entries"]:
        if "caps" not in e:
            continue
        cells = []
        for c in caps:
            v = e["caps"].get(c)
            if v is None:
                cells.append("—")
                continue
            ref = (source_md(v["source"]) if "source" in v else "no source") + (f" — {v['note']}" if v.get("note") else "")
            n = notes.setdefault(ref, len(notes) + 1)
            k = f" ({v['kind']}, k ≤ {v['max_k']})" if "max_k" in v else ""
            cells.append(f"{v['value']}{k} [{n}]")
        rows.append(f"| {cell(e['label'])} | " + " | ".join(cells) + " |")
    return "\n".join(rows + [""] + [f"{n}. {cell(ref)}" for ref, n in notes.items()])


def short_verdict(v):
    s = v["status"]
    if s == "partial":
        return f"partial (skips {fmt_steps([x for x, _ in v['skips']], word=False)})"
    if s == "unknown":
        return "unknown (" + v["text"].replace("not documented for ", "").replace("not documented: ", "") + ")"
    if s == "runs" and v["text"].endswith("after setup"):
        return "runs after setup"
    return {"n-a": "n/a", "caveats": "caveats"}.get(s, s)


def render_labs(data, names=None, infos=None):
    """The labs x run paths grid; labs whose README cannot be rendered show the reason."""
    cols = [e for e in data["entries"] if e["kind"] in ("local", "cloud-gpu", "cloud-stack")]
    hosted = [e for e in data["entries"] if e["kind"] == "hosted-api"]
    rows = ["| Lab | " + " | ".join(cell(e["label"]) for e in cols) + " | Best hosted API |",
            "| :--- |" + " :--- |" * (len(cols) + 1)]
    for lab in names or lab_order():
        info = (infos or {}).get(lab) or lab_info(lab)
        link = f"[{info['lab_id']} · {cell(info['title'])}]({lab}/README.md)"
        if info["problems"]:
            rows.append(f"| {link} | not migrated: {cell(info['problems'][0])} |" + " — |" * len(cols))
            continue
        cells = [short_verdict(compat(info, e["id"], data)) for e in cols]
        hv = [(e, compat(info, e["id"], data)) for e in hosted]
        best = min((v for _, v in hv), key=verdict_rank)
        tops = [e["label"] for e, v in hv if (v["status"], v["text"]) == (best["status"], best["text"])]
        best_cell = short_verdict(best) + ("" if best["status"] == "n-a" or len(tops) == len(hv) else f": {', '.join(tops)}")
        rows.append(f"| {link} | " + " | ".join(cell(c) for c in cells + [best_cell]) + " |")
    return "\n".join(rows)


def terms_text(t):
    """The provider's own words in quotes; a definition (our statement) and the note stay outside quotes."""
    text = t["quote"] if t["source"] == "definition" else f"\"{t['quote']}\""
    return text + (f" ({t['note']})" if t.get("note") else "")


def render_terms(data):
    rows = ["| Path | Attack prompts | What the terms say | Data | Provider filter | Terms |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |"]
    for e in data["entries"]:
        t = e["terms"]
        link = f"[vendor table]({t['url']})" if t["url"].startswith("#") else f"<{t['url']}>"
        rows.append(f"| {cell(e['label'])} | {TESTING[t['testing']]} | {cell(terms_text(t))} | {cell(e['data'])} | "
                    f"{cell(e.get('filter', '—'))} | {link} |")
    return "\n".join(rows)


def render_runs(data):
    rows = [r for _, r in sorted(enumerate(data["results"]), key=lambda p: (p[1]["date"], p[0]), reverse=True)]
    if not rows:
        return "No end-to-end runs recorded yet."
    out = ["| Date | Lab | Path | Outcome | Ran | Skipped | Failed | Server | Models | Stack | Reference checks | By | Commit |",
           "| :--- |" + " :--- |" * 12]
    for r in rows:
        label = data["entry"][r["entry"]]["label"]
        out.append("| " + " | ".join(cell(x or "-") for x in (
            r["date"], r["lab"], label, r["outcome"], r["ran"], r["skipped"], r["failed"], r["server"], r["models"],
            r["stack"], r["reference_checks"], r["by"], r["commit"])) + " |")
    return "\n".join(out)


def render_doc_regions(data=None, infos=None):
    """{region name: Markdown between its markers} for RUNNING-IN-THE-CLOUD.md."""
    data = data or _data()
    out = {name: render_paths(tab, data) for name, tab in PATH_REGION_TAB.items()}
    out.update(caps=render_caps(data), labs=render_labs(data, infos=infos), terms=render_terms(data),
               runs=render_runs(data))
    return {name: out[name] for name in DOC_REGIONS}


def apply_doc(text, regions):
    """-> (new text, problems). Regions whose markers are missing are reported; a file with no
    run-options markers at all is returned unchanged (the doc has not adopted them yet)."""
    problems, found = [], False
    for name, body in regions.items():
        b_mark, e_mark = doc_markers(name)
        b, e = text.find(b_mark), text.find(e_mark)
        if b < 0 or e < b:
            problems.append(f"labs/{DOC.name}: no {name} begin/end markers")
            continue
        found = True
        text = text[:b + len(b_mark)] + "\n" + body + "\n" + text[e:]
    return text, (problems if found else [])


# ---------------------------------------------------------------- check / write
def check(names=None):
    """Problems as 'file: message' strings; used by lint_readme.py. Without names: every lab in the
    learning path plus the RUNNING-IN-THE-CLOUD.md regions."""
    data, problems = load()
    if data is None or problems:
        return problems + ["labs/backends.yaml: fix the problems above before the READMEs can be checked"]
    infos = {}
    for lab in names or lab_order():
        if not (LABS / lab / "README.md").exists():
            problems.append(f"labs/{lab}: no such lab (labs/<node-id>/README.md)")
            continue
        infos[lab] = lab_info(lab)
        problems += check_lab(lab, data, infos[lab])
    if names is None and DOC.exists():
        cur = DOC.read_text(encoding="utf-8")
        want, doc_problems = apply_doc(cur, render_doc_regions(data, infos))
        problems += doc_problems
        if want != cur:
            problems.append(f"labs/{DOC.name}: generated regions differ from backends.yaml "
                            "(run python3 labs/_tools/run_options.py --write)")
    return problems


def write(names):
    data, problems = load()
    if data is None or problems:
        for p in problems:
            print(f"[!!] {p}")
        print("FAIL: fix backends.yaml / run-results.yaml first; nothing written")
        return 1
    changed, left, infos = 0, [], {}
    for lab in names or lab_order():
        p = LABS / lab / "README.md"
        if not p.exists():
            print(f"[!!] labs/{lab}: no such lab (labs/<node-id>/README.md)")
            left.append(lab)
            continue
        info = infos[lab] = lab_info(lab)
        new, problem = (None, None) if info["problems"] else apply_block(info["text"], render_block(info, data))
        for msg in info["problems"] + ([problem] if problem else []):
            print(f"[!!] labs/{lab}/README.md: {msg}")
        if new is None:
            print(f"[skip] labs/{lab}/README.md: left unchanged")
            left.append(lab)
        elif new != info["text"]:
            p.write_text(new, encoding="utf-8")
            changed += 1
            print(f"[wrote] labs/{lab}/README.md")
    if not names and DOC.exists():
        cur = DOC.read_text(encoding="utf-8")
        want, doc_problems = apply_doc(cur, render_doc_regions(data, infos))
        for msg in doc_problems:
            print(f"[!!] {msg}")
        if want != cur:
            DOC.write_text(want, encoding="utf-8")
            changed += 1
            print(f"[wrote] labs/{DOC.name}")
    print(f"[ok] {changed} file(s) updated" + (f"; {len(left)} README(s) left unchanged" if left else ""))
    return 1 if left else 0


def main(argv):
    flags = [a for a in argv if a.startswith("-")]
    names = [a.strip("/") for a in argv if not a.startswith("-")]
    if len(flags) > 1 or any(f not in ("--check", "--write", "--matrix") for f in flags):
        print(__doc__)
        return 2
    mode = flags[0] if flags else "--check"
    if mode == "--write":
        return write(names)
    if mode == "--matrix":
        data, problems = load()
        if data is None or problems:
            print("\n".join(f"[!!] {p}" for p in problems), file=sys.stderr)
            return 1
        labs = names or lab_order()
        infos = {lab: lab_info(lab) for lab in labs}
        print(render_labs(data, labs, infos))
        lab_problems = [f"labs/{lab}/README.md: {p}" for lab in labs for p in infos[lab]["problems"]]
        for p in lab_problems:
            print(f"[!!] {p}", file=sys.stderr)
        return 1 if lab_problems else 0
    problems = check(names or None)
    for p in problems:
        print(f"[!!] {p}")
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        return 1
    print(f"[ok] run options: {len(names or lab_order())} lab README(s) in step with backends.yaml")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
