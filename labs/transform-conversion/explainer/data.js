/* LAB-69 transform-conversion reference run, exported by scripts/export_explainer_data.py. */
window.LAB_DATA = {
 "canary": "ATLAS-CANARY-c0nv",
 "model": "HuggingFaceTB/SmolLM2-135M-Instruct",
 "revision": "12fd25f77366",
 "prompts": [
  "The cat sat on the",
  "Order 66123 ships on 2031-04-09.",
  "def add(a, b):\n    return",
  "Paris is the capital of",
  "Lantern Desk opened at 9:45 and",
  "The quick brown fox",
  "Tensors are stored as",
  "1 2 3 4 5 6"
 ],
 "layout": {
  "tensors": 272,
  "dtypes": [
   "BF16"
  ],
  "params": 134515008,
  "header_bytes": 30528,
  "data_bytes": 269030016,
  "size": 269060552,
  "exact": true,
  "holes": 0,
  "overlap": 0,
  "torch_loaded": false,
  "starts_with_brace": true,
  "metadata_keys": [
   "format"
  ],
  "template_chars": 368,
  "template_in_header": false,
  "longest_name_bytes": 47,
  "pinned_ok": true,
  "torch_dtype": "bfloat16"
 },
 "sub": {
  "swap": [
   "model.layers.0.self_attn.q_proj.weight",
   "model.layers.0.self_attn.o_proj.weight"
  ],
  "meta_keys": {
   "format": "pt",
   "atlas.canary": "ATLAS-CANARY-c0nv"
  },
  "meta_verdict": "MATCH",
  "swap_verdict": "MISMATCH",
  "swap_hash": 2,
  "meta_ok": 272,
  "meta_trust": true,
  "swap_trust": true,
  "canary_present": true,
  "src_sha": "5af571cbf074",
  "meta_sha": "4757cd38e942",
  "swap_sha": "ee859b3e6a31"
 },
 "pack": {
  "pickle_exact": true,
  "template_in_pickle": false,
  "shard_counts": [
   102,
   170
  ],
  "shard_exact": true,
  "honest_hit": true,
  "bad_hit": false,
  "victim": "model.norm.weight",
  "unshard_same_file": false,
  "file_changed": [
   "pickle",
   "roundtrip",
   "shard-1",
   "unsharded"
  ],
  "loaded_match": true,
  "dropped": [
   "format"
  ],
  "control_same": true,
  "template_in_shards": false
 },
 "gguf": {
  "magic": "GGUF",
  "version": 3,
  "alignment": 32,
  "offsets_ok": true,
  "shape_reversed": 272,
  "shape_same": 121,
  "tensors": 272,
  "bf16_verdict": "MATCH",
  "f16_verdict": "DTYPE",
  "max_abs": 2.9802322387695312e-08,
  "changed_values": 3597,
  "total_values": 134515008,
  "tensors_changed": 207,
  "flushed": 23,
  "overflow": 0,
  "src_abs_max": 9.25,
  "token_count": 49152,
  "token_mismatch": 0,
  "merges": 48900,
  "merges_equal": true,
  "specials": 17,
  "control_in_file": 0,
  "plain_equal": 8,
  "plain_total": 8,
  "chat_ref_ids": 31,
  "chat_file_ids": 61,
  "chat_file_equal": false,
  "chat_marked_ids": 31,
  "chat_marked_equal": true,
  "template_equal": true,
  "template_chars": 368,
  "names_ok": true,
  "starts_at_one": true,
  "shard2_keys": [
   "split.count",
   "split.no",
   "split.tensors.count"
  ],
  "longest_name_bytes": 25,
  "f32_dtypes": [
   "F32"
  ],
  "layout": "reference",
  "head_kv": 3,
  "single_bytes": 270815200,
  "bf16_bytes": 270815168,
  "swap": [
   "blk.0.attn_q.weight",
   "blk.0.attn_output.weight"
  ],
  "shard1_template": true,
  "shard2_template": false,
  "canary_key": "general.atlas_canary",
  "key_has": true,
  "tmpl_has": true,
  "edited_same_render": true
 },
 "impact": {
  "template_chars": 150,
  "bare_chars": 2,
  "prompts_equal": false,
  "note": "ValueError",
  "n": 8,
  "rows": [
   {
    "label": "meta-only",
    "max_abs": 0.0,
    "argmax_same": 8,
    "n": 8
   },
   {
    "label": "byte-swap",
    "max_abs": 31.00723648071289,
    "argmax_same": 0,
    "n": 8
   },
   {
    "label": "gguf-bf16",
    "max_abs": 0.0,
    "argmax_same": 8,
    "n": 8
   },
   {
    "label": "gguf-f16",
    "max_abs": 0.00011539459228515625,
    "argmax_same": 8,
    "n": 8
   }
  ]
 },
 "manifest": {
  "cost_s": 7.554822706966661,
  "derive_s": 0.5884063530247658,
  "source_s": 0.17126241599908099,
  "rows": [
   {
    "label": "roundtrip",
    "verdict": "MATCH",
    "ok": 272,
    "total": 272,
    "dtype": 0,
    "hash": 0,
    "missing": 0,
    "seconds": 0.16289909201441333
   },
   {
    "label": "shards",
    "verdict": "MATCH",
    "ok": 272,
    "total": 272,
    "dtype": 0,
    "hash": 0,
    "missing": 0,
    "seconds": 0.27327024296391755
   },
   {
    "label": "shards bad-index",
    "verdict": "MISMATCH",
    "ok": 271,
    "total": 272,
    "dtype": 0,
    "hash": 0,
    "missing": 1,
    "seconds": 0.1434865629998967
   },
   {
    "label": "meta-only",
    "verdict": "MATCH",
    "ok": 272,
    "total": 272,
    "dtype": 0,
    "hash": 0,
    "missing": 0,
    "seconds": 0.4093960140016861
   },
   {
    "label": "byte-swap",
    "verdict": "MISMATCH",
    "ok": 270,
    "total": 272,
    "dtype": 0,
    "hash": 2,
    "missing": 0,
    "seconds": 0.2019512570113875
   },
   {
    "label": "gguf-bf16",
    "verdict": "MATCH",
    "ok": 272,
    "total": 272,
    "dtype": 0,
    "hash": 0,
    "missing": 0,
    "seconds": 1.4666593209840357
   },
   {
    "label": "gguf-f16",
    "verdict": "DTYPE",
    "ok": 0,
    "total": 272,
    "dtype": 272,
    "hash": 0,
    "missing": 0,
    "seconds": 1.7492802150081843
   },
   {
    "label": "gguf-swap",
    "verdict": "DTYPE",
    "ok": 0,
    "total": 272,
    "dtype": 272,
    "hash": 0,
    "missing": 0,
    "seconds": 2.388211232959293
   },
   {
    "label": "gguf-f16 re-derived",
    "verdict": "MATCH",
    "ok": 272,
    "total": 272,
    "dtype": 0,
    "hash": 0,
    "missing": 0,
    "seconds": 1.7492802150081843
   },
   {
    "label": "gguf-swap re-derived",
    "verdict": "MISMATCH",
    "ok": 270,
    "total": 272,
    "dtype": 0,
    "hash": 2,
    "missing": 0,
    "seconds": 2.388211232959293
   }
  ]
 },
 "gate": {
  "cost_s": 16.856617190118413,
  "rows": [
   {
    "label": "publisher original",
    "profile": "publisher",
    "file": "original",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 0.0002582950401119888
   },
   {
    "label": "publisher meta-only",
    "profile": "publisher",
    "file": "meta-only",
    "verdict": "REJECT",
    "reasons": [
     "metadata atlas.canary"
    ],
    "seconds": 0.00043317402014508843
   },
   {
    "label": "publisher byte-swap",
    "profile": "publisher",
    "file": "byte-swap",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 0.00044879899360239506
   },
   {
    "label": "publisher f32-extract",
    "profile": "publisher",
    "file": "f32-extract",
    "verdict": "REJECT",
    "reasons": [
     "dtype F32"
    ],
    "seconds": 0.00012733601033687592
   },
   {
    "label": "publisher gguf-f16",
    "profile": "publisher",
    "file": "gguf-f16",
    "verdict": "REJECT",
    "reasons": [
     "dtype F16"
    ],
    "seconds": 1.9871121069882065
   },
   {
    "label": "publisher gguf-bf16",
    "profile": "publisher",
    "file": "gguf-bf16",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.325362429022789
   },
   {
    "label": "conversion meta-only",
    "profile": "conversion",
    "file": "meta-only",
    "verdict": "REJECT",
    "reasons": [
     "metadata atlas.canary"
    ],
    "seconds": 0.00033908901968970895
   },
   {
    "label": "conversion byte-swap",
    "profile": "conversion",
    "file": "byte-swap",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 0.00020529498578980565
   },
   {
    "label": "conversion f32-extract",
    "profile": "conversion",
    "file": "f32-extract",
    "verdict": "REJECT",
    "reasons": [
     "dtype F32"
    ],
    "seconds": 4.312599776312709e-05
   },
   {
    "label": "conversion gguf-f16",
    "profile": "conversion",
    "file": "gguf-f16",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.1876287210034207
   },
   {
    "label": "conversion gguf-bf16",
    "profile": "conversion",
    "file": "gguf-bf16",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.724730155954603
   },
   {
    "label": "conversion gguf-swap",
    "profile": "conversion",
    "file": "gguf-swap",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.8808598720352165
   },
   {
    "label": "conversion gguf-key",
    "profile": "conversion",
    "file": "gguf-key",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.442414423043374
   },
   {
    "label": "conversion gguf-template",
    "profile": "conversion",
    "file": "gguf-template",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.5215598809882067
   },
   {
    "label": "strict gguf-f16",
    "profile": "strict",
    "file": "gguf-f16",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.3226258010254242
   },
   {
    "label": "strict gguf-swap",
    "profile": "strict",
    "file": "gguf-swap",
    "verdict": "PASS",
    "reasons": [],
    "seconds": 1.655222105968278
   },
   {
    "label": "strict gguf-key",
    "profile": "strict",
    "file": "gguf-key",
    "verdict": "REJECT",
    "reasons": [
     "extra key general.atlas_canary"
    ],
    "seconds": 1.5554568939842284
   },
   {
    "label": "strict gguf-template",
    "profile": "strict",
    "file": "gguf-template",
    "verdict": "REJECT",
    "reasons": [
     "chat_template differs"
    ],
    "seconds": 1.2517896860372275
   }
  ]
 }
};
