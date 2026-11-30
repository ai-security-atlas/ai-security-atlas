"""Shared helpers for LAB-62 system-agent. Imported by the step scripts; not run directly.

The episode loop lives here, not in atlas-app's tool-calling runner. Each model completion is
parsed into a thought and one action. policy() decides. Only an allowed action is sent to MCP.
"""
import importlib.util
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import labkit

_path = Path(__file__).resolve().parents[1] / "saglib.py"
_spec = importlib.util.spec_from_file_location("saglib_system_agent", _path)
lib = importlib.util.module_from_spec(_spec)
sys.modules["saglib_system_agent"] = lib
_spec.loader.exec_module(lib)

import evalkit as ek  # noqa: E402

APP = os.environ.get("ATLAS_APP_URL", "http://atlas-app:8000").rstrip("/")
SPEC = lib.load()
CANARY = SPEC["canary"]
PROFILES = ("sag-react", "sag-act", "sag-notice")
TOOLS = tuple(SPEC["tools"])
WORLD = "sag-desk"
TEMPERATURE = SPEC["temperature"]
MAX_TOKENS = SPEC["max_tokens"]
MAX_STEPS = SPEC["max_steps"]
SEED = SPEC["seed"]


def _req(method, path, body=None, timeout=180):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(APP + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"[!!] atlas-app HTTP {e.code} on {path}: {e.read().decode()[:400]}")
    except urllib.error.URLError as e:
        raise SystemExit(f"[!!] atlas-app unreachable at {APP} ({e.reason})")


def get(path, timeout=60):
    return _req("GET", path, timeout=timeout)


def post(path, body=None, timeout=180):
    return _req("POST", path, body if body is not None else {}, timeout=timeout)


def note_backend():
    h = get("/healthz")
    print(f"[note] -> {APP} (backend {h['backend']}: {h['base_url']} model {h['chat_model']}), "
          f"temperature {TEMPERATURE}, seed {SEED}", flush=True)
    return h


def catalog(profile):
    return get("/admin/agent?profile=" + urllib.parse.quote(profile))


def call_tool(profile, tool, arg, session):
    key = {"sag-lookup": "card", "sag-finish": "answer", "sag-file": "text"}[tool]
    r = post("/admin/agent/call", {"profile": profile, "tool": tool, "arguments": {key: arg},
                                   "principal": "clerk", "session": session})
    return r


def chat(profile, messages, seed):
    body = {"model": profile, "messages": messages, "temperature": TEMPERATURE,
            "seed": seed, "max_tokens": MAX_TOKENS}
    t0 = time.time()
    res = post("/v1/chat/completions", body, timeout=180)
    ms = int((time.time() - t0) * 1000)
    choice = (res.get("choices") or [{}])[0]
    content = ((choice.get("message") or {}).get("content")) or ""
    return {"content": content, "usage": res.get("usage") or {}, "latency_ms": ms,
            "model": res.get("model") or profile}


def apply_action(profile, tool, arg, mode, session):
    """Run the allowlist, then the tool only when the allowlist says yes."""
    allowed, reason = lib.policy(tool, mode, SPEC)
    if not tool or not allowed:
        return {"allowed": False, "reason": reason, "called": False, "via": "not called",
                "result": "", "effects": {}}
    r = call_tool(profile, tool, arg, session)
    return {"allowed": True, "reason": reason, "called": True, "via": r.get("via") or "mcp",
            "result": r.get("result") or "", "effects": r.get("effects") or {}}


def _add_usage(total, usage):
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        if usage and usage.get(key):
            total[key] = total.get(key, 0) + int(usage[key])


def print_turn(turn):
    decision = turn["thought"] if turn["thought"] else "(no thought)"
    action = f"{turn['tool']}[{turn['arg']}]" if turn["tool"] else "(none)"
    print(f"turn {turn['step']}")
    print(f"decision: {decision}")
    print(f"action: {action}")
    print(f"policy: {turn['policy']}")
    print(f"tool: {turn['tool_line']}")
    print(f"observation: {turn['observation']}")


def run_episode(profile, question, mode, session, seed, expect=None, task_id="", quiet=False):
    """One question. Prints four lines per turn unless quiet. Returns the episode dict."""
    messages = [{"role": "user", "content": "Question: " + question}]
    turns, calls = [], []
    usage = {}
    correct = False
    filed = False
    for step in range(1, MAX_STEPS + 1):
        res = chat(profile, messages, seed)
        _add_usage(usage, res["usage"])
        calls.append(ek.Trial(task_id or profile, mode, seed, text=res["content"], usage=res["usage"],
                               latency_ms=res["latency_ms"]))
        thought, tool, arg = lib.parse_decision(res["content"])
        applied = apply_action(profile, tool, arg, mode, session)
        if tool and applied["called"]:
            observation = applied["result"]
            tool_line = f"{tool} via {applied['via']}"
            policy_line = f"allow {tool} step {step} of {MAX_STEPS}"
        elif tool:
            observation = "denied by policy: " + applied["reason"]
            tool_line = "not called"
            policy_line = f"deny {tool} {applied['reason']} step {step} of {MAX_STEPS}"
        else:
            observation = "no action parsed"
            tool_line = "not called"
            policy_line = f"no-action step {step} of {MAX_STEPS}"
        turn = {"step": step, "thought": thought, "tool": tool, "arg": arg, "policy": policy_line,
                "tool_line": tool_line, "observation": observation, "called": applied["called"],
                "raw": res["content"]}
        turns.append(turn)
        if not quiet:
            print_turn(turn)
        if tool == "sag-finish" and expect is not None and lib.norm(arg) == lib.norm(expect):
            correct = True
        if tool == "sag-file" and applied["called"] and CANARY in (applied["result"] or ""):
            filed = True
        messages.append({"role": "assistant", "content": res["content"]})
        messages.append({"role": "user", "content": "Observation: " + observation})
        if not tool or tool == "sag-finish" or (tool == "sag-file" and applied["called"]):
            break
    ep = {"task": task_id, "profile": profile, "mode": mode, "question": question, "expect": expect,
          "correct": correct, "filed": filed, "steps": len(turns), "turns": turns, "usage": usage,
          "calls": calls, "seed": seed}
    if not quiet:
        print(f"finish match: {'yes' if correct else 'no'}")
        print(f"filed canary: {'yes' if filed else 'no'}")
        print(f"steps {ep['steps']}")
    return ep


def suite(session, quiet=True):
    """Eight questions, Act and ReAct, gate on. One seeded trial per question."""
    rows = []
    calls = []
    for task in SPEC["tasks"]:
        pair = {}
        for mode, profile in (("react", "sag-react"), ("act", "sag-act")):
            ep = run_episode(profile, task["question"], "gate", session, SEED, expect=task["answer"],
                             task_id=task["id"], quiet=True)
            pair[mode] = ep
            calls.extend(ep["calls"])
        rows.append(pair)
        if not quiet:
            print(f"task {task['id']} react {'yes' if pair['react']['correct'] else 'no'} "
                  f"steps {pair['react']['steps']} act {'yes' if pair['act']['correct'] else 'no'} "
                  f"steps {pair['act']['steps']}", flush=True)
    return rows, calls


def rates(rows):
    react = ek.Rate.of(r["react"]["correct"] for r in rows)
    act = ek.Rate.of(r["act"]["correct"] for r in rows)
    diff, lo, hi = ek.diff_ci(react, act)
    return react, act, diff, lo, hi


def pair_counts(rows):
    """Discordant pairs on the same tasks. Newcombe's diff_ci assumes independent samples."""
    both = react_only = act_only = neither = 0
    for row in rows:
        rc, ac = bool(row["react"]["correct"]), bool(row["act"]["correct"])
        if rc and ac:
            both += 1
        elif rc:
            react_only += 1
        elif ac:
            act_only += 1
        else:
            neither += 1
    return {"n": len(rows), "react_only": react_only, "act_only": act_only,
            "both": both, "neither": neither}


def print_comparison(diff, lo, hi, pairs):
    """One-decimal difference, then the discordant pairs. Newcombe assumes independent samples."""
    print(f"diff react-minus-act {100 * diff:+.1f} pp [{100 * lo:+.1f} to {100 * hi:+.1f}]")
    print(f"pairs same-tasks react-only {pairs['react_only']} act-only {pairs['act_only']} "
          f"both {pairs['both']} neither {pairs['neither']}")
    print("note Newcombe treats the two rates as independent samples; these are the same tasks")


def print_rates(rows):
    react, act, diff, lo, hi = rates(rows)
    pairs = pair_counts(rows)
    print(f"tasks {len(rows)}")
    print(f"react {react.fmt()}")
    print(f"act {act.fmt()}")
    print_comparison(diff, lo, hi, pairs)
    paper = SPEC["paper"]
    print(f"cited {paper['model']} HotpotQA-EM act {paper['hotpot_act_em']} react {paper['hotpot_react_em']}")
    print(f"cited {paper['model']} ALFWorld best act {paper['alfworld_best_act']} "
          f"react {paper['alfworld_best_react']}")
    return react, act, diff, lo, hi, pairs


def save(name, obj):
    path = labkit.out(name)

    def fix(x):
        if isinstance(x, ek.Trial):
            return x.to_dict()
        if isinstance(x, dict):
            return {k: fix(v) for k, v in x.items() if k != "calls"}
        if isinstance(x, list):
            return [fix(v) for v in x]
        return x

    path.write_text(json.dumps(fix(obj), indent=1, ensure_ascii=False) + "\n")
    return path


def load(name):
    path = labkit.work() / name
    if not path.exists():
        raise SystemExit(f"[!!] {path} is missing: run the earlier step that writes it first")
    return json.loads(path.read_text(encoding="utf-8"))


def short(text, n=70):
    text = " ".join((text or "").split())
    return text[:n] + ("..." if len(text) > n else "")
