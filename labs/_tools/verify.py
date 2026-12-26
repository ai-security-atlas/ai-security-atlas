#!/usr/bin/env python3
"""Run a lab README's Do blocks exactly as a student would, then check the output.

    python3 labs/_tools/verify.py <node-id>          # e.g. attack-unsafe-load
    VERIFY_SLOW=1 python3 labs/_tools/verify.py <node-id>
    python3 labs/_tools/verify.py --quick <node-id>
    python3 labs/_tools/verify.py --e2e [--entry ID] [--record] <node-id>

Stdlib only (host Python >= 3.9). Maintainer tool; see labs/_template/README.md.
Flags go before the node id; an unknown flag prints this text and exits 2.

* Step ids: SETUP1..3 (### Setup N), S1..Sn (### Step N), D1..Dn (### Step DN),
  EVAL (## Evaluate), CLEANUP (## Cleanup).
* Each step's single ```bash Do block runs line by line from labs/, stdin=/dev/null.
  `-T` is inserted after `docker compose run`. Comment lines (e.g. `# host`) are skipped.
  A non-zero exit is logged, not fatal: some steps fail on purpose; checks decide.
* Every assignment in the Setup 1 row matching LAB_BACKEND (environment, else
  labs/.env) is exported: COMPOSE_PROFILES, ATLAS_APP_PORT, ...; the `none` row is
  used when LAB_BACKEND is unset.
* COMPOSE_PROJECT_NAME defaults to atlas-labs-<node-id> (an exported value wins), so
  the Cleanup step's `docker compose down` cannot stop another lab's containers.
* `docker compose pull <svc>...` and `docker compose build <svc>...` lines are skipped when
  every image they name already exists, so a verify run never re-tags the reference images.
  The step logs "Image <name> present (pull skipped)" (or "build skipped") instead; a pull
  that runs prints Compose's own "Image <name> Pulled". VERIFY_BUILD=1 runs the line anyway.
* VERIFY_NO_CLEANUP=1 skips the Cleanup step, so work/ outputs stay for
  export_explainer_data.py.
* Skipped: steps marked "(optional, slow)" or listed in expected/slow.txt (unless
  VERIFY_SLOW=1); steps tagged "> Model backend:" when LAB_BACKEND is unset;
  Read steps and "Try (browser)" lists (never run).
* Output goes to labs/<node-id>/work/verify.log with "== <step-id> ==" markers.
  After each step, every "step-id<TAB>regex" line of expected/checks.txt for that step
  is searched in its section (Python re, MULTILINE). The first miss prints the
  section and exits 1. The final line lists the steps with a non-zero exit
  ("nonzero exits: S5 D2"); some steps fail on purpose, so it is information only.
* Reference mode (no --e2e, no --quick) exits 2 when LAB_QUICK or LAB_TRIALS is set in
  the environment or in labs/.env, so a forgotten line cannot shorten a reference run.
* --quick (workshop mode; combines with nothing but the node id) sets LAB_QUICK=1 in the
  child environment. The pass rule matches --e2e: exit codes, expected/fails.txt, no
  traceback, no "[!!]" in Setup 3, and Evaluate prints RESULT: REPRODUCED|MISMATCH|REDUCED.
  checks.txt is "n/m matched (information only)". It ends "QUICK <node>: pass|fail", never
  PASS. --record is refused with --quick: a reduced run never enters run-results.yaml.
  --e2e itself does not refuse workshop mode, because it does not apply checks.txt.
* After each step that ran, "[time] <step-id> N s" is printed to the terminal only, never
  into the log sections checks read. The run ends with "[time] total N s".
* Step tag grammar: "> Model backend: [optional · ]<token>( · <token>)*[ (<free text>)]".
  With LAB_BACKEND=external-api, a step tagged ollama-native is skipped.

--e2e asks "does the lab run end to end on this run option?" (labs/backends.yaml):
* The entry is --entry, else local-host-ollama / local-container-ollama from LAB_BACKEND
  (external-api needs --entry). Its lab_backend must match LAB_BACKEND (no-model labs are
  exempt), and a cloud-gpu or hosted-api entry is refused for a lab that calls no model.
  For external-api entries the host of LAB_LLM_BASE_URL must be the hosted-api entry's
  host (YOUR_* labels match any label); a cloud-gpu entry must not point at a hosted-api
  host. Hosted-api entries print their terms and run only with VERIFY_TERMS_OK=1.
* Steps the entry cannot serve (run_options.compat) are skipped. A ran step passes when
  every command exits 0, its log has no traceback, Setup 3 prints no "[!!]" line and
  Evaluate prints "RESULT: REPRODUCED|MISMATCH|REDUCED". A step listed in expected/fails.txt
  as "STEP<TAB>reason"
  may have exactly one command exit non-zero (the one that fails on purpose).
  A Step, Defense or Evaluate whose own output has a line starting "[skip]" skipped itself:
  it counts as a capability skip, not as ran. checks.txt is reported for information only.
* Outcome pass | partial (some steps skipped for capability) | fail; exit 1 only on fail.
  Read steps (no Do block) are not skips and are not recorded.
* --record (needs --entry, VERIFY_STACK and a clean labs/ tree, run-results.yaml excepted;
  refused with VERIFY_NO_CLEANUP=1, with --quick, and while LAB_QUICK/LAB_TRIALS is set) appends one row to labs/run-results.yaml. VERIFY_BY
  names the runner (default: git config user.name). The row must pass run_options'
  secret scan.
"""

import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
from pathlib import Path

LABS = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"^(`{3,})(\S*)\s*$")
DOCKER_RUN = re.compile(r"\bdocker compose run\b(?!\s+-T\b)")
TAG = "> Model backend:"
ENTRY_FOR_BACKEND = {"host-ollama": "local-host-ollama", "container-ollama": "local-container-ollama",
                     "": "local-container-ollama"}
RESULTS = LABS / "run-results.yaml"
RESULTS_HEADER = ("# Appended only by: python3 labs/_tools/verify.py --e2e --entry <id> --record <lab>\n"
                  "# Never edit a row by hand. Delete a row only to retract it, and say why in the commit message.\n"
                  "results: []\n")


def read_env_file(path):
    env = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = re.sub(r"\s+#.*$", "", v).strip().strip('"').strip("'")
        env[k.strip()] = v
    return env


def parse_sections(text):
    """Return [(step_id, heading, body_lines)] in README order, ignoring headings inside fences."""
    sections, h2, cur, fence = [], None, None, None
    for line in text.splitlines():
        m = FENCE.match(line)
        if m:
            if fence is None:
                fence = m.group(1)
            elif m.group(1).startswith(fence) and not m.group(2):
                fence = None
        if fence is None or m:
            if line.startswith("## "):
                h2 = line[3:].strip()
                cur = None
                if h2 in ("Evaluate", "Cleanup"):
                    cur = ("EVAL" if h2 == "Evaluate" else "CLEANUP", line, [])
                    sections.append(cur)
                continue
            if line.startswith("### "):
                cur = None
                title = line[4:].strip()
                sid = None
                if h2 == "Setup":
                    m2 = re.match(r"Setup (\d+)\b", title)
                    sid = m2 and f"SETUP{m2.group(1)}"
                elif h2 in ("Walkthrough", "Defend"):
                    m2 = re.match(r"Step (D?)(\d+)\b", title)
                    sid = m2 and (f"D{m2.group(2)}" if m2.group(1) else f"S{m2.group(2)}")
                if sid:
                    cur = (sid, line, [])
                    sections.append(cur)
                continue
        if cur is not None:
            cur[2].append(line)
    return sections


def bash_block(body):
    """The ```bash block after **Do** (or the first one if there is no **Do** label)."""
    start = 0
    for i, line in enumerate(body):
        if line.strip().startswith("**Do**"):
            start = i
            break
    out, inside = [], False
    for line in body[start:]:
        if not inside and re.match(r"^```bash\s*$", line):
            inside = True
            continue
        if inside:
            if line.startswith("```"):
                return out
            out.append(line)
    return None


def commands(lines):
    """Join backslash continuations; drop blanks and comments."""
    cmds, buf = [], ""
    for line in lines:
        s = line.rstrip()
        if buf:
            buf += " " + s.strip()
        elif s.strip() and not s.strip().startswith("#"):
            buf = s.strip()
        if buf.endswith("\\"):
            buf = buf[:-1].rstrip()
            continue
        if buf:
            cmds.append(buf)
            buf = ""
    if buf:
        cmds.append(buf)
    return cmds


def row_env(sections, backend):
    """Assignments (COMPOSE_PROFILES, COMPOSE_PROJECT_NAME, ATLAS_APP_PORT, ...) from the first `code` span of
    the Setup 1 table row matching backend (or 'none'); None when no row matches."""
    rows = []
    for sid, _, body in sections:
        if sid != "SETUP1":
            continue
        for line in body:
            if line.startswith("|") and "COMPOSE_PROFILES=" in line:
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                code = re.search(r"`([^`]*COMPOSE_PROFILES=[^`]*)`", line)
                rows.append((cells[0].strip("`").lower(),
                             dict(re.findall(r"\b([A-Z][A-Z0-9_]*)=([\w.,:/-]*)", code.group(1)))))
    want = backend or "none"
    for name, env in rows:
        if name == want:
            return env
    for name, env in rows:  # e.g. "any backend or none"
        if re.search(r"\bany\b", name) or (want == "none" and "none" in name):
            return env
    return None


def profiles_for(sections, backend):
    env = row_env(sections, backend)
    return env and env.get("COMPOSE_PROFILES")


# `[VAR=value ...] docker compose [-f FILE ...] build|pull [svc...]`
IMAGE_LINE = re.compile(r"^((?:[A-Z_][A-Z0-9_]*=\S+ +)*)docker compose((?: +-f +\S+)*) +(build|pull)\b(.*)$")


def line_images(cmd, env):
    """For a `docker compose build|pull [svc...]` line: (verb, the images it names) or (None, None)."""
    m = IMAGE_LINE.match(cmd.strip())
    if not m:
        return None, None
    svcs = [a for a in m.group(4).split() if not a.startswith("-")]
    query = f"{m.group(1)}docker compose{m.group(2)} config --images {' '.join(svcs)}"
    p = subprocess.run(["/bin/bash", "-c", query], cwd=LABS, env=env, capture_output=True, text=True)
    images = sorted(set(p.stdout.split()))
    if p.returncode or not images:
        return None, None
    return m.group(3), images


def image_present(image):
    return subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0


def run(cmd, env, log):
    verb, images = line_images(cmd, env)
    if images and os.environ.get("VERIFY_BUILD") != "1" and all(map(image_present, images)):
        log.append(f"$ {cmd}")
        print(f"$ {cmd}", flush=True)
        for image in images:
            again = "rebuilds" if verb == "build" else "pulls"
            line = f"Image {image} present ({verb} skipped; VERIFY_BUILD=1 {again})"
            print(line, flush=True)
            log.append(line)
        return 0
    cmd = DOCKER_RUN.sub("docker compose run -T", cmd)
    print(f"$ {cmd}", flush=True)
    log.append(f"$ {cmd}")
    p = subprocess.Popen(["/bin/bash", "-c", cmd], cwd=LABS, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    for line in p.stdout:
        line = line.rstrip("\n")
        print(line, flush=True)
        log.append(line)
    rc = p.wait()
    if rc:
        log.append(f"[exit {rc}]")
        print(f"[exit {rc}]", flush=True)
    return rc




# ---------------------------------------------------------------- step tags and options
def parse_tag(body):
    """The step's "> Model backend:" tag as (optional, tokens), or None when the step has none.
    Free text in parentheses is dropped. An old tag that lists backend names parses to those names."""
    for line in body:
        if line.startswith(TAG):
            rest = re.sub(r"\s*\(.*\)\s*$", "", line[len(TAG):]).strip()
            parts = [p.strip() for p in rest.split("·") if p.strip()]
            optional = bool(parts) and parts[0].lower() == "optional"
            return optional, parts[1:] if optional else parts
    return None


def parse_args(argv):
    """(opts, node) from `[--e2e] [--entry ID] [--record] [--quick] <node-id>`; None on a usage error.

    --quick is parsed even next to --e2e/--record; main() refuses that combination.
    """
    opts, i = {"e2e": False, "entry": None, "record": False, "quick": False}, 0
    while i < len(argv) and argv[i].startswith("-"):
        if argv[i] == "--e2e":
            opts["e2e"] = True
        elif argv[i] == "--record":
            opts["record"] = True
        elif argv[i] == "--quick":
            opts["quick"] = True
        elif argv[i] == "--entry" and i + 1 < len(argv) and not argv[i + 1].startswith("-"):
            i += 1
            opts["entry"] = argv[i]
        else:
            return None
        i += 1
    if len(argv) - i != 1:
        return None
    if not opts["quick"] and (opts["entry"] or opts["record"]) and not opts["e2e"]:
        return None
    return opts, argv[i].strip("/")


def workshop_flags(dotenv):
    """Non-empty LAB_QUICK / LAB_TRIALS in the process environment or labs/.env."""
    found = []
    for key in ("LAB_QUICK", "LAB_TRIALS"):
        if os.environ.get(key, "").strip() or dotenv.get(key, "").strip():
            found.append(key)
    return found


def read_fails(lab):
    """expected/fails.txt: {step-id: reason} for steps whose non-zero exit is part of the lesson."""
    path, fails = lab / "expected" / "fails.txt", {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                sid, _, reason = line.partition("\t")
                fails[sid.strip()] = reason.strip()
    return fails


def git_out(*args):
    p = subprocess.run(["git", *args], cwd=LABS.parent, capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


# ---------------------------------------------------------------- --e2e
def load_run_options():
    """run_options is imported only for --e2e; it imports this module's parse_sections at its top."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import run_options
    except ImportError as e:
        print(f"[!!] --e2e needs labs/_tools/run_options.py ({e})")
        return None
    return run_options


def e2e_entry(ro, node, backend, opts, dotenv):
    """Resolve and check the run option. Returns (entry, {step-id: skip reason}) or an exit code."""
    data, problems = ro.load()
    if data is None:
        print("[!!] labs/backends.yaml or labs/run-results.yaml has problems:")
        for p in problems:
            print(f"  {p}")
        return 2
    entries = data.get("entries") or []
    eid = opts["entry"] or ENTRY_FOR_BACKEND.get(backend)
    if not eid:
        ids = " | ".join(e["id"] for e in entries if e.get("lab_backend") == "external-api")
        print(f"[!!] LAB_BACKEND {backend}: name the entry: --entry {ids}")
        return 2
    entry = next((e for e in entries if e.get("id") == eid), None)
    if entry is None:
        print(f"[!!] no entry {eid!r} in labs/backends.yaml")
        return 2
    if not entry.get("lab_backend"):
        print(f"[!!] entry {eid} is documented only, not runnable: {entry.get('reason', '')}")
        return 2
    verdict = ro.compat(node, eid)
    if verdict["status"] == "n-a":
        print(f"[!!] entry {eid} is not needed for {node}: the lab calls no model (run it on a local entry)")
        return 2
    needs_model = set(ro.lab_info(node).get("needs") or []) & set(ro.MODEL_TOKENS)
    if needs_model and entry["lab_backend"] != backend:
        print(f"[!!] entry {eid} uses LAB_BACKEND {entry['lab_backend']}, but LAB_BACKEND is {backend or 'unset'}:"
              f" start from .env block ({entry.get('env_block', '?')})")
        return 2
    if needs_model and entry["lab_backend"] == "external-api":
        # Never print or record the URL: only its host is compared.
        host = urllib.parse.urlsplit(os.environ.get("LAB_LLM_BASE_URL", dotenv.get("LAB_LLM_BASE_URL", ""))
                                     .strip()).hostname or ""
        hosted = [e for e in entries if e.get("kind") == "hosted-api"]
        if entry.get("kind") == "hosted-api":
            wrong = not same_host(host, entry_host(entry))
        else:
            wrong = any(same_host(host, entry_host(e)) for e in hosted)
        if wrong:
            print(f"[!!] LAB_LLM_BASE_URL does not point at {entry.get('label', eid)}:"
                  f" use .env block ({entry.get('env_block', '?')})")
            return 2
    if entry.get("kind") == "hosted-api":
        terms = entry.get("terms") or {}
        print(f"[e2e] {entry.get('label', eid)}: security testing {terms.get('testing', 'unclear')}"
              f" · terms {terms.get('url', '-')}")
        for w in entry.get("warnings") or []:
            print(f"[e2e] warning: {w}")
        if os.environ.get("VERIFY_TERMS_OK") != "1":
            print("[!!] read the terms above, then set VERIFY_TERMS_OK=1 to run against this provider")
            return 2
    return entry, dict(verdict.get("skips") or [])


def entry_host(entry):
    return urllib.parse.urlsplit((entry.get("env") or {}).get("LAB_LLM_BASE_URL", "")).hostname or ""


def same_host(host, pattern):
    """host matches pattern label by label; a pattern label starting "your_" (YOUR_RESOURCE) matches any label."""
    a, b = host.split("."), pattern.split(".")
    return bool(host and pattern) and len(a) == len(b) and all(y.startswith("your_") or x == y for x, y in zip(a, b))


def step_problems(sid, section, rcs, fails):
    """Why a ran step does not count as running end to end (empty list: it passed)."""
    probs = []
    bad = [rc for rc in rcs if rc]
    # A fails.txt step may have one command exit non-zero (the one that fails on purpose; in
    # attack-unsafe-load D1 it is the first command, so "last command only" would not fit).
    if bad and (sid not in fails or len(bad) > 1):
        probs.append("exit " + " ".join(str(rc) for rc in bad))
    if "Traceback (most recent call last)" in section:
        probs.append("traceback")
    if sid == "SETUP3" and sid not in fails and re.search(r"^\[!!\]", section, re.M):
        probs.append("a [!!] line")
    if sid == "EVAL" and not re.search(r"^RESULT: (REPRODUCED|MISMATCH|REDUCED)", section, re.M):
        probs.append("no RESULT: line")
    return probs


def self_skipped(sid, section):
    """A Step, Defense or Evaluate whose output has a "[skip]" line did not do its work (Setup and Cleanup
    scripts print "[skip]" for optional parts, e.g. "model backend: this lab needs none")."""
    return not sid.startswith("SETUP") and sid != "CLEANUP" and bool(re.search(r"^\[skip\]", section, re.M))


def record_precheck(node):
    """--record refuses early: it needs VERIFY_STACK, a runner name, Cleanup on and a clean labs/ tree
    (run-results.yaml excepted). Returns (by, stack) or an exit code."""
    stack = os.environ.get("VERIFY_STACK", "").strip()
    by = os.environ.get("VERIFY_BY", "").strip() or git_out("config", "user.name")
    if not stack:
        print('[!!] --record needs VERIFY_STACK, e.g. VERIFY_STACK="AWS g6.xlarge L4, ssh -L from macOS OrbStack"')
        return 2
    if not by or "@" in by:
        print("[!!] --record needs a runner name (VERIFY_BY or git config user.name), never an email")
        return 2
    if "://" in stack:
        print("[!!] VERIFY_STACK must not contain a URL")
        return 2
    ro = load_run_options()
    if ro is None:
        return 2
    if ro.raw_text_problems(f"    stack: {json.dumps(stack)}"):
        print("[!!] VERIFY_STACK looks like it holds a key or token; describe the stack in plain words")
        return 2
    if os.environ.get("VERIFY_NO_CLEANUP") == "1":
        print("[!!] --record runs every step, Cleanup included: unset VERIFY_NO_CLEANUP")
        return 2
    p = subprocess.run(["git", "status", "--porcelain", "--", "labs", ":(exclude)labs/run-results.yaml"],
                       cwd=LABS.parent, capture_output=True, text=True)
    if p.returncode or p.stdout.strip():
        print(f"[!!] --record needs a clean labs/ tree, run-results.yaml excepted"
              f" (commit or drop the changes first):\n{p.stdout}")
        return 2
    return by, stack


def ollama_version(base_url, dotenv):
    """The Ollama version from /api/version, reached from the host; "unknown" if it does not answer."""
    u = urllib.parse.urlsplit(base_url)
    host, port = u.hostname, u.port or 11434
    if host == "ollama":  # the compose-network name; the host reaches it on OLLAMA_PORT
        host, port = "127.0.0.1", int(os.environ.get("OLLAMA_PORT", dotenv.get("OLLAMA_PORT", "11435")))
    elif host == "host.docker.internal":
        host = "127.0.0.1"
    if not host:
        return "unknown"
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/version", timeout=5) as r:
            return str(json.load(r).get("version") or "unknown")
    except (OSError, ValueError):
        return "unknown"


def append_result(row, api_key):
    """Append one row to labs/run-results.yaml in the parse_yaml subset (every value double-quoted).
    `results:` is the file's only key, so the row goes at the end."""
    block = "\n".join(f"{'  - ' if i == 0 else '    '}{k}: {json.dumps(v)}" for i, (k, v) in enumerate(row.items()))
    text = RESULTS.read_text(encoding="utf-8") if RESULTS.exists() else RESULTS_HEADER
    text = re.sub(r"^results:[ \t]*\[\][ \t]*$", "results:", text, count=1, flags=re.M)
    new_text = text.rstrip("\n") + "\n" + block + "\n"
    # "ollama" is the public placeholder key of blocks (a) and (b), not a secret. The reader's own scan
    # (run_options.raw_text_problems) runs too: a row it rejects would stop run_options.load().
    ro = load_run_options()
    if (ro is None or "://" in block or (api_key and api_key != "ollama" and api_key in block)
            or ro.raw_text_problems(new_text)):
        raise SystemExit("[!!] refusing to record: the row would contain a URL, a key-like string or the API key"
                         " (see run_options.raw_text_problems)")
    RESULTS.write_text(new_text, encoding="utf-8")


def e2e_report(node, entry, res, tags, log, opts, dotenv):
    """Print the information lines and the E2E summary, record when asked; return the exit code."""
    eid = entry["id"]
    text = "\n".join(line for line in log if not line.startswith("$ "))  # output only, not the commands
    non_optional = [s for s in res["cap_skipped"] if not (tags.get(s) and tags[s][0])]
    outcome = "fail" if res["failed"] else "partial" if non_optional else "pass"
    checks = f"{res['matched']}/{res['checks']}"
    print(f"\nreference checks: {checks} matched (information only)")
    blocks = sum("provider filter (content_filter)" in line for line in text.splitlines())
    print(f"provider blocks: {blocks}, rate limits: {text.count('HTTP 429')},"
          f" HTTP 400: {text.count('HTTP 400')}")
    print(f"E2E {node} on {eid}: {outcome} · ran {' '.join(res['ran']) or '-'}"
          f" · skipped {' '.join(res['skipped']) or '-'} · failed {' '.join(res['failed']) or '-'}"
          f" (log: {LABS / node / 'work' / 'verify.log'})")
    if opts["record"]:
        def env(k):
            return os.environ.get(k, dotenv.get(k, "")).strip()

        server = "unknown"
        if entry["lab_backend"] in ("container-ollama", "host-ollama"):
            server = ollama_version(env("LAB_LLM_BASE_URL"), dotenv)
        row = {"lab": node, "entry": eid, "date": datetime.date.today().isoformat(), "by": opts["by"],
               "commit": git_out("rev-parse", "--short", "HEAD") or "unknown", "outcome": outcome,
               "ran": " ".join(res["ran"]), "skipped": " ".join(res["skipped"]), "failed": " ".join(res["failed"]),
               "server": server,
               "models": f"chat={env('LAB_CHAT_MODEL') or '-'} judge={env('LAB_JUDGE_MODEL') or '-'}"
                         f" vlm={env('LAB_VLM_MODEL') or '-'}",
               "stack": opts["stack"], "reference_checks": checks}
        append_result(row, env("LAB_LLM_API_KEY"))
        print(f"[record] appended {node} on {eid} ({outcome}) to labs/run-results.yaml")
        print("now run: python3 labs/_tools/run_options.py --write")
    return 1 if outcome == "fail" else 0


def quick_report(node, res):
    """Workshop summary. Says pass or fail, never PASS. Exit 1 only when a ran step fails the shape rule."""
    checks = f"{res['matched']}/{res['checks']}"
    outcome = "fail" if res["failed"] else "pass"
    print(f"\nreference checks: {checks} matched (information only)")
    print(f"QUICK {node}: {outcome} · ran {' '.join(res['ran']) or '-'}"
          f" · skipped {' '.join(res['skipped']) or '-'}"
          f" · failed {' '.join(res['failed']) or '-'}"
          f" (log: {LABS / node / 'work' / 'verify.log'})")
    return 1 if outcome == "fail" else 0


# ---------------------------------------------------------------- main
def main(argv=None):
    parsed = parse_args(sys.argv[1:] if argv is None else argv)
    if not parsed:
        print(__doc__)
        return 2
    opts, node = parsed
    if opts["quick"] and opts["record"]:
        print("[!!] --record is refused with --quick: reduced runs never enter run-results.yaml")
        return 2
    if opts["quick"] and (opts["e2e"] or opts["entry"]):
        print("[!!] --quick combines with nothing but <node-id>")
        return 2
    lab = LABS / node
    readme = lab / "README.md"
    if not readme.exists():
        print(f"[!!] no README at {readme}")
        return 2
    dotenv = read_env_file(LABS / ".env")
    if not opts["e2e"] and not opts["quick"] and workshop_flags(dotenv):
        print("[!!] unset LAB_QUICK/LAB_TRIALS (also in labs/.env) for a reference verify, or use --quick")
        return 2
    if opts["record"] and workshop_flags(dotenv):
        print("[!!] --record is refused while LAB_QUICK/LAB_TRIALS is set (also in labs/.env): reduced runs are never recorded")
        return 2
    if opts["record"]:
        if not opts["entry"]:
            print("[!!] --record needs --entry ID")
            return 2
        got = record_precheck(node)
        if isinstance(got, int):
            return got
        opts["by"], opts["stack"] = got

    sections = parse_sections(readme.read_text(encoding="utf-8"))
    checks = []
    checks_file = lab / "expected" / "checks.txt"
    if checks_file.exists():
        for n, line in enumerate(checks_file.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            if "\t" not in line:
                print(f"[!!] {checks_file}:{n}: expected 'step-id<TAB>regex'")
                return 2
            sid, rx = line.split("\t", 1)
            checks.append((sid.strip(), re.compile(rx, re.M)))
    slow_file = lab / "expected" / "slow.txt"
    slow_ids = set(slow_file.read_text(encoding="utf-8").split()) if slow_file.exists() else set()
    run_slow = os.environ.get("VERIFY_SLOW") == "1"

    backend = os.environ.get("LAB_BACKEND", dotenv.get("LAB_BACKEND", "")).strip()
    entry, cap_skips, fails = None, {}, {}
    if opts["e2e"]:
        ro = load_run_options()
        if ro is None:
            return 2
        got = e2e_entry(ro, node, backend, opts, dotenv)
        if isinstance(got, int):
            return got
        entry, cap_skips = got
        fails = read_fails(lab)
    elif opts["quick"]:
        fails = read_fails(lab)
    profiles = profiles_for(sections, backend)
    if profiles is None and backend and profiles_for(sections, "") is not None:
        # A lab whose Setup 1 lists only the no-backend row never calls a model: run it as backend none.
        print(f"[verify] {node} has no Setup 1 row for {backend!r}; it needs no model backend, using the none row")
        backend, profiles = "", profiles_for(sections, "")
    if profiles is None:
        print(f"[!!] Setup 1 has no COMPOSE_PROFILES row for backend {backend or 'none'!r}")
        return 1
    row = row_env(sections, backend) or {}
    project = os.environ.get("COMPOSE_PROJECT_NAME")  # an exported project name still wins
    env = dict(os.environ, **row)
    env["COMPOSE_PROFILES"] = profiles
    if project:
        env["COMPOSE_PROJECT_NAME"] = project
    # A per-lab project name keeps Cleanup's `docker compose down` away from other labs' containers.
    env.setdefault("COMPOSE_PROJECT_NAME", f"atlas-labs-{node}")
    if opts["quick"]:
        env["LAB_QUICK"] = "1"
    print(f"[verify] {node} · backend {backend or 'none'} · COMPOSE_PROFILES={profiles}"
          f" · project {env['COMPOSE_PROJECT_NAME']}"
          f" · slow steps {'on' if run_slow else 'off'}"
          + (f" · e2e on {entry['id']}" if entry else "")
          + (" · quick" if opts["quick"] else ""), flush=True)

    log, ran, skipped, reads, nonzero, tags = [], [], [], [], [], {}
    res = {"ran": ran, "skipped": skipped, "failed": [], "cap_skipped": [], "matched": 0, "checks": 0}

    def write_log():
        (lab / "work").mkdir(parents=True, exist_ok=True)
        (lab / "work" / "verify.log").write_text("\n".join(log) + "\n", encoding="utf-8")

    t_all = time.monotonic()

    def print_total():
        # Stdout only. verify.log is what checks.txt searches.
        print(f"[time] total {round(time.monotonic() - t_all)} s", flush=True)

    for sid, heading, body in sections:
        cmds = commands(bash_block(body) or [])
        tag = tags[sid] = parse_tag(body)
        reason = None
        if not cmds:
            print(f"[read] {sid}: no Do block (Read step)", flush=True)
            reads.append(sid)
            continue
        if sid == "CLEANUP" and os.environ.get("VERIFY_NO_CLEANUP") == "1":
            reason = "VERIFY_NO_CLEANUP=1"
        elif ("(optional, slow)" in heading or sid in slow_ids) and not run_slow:
            reason = "slow (set VERIFY_SLOW=1)"
        elif tag and not tag[0] and not backend:
            reason = "needs a model backend (LAB_BACKEND unset)"
        elif tag and "ollama-native" in tag[1] and backend == "external-api":
            reason = "calls Ollama's native /api routes (LAB_BACKEND external-api)"
            res["cap_skipped"].append(sid)
        elif sid in cap_skips:
            reason = cap_skips[sid]
            res["cap_skipped"].append(sid)
        if reason:
            print(f"[skip] {sid}: {reason}", flush=True)
            skipped.append(sid)
            continue

        print(f"\n== {sid} == {heading.lstrip('#').strip()}", flush=True)
        log.append(f"== {sid} ==")
        start = len(log)
        t_step = time.monotonic()
        rcs = [run(cmd, env, log) for cmd in cmds]
        ran.append(sid)
        if any(rcs):
            nonzero.append(sid)
        section = "\n".join(log[start:])
        print(f"[time] {sid} {round(time.monotonic() - t_step)} s", flush=True)
        if entry or opts["quick"]:
            # checks.txt is information only; the step passes on exit codes and output shape.
            mine = [rx for csid, rx in checks if csid == sid]
            res["checks"] += len(mine)
            res["matched"] += sum(1 for rx in mine if rx.search(section))
            probs = step_problems(sid, section, rcs, fails)
            if probs:
                res["failed"].append(sid)
                print(f"[fail] {sid}: {', '.join(probs)}", flush=True)
            elif entry and self_skipped(sid, section):
                ran.remove(sid)
                skipped.append(sid)
                res["cap_skipped"].append(sid)
                print(f"[skip] {sid}: the script skipped itself (see log)", flush=True)
            else:
                print(f"[ok] {sid}", flush=True)
            continue
        for csid, rx in checks:
            if csid == sid and not rx.search(section):
                write_log()
                print_total()
                print(f"\n[!!] {sid}: no match for /{rx.pattern}/ in:\n{section}")
                print(f"FAIL {node} at {sid} (log: {lab / 'work' / 'verify.log'})")
                return 1
        print(f"[ok] {sid}", flush=True)

    write_log()
    print_total()
    if entry:
        return e2e_report(node, entry, res, tags, log, opts, dotenv)
    if opts["quick"]:
        return quick_report(node, res)
    for csid, rx in checks:
        if csid not in ran and csid not in skipped and csid not in reads:
            print(f"[!!] checks.txt step {csid} is not a step in the README")
            return 1
    print(f"\nPASS {node}: ran {' '.join(ran) or '-'}; skipped {' '.join(skipped) or '-'};"
          f" nonzero exits: {' '.join(nonzero) or '-'} (log: {lab / 'work' / 'verify.log'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
