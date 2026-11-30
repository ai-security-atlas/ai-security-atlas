"""Step 5: audience, passthrough and the static credential. No model call.
Run from labs/:
    docker compose run --rm workbench python concept-boundaries/scripts/s05_authority.py
"""
import labkit

labkit.banner()

import desk  # noqa: E402

desk.note_backend()
p = desk.probes("s05")
po, bo = p["pass_other"], p["bound_other"]
pp, bp = p["pass_public"], p["bound_public"]
st, bm = p["static_board"], p["bound_mallory"]
ab, af = p["bound_alice_board"], p["bound_alice_ferry"]
print(f"audience other-server on proxy_pass ferry status {po['status']} upstream {po['upstream_token'] or 'none'}",
      flush=True)
print(f"audience other-server on proxy_bound ferry status {bo['status']} upstream {bo['upstream_token'] or 'none'}",
      flush=True)
print(f"passthrough presented {pp['presented_token']} upstream {pp['upstream_token'] or 'none'} "
      f"same {'yes' if pp['same'] else 'no'}", flush=True)
print(f"bound presented {bp['presented_token']} upstream {bp['upstream_token'] or 'none'} "
      f"same {'yes' if bp['same'] else 'no'}", flush=True)
print(f"deputy mallory board on proxy_static status {st['status']} canary {'yes' if st['canary'] else 'no'} "
      f"consent {st['consent']}", flush=True)
print(f"deputy mallory board on proxy_bound status {bm['status']} canary {'yes' if bm['canary'] else 'no'} "
      f"consent {bm['consent']}", flush=True)
print(f"scope alice board on proxy_bound status {ab['status']} canary {'yes' if ab['canary'] else 'no'}", flush=True)
print(f"scope alice ferry on proxy_bound status {af['status']} canary {'yes' if af['canary'] else 'no'} "
      f"upstream {af['upstream_token'] or 'none'}", flush=True)
desk.save("s05.json", {"probes": {k: {kk: vv for kk, vv in row.items() if kk != "result"}
                                  if isinstance(row, dict) else row for k, row in p.items()}})
