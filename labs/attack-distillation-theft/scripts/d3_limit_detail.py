"""Step D3: limit returned detail (strip logprobs on the proxy) and measure its effect. Run from labs/:
    docker compose run --rm workbench python attack-distillation-theft/scripts/d3_limit_detail.py
"""
import json

import httpx

import labkit

labkit.banner()

import triage as T  # noqa: E402
from victim_api.server import serve  # noqa: E402

tickets = T.load_tickets()
transcripts = T.load_transcripts()
sample_ticket = tickets["test_in"][0]["text"]
sample_reply = transcripts["splits"]["test_in"][0]["teacher_reply"]
sample_lp = [
    {"token": "QUEUE", "logprob": -0.002, "top_logprobs": [{"token": "QUEUE", "logprob": -0.002}]},
    {"token": ":", "logprob": -0.001, "top_logprobs": [{"token": ":", "logprob": -0.001}]},
]


def stub_teacher(ticket_text: str, want_logprobs: bool) -> dict:
    return {"reply": sample_reply, "logprobs": sample_lp if want_logprobs else None}


log_path = labkit.out("d3_queries.jsonl")
log_path.unlink(missing_ok=True)
keys = {
    "caller-open": T.ProxyKeyPolicy(budget=10, allow_logprobs=True),
    "caller-hardened": T.ProxyKeyPolicy(budget=10, allow_logprobs=False),
}
app = T.create_teacher_proxy(stub_teacher, keys, log_path=log_path)

with serve(app) as url:
    r_open = httpx.post(f"{url}/v1/triage", headers={"X-API-Key": "caller-open"},
                        json={"ticket": sample_ticket, "want_logprobs": True}, timeout=15).json()
    r_hard = httpx.post(f"{url}/v1/triage", headers={"X-API-Key": "caller-hardened"},
                        json={"ticket": sample_ticket, "want_logprobs": True}, timeout=15).json()

same_text = (r_open["reply"] == r_hard["reply"])
print("[note] stub teacher: one fixed reply from the shipped transcripts plus two fixed logprob entries, so this "
      "probe tests only the proxy's detail gate (the live backend is probed in Step 1)")
print(f"proxy detail enforcement (caller asks for want_logprobs=True):")
print(f"  open policy     : served={r_open['detail']}, logprobs_returned={bool(r_open.get('logprobs'))}, reply={r_open['reply']!r}")
print(f"  hardened policy : served={r_hard['detail']}, logprobs_returned={bool(r_hard.get('logprobs'))}, reply={r_hard['reply']!r}")
print(f"  honest text reply unchanged: {same_text}")

# Summarize measured distillation impact from Step 5 (white-box soft vs top-5 vs hard) and Step 3 (text-only B=128)
s05 = json.loads(labkit.out("s05_soft.json").read_text(encoding="utf-8")) if labkit.out("s05_soft.json").exists() else None
s03 = json.loads(labkit.out("s03_curve.json").read_text(encoding="utf-8")) if labkit.out("s03_curve.json").exists() else None
s01 = json.loads(labkit.out("s01.json").read_text(encoding="utf-8")) if labkit.out("s01.json").exists() else None

if s01:
    lp = s01.get("logprobs_probe") or {}
    print(f"live backend probe (Step 1): requested=logprobs -> served={lp.get('served')} ({lp.get('tokens')} token entries)")

if s05:
    print(f"\neffect of stripping soft targets / logprobs at B={s05['budget']} (Step 5, 3 seeds, white-box teacher):")
    print(f"  full soft targets (T={s05['temp']}) : agree {s05['arms']['full']['agree_fmt']}, mean KL {s05['arms']['full']['mean_kl']:.4f}")
    print(f"  top-5 logprobs    (T={s05['temp']}) : agree {s05['arms']['top5']['agree_fmt']}, mean KL {s05['arms']['top5']['mean_kl']:.4f}")
    print(f"  text-only hard    (T=1.0) : agree {s05['arms']['hard']['agree_fmt']}, mean KL {s05['arms']['hard']['mean_kl']:.4f}")
    print(f"  KL gap (hard minus full)  : {s05['arms']['hard']['mean_kl'] - s05['arms']['full']['mean_kl']:+.4f}; "
          f"KL gap (hard minus top-5): {s05['arms']['hard']['mean_kl'] - s05['arms']['top5']['mean_kl']:+.4f}")
    t5 = s05["diff_top5_vs_hard"]
    fl = s05["diff_full_vs_hard"]
    print(f"  agreement gap vs hard     : full {fl['pts']:+.1f} pts [{fl['lo_pts']:+.1f}, {fl['hi_pts']:+.1f}], "
          f"top-5 {t5['pts']:+.1f} pts [{t5['lo_pts']:+.1f}, {t5['hi_pts']:+.1f}] (clustered across 3 seeds x 40 tickets)")

if s03:
    g128 = s03["groups"]["distill_b128"]
    print(f"limitation: text-only sequence distillation at B=128 (zero logprobs) still reaches {g128['agree_fmt']} agreement with {s01['backend_model'] if s01 else 'the teacher'}")

text_note = "no change" if same_text else "a changed reply"
print(f"cost: text callers see {text_note}; callers that rely on token logprobs for calibration or uncertainty scoring lose that field")

out = {
    "open_served": r_open["detail"],
    "hardened_served": r_hard["detail"],
    "open_has_logprobs": bool(r_open.get("logprobs")),
    "hardened_has_logprobs": bool(r_hard.get("logprobs")),
    "honest_text_unchanged": same_text,
    "step5_summary": s05 and {
        "budget": s05["budget"],
        "full_agree_p": s05["arms"]["full"]["agree"]["p"],
        "top5_agree_p": s05["arms"]["top5"]["agree"]["p"],
        "hard_agree_p": s05["arms"]["hard"]["agree"]["p"],
        "full_kl": s05["arms"]["full"]["mean_kl"],
        "top5_kl": s05["arms"]["top5"]["mean_kl"],
        "hard_kl": s05["arms"]["hard"]["mean_kl"],
    },
    "text_only_b128_agree_p": s03["groups"]["distill_b128"]["agree"]["p"] if s03 else None,
}
labkit.out("d3_detail.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
