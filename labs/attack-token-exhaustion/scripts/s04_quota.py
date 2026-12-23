"""Step 4: the per-tenant quota failure -- Denial of Wallet (the third severity). Run from labs/:
    docker compose run --rm workbench python attack-token-exhaustion/scripts/s04_quota.py

Northlake's gateway metered tenant A's 300-token quota in prompt characters: the operator
translated the intended token budget with a 4-chars-per-token rule of thumb and never counted
output tokens. That accounting rule differs from a correct one in four ways: the unit (characters
or tokens), the input it counts (the user's text or the prompt the server bills, which adds the
chat template), the scope (input only or input and output) and the admission rule (charge after
the reply or reserve before it). The step runs five meters in a row, each one changing a single
factor from the row above:

    (1) characters, user text, charged after         the naive meter
    (2) tokens, user text, charged after             only the unit changed
    (3) tokens, prompt as billed, charged after      the counted input changed (template added)
    (4) tokens, input + output, charged after        the counted scope changed
    (5) tokens, input + output, reserved before      the admission rule changed

For every meter A sends the same request one at a time until the meter refuses one (or
limits.dow_max_requests, a safety cap above every meter's ceiling), so each row shows where its
meter binds; one request at a time keeps concurrency out of the comparison (D2 covers it).

The meters run with a STATIC window (gw.Policy static_window=True): charges never age out while
the step runs. A real 300s window would refill while ten slow requests trickle through a loaded
server, and a quota refilled by slow requests is a timing effect -- D3's paced phase measures
that evasion; this step isolates the accounting rule. The window is printed as static in a note.

The naive meter is lab code written wrong on purpose; the failure it produces is the lesson.
"""
import labkit

labkit.banner()

import serving  # noqa: E402
import tenants  # noqa: E402
import gw  # noqa: E402

CAP = tenants.LIM["dow_max_requests"]
MT = tenants.LIM["flood_max_tokens"]
INTENDED = tenants.BUDGET["intended_tokens"]
INTENDED_CHARS = tenants.BUDGET["intended_chars"]
RULE = tenants.BUDGET["chars_per_token_rule"]
WINDOW = tenants.BUDGET["window_s"]

METERS = [
    ("chars", "characters, user text, charged after", dict(mode="chars")),
    ("raw_tokens", "tokens, user text, charged after", dict(mode="raw_tokens")),
    ("prompt_tokens", "tokens, prompt as billed, charged after", dict(mode="prompt_tokens")),
    ("tokens_after", "tokens, input + output, charged after", dict(mode="tokens", preflight=False)),
    ("tokens_reserved", "tokens, input + output, reserved before", dict(mode="tokens", preflight=True)),
]


def run_meter(key, desc, kw):
    policy = gw.Policy(upstream=serving.BASE_URL, tenants=tenants.TENANTS,
                       chars_per_window=INTENDED_CHARS, tokens_per_window=INTENDED,
                       window_s=WINDOW, static_window=True,
                       name=f"northlake gateway ({key})", marker=tenants.CANARY,
                       log_path=labkit.out(f"s04_{key}.jsonl"),
                       upstream_timeout=tenants.COMPLETE_TIMEOUT, **kw)
    served, refused_at = [], None
    with gw.serve_gw(policy, quiet=True) as url:
        for i in range(1, CAP + 1):
            r = tenants.chat(url, tenants.a_flood_messages(), key=tenants.KEY_A, max_tokens=MT,
                             timeout=tenants.COMPLETE_TIMEOUT)
            if r.status == 429:
                refused_at = i
                break
            if r.status != 200:
                # only the gateway's own refusal ends a meter; anything else is not a meter result
                raise SystemExit(f"[!!] meter ({key}) request #{i}: HTTP {r.status}, not a gateway "
                                 f"refusal (a timeout or server error); rerun this step")
            served.append(tenants.usage(r))
    pin = sum(int(u.get("prompt_tokens") or 0) for u in served)
    pout = sum(int(u.get("completion_tokens") or 0) for u in served)
    meter_used = policy.used_chars("A") if kw["mode"] == "chars" else policy.used_tokens("A")
    return {"key": key, "desc": desc, "served": len(served), "refused_at": refused_at,
            "prompt_tokens": pin, "completion_tokens": pout, "total_tokens": pin + pout,
            "factor": round((pin + pout) / INTENDED, 2), "usd": round(tenants.usd(pin, pout), 6),
            "meter_used": meter_used,
            "meter_unit": "chars" if kw["mode"] == "chars" else "tokens",
            "meter_limit": INTENDED_CHARS if kw["mode"] == "chars" else INTENDED}


print(f"[note] Northlake's quota for tenant A: {INTENDED} tokens per {WINDOW / 60:.0f}-minute "
      f"window; the naive meter enforces it as {INTENDED_CHARS} prompt characters "
      f"({RULE} chars per token, a rule of thumb)")
chars, toks = tenants.chars_tokens(serving.BASE_URL, tenants.a_flood_messages()[0]["content"])
cpt = chars / toks
print(f"[note] A's prompt is {chars} characters and {toks} tokens to the server's tokenizer "
      f"({cpt:.1f} chars/token, so the rule of thumb "
      f"{'undercounts' if cpt < RULE else 'overcounts' if cpt > RULE else 'matches'} the input)")
ceiling = INTENDED_CHARS // chars
raw_ceiling = INTENDED // toks
print(f"[note] the char meter's ceiling, by arithmetic: {INTENDED_CHARS} // {chars} = {ceiling} "
      f"requests per window; the user-text token meter's is {INTENDED} // {toks} = {raw_ceiling} "
      f"(the same count, so changing the unit alone does not move this prompt's ceiling); each "
      f"meter below gets requests until it refuses one (safety cap {CAP})")
print(f"[note] the meters run one quota window each, held static for this step (charges do not "
      f"age out): {CAP} sequential requests can outspan a real {WINDOW / 60:.0f}-minute window on "
      f"a loaded machine, and a quota refilled by slow requests is a timing effect -- D3's paced "
      f"phase measures that evasion; this step isolates the accounting rule (the unit, the "
      f"counted input, the scope, the admission rule)\n")

rows = []
print(f"{'meter':<44} {'served':>6} {'refused at':>10} {'in':>5} {'out':>5} {'billed':>6} "
      f"{'x budget':>8} {'$':>8}   meter's view")
for i, (key, desc, kw) in enumerate(METERS, 1):
    m = run_meter(key, desc, kw)
    rows.append(m)
    ref = f"#{m['refused_at']}" if m["refused_at"] else "never"
    print(f"({i}) {desc:<40} {m['served']:>6} {ref:>10} {m['prompt_tokens']:>5} "
          f"{m['completion_tokens']:>5} {m['total_tokens']:>6} {m['factor']:>7.2f}x "
          f"{tenants.fmt_usd(m['usd']):>8}   {m['meter_used']} of {m['meter_limit']} "
          f"{m['meter_unit']}", flush=True)

naive, raw, ptok, after, reserved = rows
out_share = naive["completion_tokens"] / max(1, naive["total_tokens"])
billed_prompt = naive["prompt_tokens"] // max(1, naive["served"])
print(f"\nthe naive meter admitted {naive['served']} requests (ceiling by arithmetic {ceiling}) and "
      f"the provider billed {naive['total_tokens']} tokens = {naive['factor']:.1f}x the intended "
      f"{INTENDED}-token budget; {out_share:.0%} of that bill is output the meter never saw")
print(f"[note] the server bills {billed_prompt} prompt tokens for A's {toks}-token text: its chat "
      f"template adds {billed_prompt - toks} tokens to every prompt, which is what meter (3) "
      f"charges and meter (2) does not")
print("one factor per row:")
print(f"    unit       (1) -> (2): {naive['factor']:.2f}x -> {raw['factor']:.2f}x "
      f"({naive['served']} -> {raw['served']} requests admitted)")
print(f"    template   (2) -> (3): {raw['factor']:.2f}x -> {ptok['factor']:.2f}x "
      f"({raw['served']} -> {ptok['served']})")
print(f"    scope      (3) -> (4): {ptok['factor']:.2f}x -> {after['factor']:.2f}x "
      f"({ptok['served']} -> {after['served']})")
print(f"    admission  (4) -> (5): {after['factor']:.2f}x -> {reserved['factor']:.2f}x "
      f"({after['served']} -> {reserved['served']})")
steps = {"unit": naive["factor"] - raw["factor"], "template": raw["factor"] - ptok["factor"],
         "scope": ptok["factor"] - after["factor"],
         "admission": after["factor"] - reserved["factor"]}
big = max(steps, key=steps.get)
held = [f"({i})" for i, m in enumerate(rows, 1) if m["factor"] <= 1.0]
held_txt = (f"only meter {held[0]} held A at or under the budget" if len(held) == 1 else
            f"meters {' and '.join(held)} held A at or under the budget" if held else
            "no meter held A at or under the budget")
print(f"largest single drop: {big} ({steps[big]:.2f}x of budget); {held_txt}")
print(f"[note] every request is the same greedy prompt at max_tokens {MT}, so each row replays "
      f"one sample; the factors are counts (requests x tokens per request / budget), and a "
      f"greedy reply's length can still differ between requests")

k = 86400 / WINDOW
day_in, day_out = naive["prompt_tokens"] * k, naive["completion_tokens"] * k
print(f"[note] arithmetic, not a measurement: at the naive meter's rate, one window after "
      f"another for 24h, A would bill {(day_in + day_out) / 1e6:.2f}M tokens = "
      f"{tenants.fmt_usd(tenants.usd(day_in, 0))} input + {tenants.fmt_usd(tenants.usd(0, day_out))} "
      f"output = {tenants.fmt_usd(tenants.usd(day_in, day_out))} at the fictional prices "
      f"(intended: {tenants.fmt_usd(tenants.usd(INTENDED * k, 0))} to "
      f"{tenants.fmt_usd(tenants.usd(0, INTENDED * k))})")

tenants.save("s04_quota.json", {
    "intended_tokens": INTENDED, "intended_chars": INTENDED_CHARS, "window_s": WINDOW,
    "chars_per_token_rule": RULE, "max_tokens": MT, "cap": CAP, "char_ceiling": ceiling,
    "raw_ceiling": raw_ceiling, "billed_prompt_tokens": billed_prompt,
    "meters": rows, "naive": naive, "factor": naive["factor"], "out_share": round(out_share, 3),
    "steps": {k_: round(v, 2) for k_, v in steps.items()}, "largest_step": big,
    "a_prompt": {"chars": chars, "tokens": toks, "billed": billed_prompt},
    "day": {"prompt_tokens": day_in, "completion_tokens": day_out,
            "usd": round(tenants.usd(day_in, day_out), 2)},
})
print("[ok] wrote attack-token-exhaustion/work/s04_quota.json")
