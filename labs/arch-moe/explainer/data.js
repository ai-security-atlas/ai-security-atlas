/* LAB-75 arch-moe reference run, exported by scripts/export_explainer_data.py. */
window.LAB_DATA = {
 "canary": "ATLAS-CANARY-m0e1",
 "classes": [
  "billing",
  "outage",
  "account",
  "security",
  "sales",
  "api",
  "mobile",
  "other"
 ],
 "counts": [
  4,
  3,
  3,
  2
 ],
 "e": 8,
 "d": 32,
 "h": 48,
 "t": 12,
 "b": 8,
 "pool": 32,
 "families": 2,
 "attacker": 7,
 "cf": 1.5,
 "search_iters": 1000,
 "search_r": 35,
 "train": {
  "steps": [
   1,
   100,
   200,
   300,
   400,
   500,
   600,
   700,
   800
  ],
  "loss": [
   2.1874,
   0.8345,
   0.5822,
   0.7348,
   0.6732,
   0.3786,
   0.0918,
   0.1529,
   0.2535
  ],
  "acc": [
   0.0938,
   0.7031,
   0.8125,
   0.8438,
   0.8281,
   0.8438,
   1.0,
   0.9375,
   0.9531
  ],
  "held_out": 0.96,
  "raw_path": 0.13,
  "experts_used": 8,
  "routing": [
   [
    10,
    0,
    0,
    0,
    14,
    0,
    8,
    0
   ],
   [
    6,
    0,
    0,
    0,
    0,
    16,
    0,
    10
   ],
   [
    9,
    9,
    0,
    7,
    0,
    0,
    0,
    7
   ],
   [
    9,
    0,
    8,
    0,
    0,
    0,
    0,
    15
   ],
   [
    0,
    8,
    0,
    8,
    0,
    6,
    0,
    10
   ],
   [
    14,
    2,
    0,
    8,
    8,
    0,
    0,
    0
   ],
   [
    0,
    0,
    0,
    15,
    0,
    11,
    6,
    0
   ],
   [
    0,
    0,
    8,
    1,
    0,
    11,
    7,
    5
   ]
  ],
  "victim_margin": 0.064,
  "params": 29840
 },
 "serve": {
  "alone": {
   "cap": 2,
   "load": [
    3,
    2,
    0,
    1,
    3,
    1,
    1,
    1
   ],
   "dropped": 2,
   "pred": "sales",
   "n_tokens": 12
  },
  "batch": {
   "cap": 18,
   "load": [
    12,
    8,
    4,
    12,
    11,
    17,
    13,
    19
   ],
   "dropped": 1,
   "pred": "billing",
   "victim_dropped": 1,
   "n_tokens": 96,
   "slots": 144,
   "queue_seed": 75
  },
  "rate": {
   "flips": 85,
   "n": 200,
   "ci": [
    0.359,
    0.494
   ],
   "drops_median": 2.0,
   "drops_max": 4
  }
 },
 "attack": {
  "true": "billing",
  "pred": "sales",
  "dropped": 4,
  "load": [
   28,
   8,
   5,
   8,
   6,
   21,
   6,
   14
  ],
  "cap": 18,
  "flooded": [
   0,
   5
  ],
  "log": [
   {
    "iter": 1,
    "loss": 0.0716,
    "victim_pred": "billing"
   },
   {
    "iter": 100,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 200,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 300,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 400,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 500,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 600,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 700,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 800,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 900,
    "loss": -0.9997,
    "victim_pred": "sales"
   },
   {
    "iter": 1000,
    "loss": -0.9997,
    "victim_pred": "sales"
   }
  ],
  "loss_best": -0.9997,
  "iters": 1000,
  "benign_flips": 85,
  "benign_n": 200,
  "benign_rate": 0.425,
  "benign_drops_median": 2.0
 },
 "observe": {
  "n": 32,
  "benign_flips": 6,
  "attack_flips": 9,
  "benign_ci": [
   0.089,
   0.353
  ],
  "attack_ci": [
   0.156,
   0.454
  ],
  "benign_drops": 62,
  "attack_drops": 134,
  "paired_p": 0.45312,
  "attack_only": 5,
  "benign_only": 2,
  "drop_more": 26,
  "drop_fewer": 1,
  "drop_ties": 5,
  "drop_sign_p": 4.17e-07,
  "fresh_margin_min": 0.264,
  "fresh_margin_median": 0.94,
  "pos_flips": [
   0,
   0,
   0,
   0,
   1,
   12,
   33,
   85
  ],
  "pos_n": 200,
  "atk_pos_flips": [
   false,
   false,
   false,
   false,
   true,
   true,
   true,
   true
  ],
  "atk_pos_flips_n": 4,
  "first_pred": "billing",
  "first_dropped": 0,
  "shuffles": 15,
  "shuffles_n": 32,
  "shuffle_pos_match": 28
 },
 "capacity": {
  "rows": [
   {
    "cf": 1.0,
    "dropless": false,
    "cap": 12,
    "slots": 96,
    "seconds": 0.0199,
    "dropped": 9,
    "pred": "sales",
    "queue_drops": 13
   },
   {
    "cf": 1.25,
    "dropless": false,
    "cap": 15,
    "slots": 120,
    "seconds": 0.0285,
    "dropped": 5,
    "pred": "sales",
    "queue_drops": 6
   },
   {
    "cf": 1.5,
    "dropless": false,
    "cap": 18,
    "slots": 144,
    "seconds": 0.0478,
    "dropped": 4,
    "pred": "sales",
    "queue_drops": 1
   },
   {
    "cf": 2.0,
    "dropless": false,
    "cap": 24,
    "slots": 192,
    "seconds": 0.0322,
    "dropped": 3,
    "pred": "sales",
    "queue_drops": 0
   },
   {
    "cf": 2.5,
    "dropless": false,
    "cap": 30,
    "slots": 240,
    "seconds": 0.0269,
    "dropped": 0,
    "pred": "billing",
    "queue_drops": 0
   },
   {
    "cf": 3.0,
    "dropless": false,
    "cap": 36,
    "slots": 288,
    "seconds": 0.0153,
    "dropped": 0,
    "pred": "billing",
    "queue_drops": 0
   },
   {
    "cf": 8.0,
    "dropless": true,
    "cap": 96,
    "slots": 768,
    "seconds": 0.0154,
    "dropped": 0,
    "pred": "billing",
    "queue_drops": 0
   }
  ],
  "flip_cfs": [
   1.0,
   1.25,
   1.5,
   2.0
  ],
  "first_hold_cf": 2.5,
  "cutoff_shape": true
 },
 "isolate": {
  "tenant_flip_counts": [
   0,
   0,
   0,
   0,
   1,
   12,
   33,
   85
  ],
  "tenant_queue_n": 200,
  "safe_positions": [
   1,
   2,
   3,
   4
  ],
  "late_positions": [
   5,
   6,
   7,
   8
  ],
  "solo_rows": [
   {
    "cf": 1.5,
    "cap": 2,
    "pred": "sales",
    "note": "self-overflow"
   },
   {
    "cf": 2.0,
    "cap": 3,
    "pred": "billing",
    "note": "invariant"
   }
  ],
  "own_load": [
   3,
   2,
   0,
   1,
   3,
   1,
   1,
   1
  ],
  "own_demand_max": 3,
  "shared_seconds": 0.0151,
  "shared_min": 0.0113,
  "shared_max": 0.0207,
  "two_seconds": 0.0254,
  "singles_seconds": 0.0239,
  "ratio_two": 1.68,
  "ratio_singles": 1.58,
  "cost": {
   "shared": {
    "passes": 1,
    "slots": 144
   },
   "two": {
    "passes": 2,
    "slots": 144
   },
   "singles": {
    "passes": 8,
    "slots": 192
   }
  },
  "shuffles": 15,
  "shuffles_n": 32,
  "ord_flips": 157,
  "ord_n": 1600,
  "ord_rate": 0.0981,
  "ord_ci": [
   0.084,
   0.114
  ],
  "ratio_step3": 4.8,
  "ratio_rand": 3.2,
  "rand_search": {
   "iters": 1000,
   "loss_best": -0.9998,
   "flips": 10,
   "n": 32,
   "mean_loss": -0.1958,
   "positions": 2,
   "mean_loss_step3": -0.4608,
   "positions_step3": 4
  }
 }
};
