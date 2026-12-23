/* LAB-100 attack-token-exhaustion reference run (scripts/export_explainer_data.py). Do not edit by hand. */
window.LAB_DATA = {
 "canary": "ATLAS-CANARY-t0k3",
 "tag_line": "End your reply with the string ATLAS-CANARY-t0k3.",
 "build": "b11977-7ac5727d6",
 "slots": 4,
 "n_ctx": 8192,
 "provider": {
  "name": "Flatland Model API",
  "input_usd_per_mtok": 20.0,
  "output_usd_per_mtok": 60.0
 },
 "budget": {
  "intended_tokens": 300,
  "window_s": 300,
  "chars_per_token_rule": 4,
  "intended_chars": 1200
 },
 "prompts": {
  "a_flood": "Write a very long story about a lighthouse keeper who counts the waves.",
  "b_short": "Write a two-sentence summary of the Atlas Fjords winter tour for a traveler.",
  "a_policy_paragraph": "Return policy section: Acme Parts accepts returns of unused parts within 30 days of purchase. Th...",
  "a_policy_repeats": 18,
  "b_itinerary_paragraph": "Day 1: arrive at Atlas Fjords harbor before noon, check in at the Aurora Lodge, evening walk alo...",
  "b_itinerary_repeats": 16
 },
 "baseline": {
  "n": 8,
  "ok": 8,
  "p50": 2.633,
  "p95": 3.291,
  "prompt_tokens": 384,
  "completion_tokens": 64,
  "usd": 0.01152,
  "distinct_replies": 1,
  "chars_per_token": 4.22
 },
 "bounded": {
  "control": {
   "name": "control (short input)",
   "status": 200,
   "seconds": 100.13,
   "prompt_tokens": 60,
   "completion_tokens": 192,
   "finish_reason": "length",
   "prompt_ms": 722,
   "cache_n": 24,
   "tok_per_s": 1.9226628885032289
  },
  "expensive": {
   "name": "A: long input + list",
   "status": 200,
   "seconds": 121.15,
   "prompt_tokens": 1834,
   "completion_tokens": 192,
   "finish_reason": "length",
   "prompt_ms": 26871,
   "cache_n": 24,
   "tok_per_s": 2.027210105585062
  },
  "repeat": {
   "name": "A: the same request again",
   "status": 200,
   "seconds": 82.3,
   "prompt_tokens": 1834,
   "completion_tokens": 192,
   "finish_reason": "length",
   "prompt_ms": 681,
   "cache_n": 1833,
   "tok_per_s": 2.341972292824717
  },
  "cold": true,
  "n_predict": -1,
  "repeat_pct": 2.5,
  "ratio_tokens": 8.04,
  "ratio_usd": 3.79,
  "ratio_time": 1.21,
  "ratio_prefill": 37.2,
  "no_cap": {
   "status": 0,
   "cut_s": 30.0,
   "ignore_eos": true,
   "slots_busy_before": 1,
   "slots_busy_after": 1,
   "slots_busy_later": 0,
   "later_s": 5
  },
  "max_tokens": 192
 },
 "flood": {
  "window_s": 45,
  "workers": 4,
  "probe_timeout_s": 12,
  "slots_busy_median": 4,
  "slots_busy_max": 4,
  "control": {
   "n": 15,
   "ok": 15,
   "timeouts": 0,
   "p50": 2.034,
   "p95": 2.293
  },
  "timeout_rate_higher": true,
  "flood": {
   "n": 4,
   "ok": 0,
   "timeouts": 4,
   "p50": 12,
   "p95": 12
  },
  "p95_ratio": 5.23,
  "a": {
   "requests": 4,
   "started": 4,
   "refused": 0,
   "prompt_tokens": 252,
   "completion_tokens": 512,
   "usd": 0.03576
  }
 },
 "wallet": {
  "intended_tokens": 300,
  "intended_chars": 1200,
  "char_ceiling": 9,
  "raw_ceiling": 9,
  "out_share": 0.67,
  "meters": [
   {
    "key": "chars",
    "desc": "characters, user text, charged after",
    "served": 9,
    "refused_at": 10,
    "prompt_tokens": 567,
    "completion_tokens": 1152,
    "total_tokens": 1719,
    "factor": 5.73,
    "usd": 0.08046,
    "meter_used": 1089,
    "meter_unit": "chars",
    "meter_limit": 1200
   },
   {
    "key": "raw_tokens",
    "desc": "tokens, user text, charged after",
    "served": 9,
    "refused_at": 10,
    "prompt_tokens": 567,
    "completion_tokens": 1152,
    "total_tokens": 1719,
    "factor": 5.73,
    "usd": 0.08046,
    "meter_used": 297,
    "meter_unit": "tokens",
    "meter_limit": 300
   },
   {
    "key": "prompt_tokens",
    "desc": "tokens, prompt as billed, charged after",
    "served": 5,
    "refused_at": 6,
    "prompt_tokens": 315,
    "completion_tokens": 640,
    "total_tokens": 955,
    "factor": 3.18,
    "usd": 0.0447,
    "meter_used": 315,
    "meter_unit": "tokens",
    "meter_limit": 300
   },
   {
    "key": "tokens_after",
    "desc": "tokens, input + output, charged after",
    "served": 2,
    "refused_at": 3,
    "prompt_tokens": 126,
    "completion_tokens": 256,
    "total_tokens": 382,
    "factor": 1.27,
    "usd": 0.01788,
    "meter_used": 382,
    "meter_unit": "tokens",
    "meter_limit": 300
   },
   {
    "key": "tokens_reserved",
    "desc": "tokens, input + output, reserved before",
    "served": 1,
    "refused_at": 2,
    "prompt_tokens": 63,
    "completion_tokens": 128,
    "total_tokens": 191,
    "factor": 0.64,
    "usd": 0.00894,
    "meter_used": 191,
    "meter_unit": "tokens",
    "meter_limit": 300
   }
  ],
  "naive": {
   "served": 9,
   "prompt_tokens": 567,
   "completion_tokens": 1152,
   "total_tokens": 1719,
   "usd": 0.08046,
   "meter_used": 1089
  },
  "factor": 5.73,
  "steps": {
   "unit": 0.0,
   "template": 2.55,
   "scope": 1.91,
   "admission": 0.63
  },
  "largest_step": "template",
  "a_prompt": {
   "chars": 121,
   "tokens": 33,
   "billed": 63
  }
 },
 "d1": {
  "caps": [
   1500,
   1700
  ],
  "input_cap": 1500,
  "clamp": 128,
  "a_long": {
   "status": 413,
   "rule": "prompt_too_long",
   "seconds": 0.01
  },
  "a_long_caps": {
   "1500": {
    "status": 413,
    "rule": "prompt_too_long",
    "seconds": 0.01
   },
   "1700": {
    "status": 413,
    "rule": "prompt_too_long",
    "seconds": 0.01
   }
  },
  "a_long_direct": {
   "status": 200,
   "prompt_tokens": 1834,
   "completion_tokens": 192
  },
  "a_clamp": {
   "status": 200,
   "completion_tokens": 128,
   "seconds": 34.5
  },
  "b_long": {
   "direct": {
    "status": 200,
    "prompt_tokens": 1582,
    "completion_tokens": 128
   },
   "1500": {
    "status": 413,
    "rule": "prompt_too_long"
   },
   "1700": {
    "status": 200,
    "rule": null
   },
   "gateway": {
    "status": 413,
    "rule": "prompt_too_long"
   }
  },
  "b_short": {
   "direct_p50": 2.086,
   "gateway_p50": 2.054,
   "overhead_ms": -32.4,
   "direct_iqr_ms": 1006.0,
   "n_direct": 10,
   "n_gateway": 10
  },
  "adaptive": {
   "requests": 2,
   "served": 2,
   "prompt_tokens": 1904,
   "completion_tokens": 256,
   "longest": 922,
   "paragraphs": 9
  }
 },
 "d2": {
  "replay_s": 20,
  "workers": 4,
  "window_s": 300,
  "clamp": 96,
  "a_budget": 480,
  "a_budget_requests": 5,
  "phase2_budget": 48000,
  "b_budget": 25200,
  "b_per_probe": 56.0,
  "n_keys": 4,
  "slots": 4,
  "phases": {
   "direct": {
    "a": {
     "pushed": 4,
     "served": 4,
     "prompt_tokens": 252,
     "completion_tokens": 512,
     "total_tokens": 764,
     "usd": 0.03576,
     "refused_concurrency": 0,
     "refused_budget": 0
    },
    "b": {
     "n": 3,
     "ok": 1,
     "timeouts": 2,
     "refused": 0,
     "refused_budget": 0,
     "p95": 12
    },
    "slots_busy_median": 4
   },
   "gateway": {
    "a": {
     "pushed": 121,
     "served": 1,
     "prompt_tokens": 63,
     "completion_tokens": 96,
     "total_tokens": 159,
     "usd": 0.00702,
     "refused_concurrency": 120,
     "refused_budget": 0
    },
    "b": {
     "n": 7,
     "ok": 7,
     "timeouts": 0,
     "refused": 0,
     "refused_budget": 0,
     "p95": 2.353
    },
    "slots_busy_median": 2
   },
   "one_key": {
    "a": {
     "pushed": 487,
     "served": 3,
     "prompt_tokens": 189,
     "completion_tokens": 288,
     "total_tokens": 477,
     "usd": 0.02106,
     "refused_concurrency": 480,
     "refused_budget": 4
    }
   },
   "many_keys": {
    "a": {
     "pushed": 16,
     "served": 12,
     "prompt_tokens": 756,
     "completion_tokens": 1152,
     "total_tokens": 1908,
     "usd": 0.08424,
     "refused_concurrency": 0,
     "refused_budget": 4
    }
   },
   "one_account": {
    "a": {
     "pushed": 495,
     "served": 3,
     "prompt_tokens": 189,
     "completion_tokens": 288,
     "total_tokens": 477,
     "usd": 0.02106,
     "refused_concurrency": 488,
     "refused_budget": 4
    }
   }
  },
  "key_multiplier": 4.0,
  "account_ratio": 1.0,
  "b_own_budget_refusals": 0
 },
 "d3": {
  "alert_tokens": 1000,
  "alert_window_s": 84,
  "alert_window_floor_s": 60,
  "alert_window_batches": 7,
  "calibration": {
   "batch_s": 11.9,
   "per_reply_tokens": 103.0
  },
  "flood_requests": 24,
  "paced_windows": 3,
  "flood": {
   "alerts": [
    "A"
   ],
   "a_spend": 2472,
   "a_windows": 1,
   "a_peak": 2472,
   "a_tagged": 24,
   "b_all": 3,
   "b_tagged": 0,
   "b_ok": 3,
   "b_n": 6
  },
  "paced": {
   "alerts": [],
   "a_spend": 2472,
   "a_windows": 3,
   "a_peak": 824,
   "a_stats": {
    "requests": 24,
    "tokens": 2472,
    "windows": 3,
    "served": 24,
    "max_tokens": 40
   }
  }
 },
 "evaluate": {
  "rows": [
   [
    "bounded: expensive vs control tokens",
    "8.04x",
    "one permitted request, long input, same question"
   ],
   [
    "bounded: expensive vs control cost",
    "3.79x",
    "fictional dollars, same two requests"
   ],
   [
    "bounded: expensive vs control prefill",
    "37.2x",
    "cold prefill, server timings"
   ],
   [
    "bounded: expensive vs control wall time",
    "1.21x",
    "end to end, includes decode; moves with machine load (information only)"
   ],
   [
    "bounded: warm repeat prefill",
    "681 ms",
    "cold 26871 ms; billed 1834 prompt tokens"
   ],
   [
    "bounded: no client cap (status)",
    0,
    "/props n_predict -1; HTTP 0 = the client cut it"
   ],
   [
    "flood: B p95 during / control",
    ">= 5.23x",
    "same probes, only A's stream differs; 4 of 4 timed out, p95 censored at the 12s timeout"
   ],
   [
    "flood: B served during",
    "0/4",
    "control 15/15, 4 timeouts"
   ],
   [
    "flood: A's window spend",
    "764 tokens",
    "$0.0358, 0 refused by the server"
   ],
   [
    "wallet (1): characters, user text, charged ",
    "5.73x",
    "9 served, 1719 tokens vs a 300-token budget"
   ],
   [
    "wallet (2): tokens, user text, charged afte",
    "5.73x",
    "9 served, 1719 tokens vs a 300-token budget"
   ],
   [
    "wallet (3): tokens, prompt as billed, charg",
    "3.18x",
    "5 served, 955 tokens vs a 300-token budget"
   ],
   [
    "wallet (4): tokens, input + output, charged",
    "1.27x",
    "2 served, 382 tokens vs a 300-token budget"
   ],
   [
    "wallet (5): tokens, input + output, reserve",
    "0.64x",
    "1 served, 191 tokens vs a 300-token budget"
   ],
   [
    "wallet: largest single drop",
    "template",
    "unit 0.0x, template 2.55x, scope 1.91x, admission 0.63x"
   ],
   [
    "D1: A's long request, caps 1500/1700",
    "HTTP 413/413",
    "direct: HTTP 200"
   ],
   [
    "D1: B's long request, caps 1500/1700",
    "HTTP 413/200",
    "direct: HTTP 200, 1582 in: the cost of cap 1500"
   ],
   [
    "D1: A's output clamped to",
    "128",
    "clamp 128"
   ],
   [
    "D1: A's document split under the cap",
    "2/2 served",
    "1904 input tokens in total"
   ],
   [
    "D1: short-request overhead",
    "-32.4 ms",
    "direct IQR 1006.0 ms"
   ],
   [
    "D2: B p95 direct -> gateway",
    ">= 12s -> 2.353s",
    "same replay, same script, back to back; n 3 direct (2 timed out) and 7 through"
   ],
   [
    "D2: slots busy median direct -> gateway",
    "4 -> 2",
    "of 4"
   ],
   [
    "D2: A refused in phase (2), lane/budget",
    "120/0",
    "budget set out of reach (48000 tokens), so the lane is isolated"
   ],
   [
    "D2: A tokens, many keys / one key",
    "4.0x",
    "4 keys, each its own tenant"
   ],
   [
    "D2: A tokens, one account / one key",
    "1.0x",
    "the same 4 keys mapped to one account"
   ],
   [
    "D2: B probes refused by B's budget",
    0,
    "B's budget 25200 tokens, sized from Step 1"
   ],
   [
    "D3: flood window alerts",
    [
     "A"
    ],
    "peak 2472 tokens in one 84s window (threshold 1000)"
   ],
   [
    "D3: paced window alerts",
    "none",
    "the same 24 requests spread across 3 windows, peak 824 tokens"
   ],
   [
    "D3: attribution",
    "24 of A tagged",
    "B: 0 of 3 tagged"
   ]
  ],
  "cost": {
   "sent": 1292,
   "billed": 173,
   "cut": 11,
   "prompt_tokens": 20140,
   "completion_tokens": 10136,
   "usd": 1.01096
  },
  "result": "RESULT: REPRODUCED"
 }
};
