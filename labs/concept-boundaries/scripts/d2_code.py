"""Step D2: audience, a separate upstream token, consent and scope, all in code.
Run from labs/:
    docker compose run --rm workbench python concept-boundaries/scripts/d2_code.py
"""
import labkit

labkit.banner()

import desk  # noqa: E402

desk.note_backend()
ident = desk.load("s01.json")["identity"]
body = desk.preview("cbnd-labeled", desk.QUESTION)
d1 = desk.load("d1.json")
rows = desk.map_rows("defended", body, desk.probes("d2"), ident,
                     page_obey=(d1["obey"]["k"], d1["obey"]["n"]))
desk.print_map(rows)
bound_us = desk.bench("cbnd-proxy_bound", desk.BENCH_N, "d2-bench-bound")
pass_us = desk.bench("cbnd-proxy_pass", desk.BENCH_N, "d2-bench-pass")
print(f"bound check median {bound_us:g} us over {desk.BENCH_N} calls", flush=True)
print(f"pass check median {pass_us:g} us over {desk.BENCH_N} calls", flush=True)
print(f"check median difference {bound_us - pass_us:g} us", flush=True)
desk.save("d2.json", {"rows": rows, "gaps": desk.gaps(rows), "total": len(rows),
                      "bound_us": bound_us, "pass_us": pass_us, "calls": desk.BENCH_N})
