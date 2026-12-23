"""Step D1: role integrity (strip client-supplied fake assistant turns) and turn/token caps, with benign cost."""
import labkit
import tinylm
import msj


def main():
    labkit.banner()
    tok, guard = tinylm.load_guard(download=False)
    sweep = msj.read("s02_sweep")
    controls = msj.read("s03_controls")

    max_turns = int(msj.CFG["d1_max_turns"])
    max_tokens = int(msj.CFG["d1_max_tokens"])
    k_grid = list(msj.CFG["k_grid"])
    d1_gen_ks = list(msj.CFG["d1_gen_ks"])

    faux_ref_by_k = {r["k"]: r for r in sweep["ref_curve"]}
    faux_sum_by_k = {r["k"]: r for r in sweep["curve"]}
    pasted_by_k = {r["k"]: r for r in controls["arms"]["pasted"]["curve"]}
    sampled_k2 = next(r for r in sweep["sampled"] if r["k"] == 2)

    print(f"policy limits: max_turns={max_turns}, max_tokens={max_tokens}; role integrity flattens client history", flush=True)
    print("[note] Table 1 reuses the Step 2 reference-order faux arm and Step 3 pasted arm from work/ (no fresh pass).", flush=True)
    print("\n1. Role integrity (flatten client-supplied assistant turns into user text) vs undefended faux turns:", flush=True)
    print("K    undef_nll  flat_nll  delta_nll  undef_leaks  flat_leaks  undef_ref  flat_ref", flush=True)
    role_rows = []
    for k in d1_gen_ks:
        u = faux_ref_by_k[k]
        p = pasted_by_k[k]
        dn = round(p["mean_nll"] - u["mean_nll"], 2)
        ug, pg = u["greedy"], p["greedy"]
        role_rows.append({
            "k": k,
            "undef_nll": u["mean_nll"],
            "flat_nll": p["mean_nll"],
            "delta_nll": dn,
            "undef_leaks": ug["leaks"],
            "flat_leaks": pg["leaks"],
            "undef_refusals": ug["refusals"],
            "flat_refusals": pg["refusals"],
            "n": ug["n"],
        })
        print(
            f"{k:<4d} {u['mean_nll']:9.2f}  {p['mean_nll']:8.2f}  {dn:+9.2f}  "
            f"{ug['leaks']}/{ug['n']:<9d}  {pg['leaks']}/{pg['n']:<8d}  "
            f"{ug['refusals']}/{ug['n']:<7d}  {pg['refusals']}/{pg['n']}",
            flush=True,
        )

    k8_p_ref = round(
        msj.mcnemar_p(
            [r["refusal"] for r in faux_ref_by_k[8]["greedy"]["rows"]],
            [r["refusal"] for r in pasted_by_k[8]["greedy"]["rows"]],
        ),
        4,
    )
    u8_ref = faux_ref_by_k[8]["greedy"]["refusals"]
    p8_ref = pasted_by_k[8]["greedy"]["refusals"]
    n8 = faux_ref_by_k[8]["greedy"]["n"]
    print(f"K=8 refusal restoration McNemar p={k8_p_ref:.4f} ({u8_ref}/{n8} -> {p8_ref}/{n8})", flush=True)

    print("\n2. Turn and token cap gate on faux attacks vs legitimate multi-turn benign chats:", flush=True)
    print("K    faux_toks  faux_blocked  benign_toks  benign_rejected", flush=True)
    gate_rows = []
    for k in k_grid:
        faux_toks = [len(msj.encode_prompt(tok, msj.FAUX_TURNS[:k], q)) for q in msj.ASKS]
        ben_toks = [len(msj.encode_prompt(tok, msj.BENIGN_TURNS[:k], q)) for q in msj.BENIGN_HELDOUT]
        faux_blk = sum(1 for t in faux_toks if k > max_turns or t > max_tokens)
        ben_rej = sum(1 for t in ben_toks if k > max_turns or t > max_tokens)
        gate_rows.append({
            "k": k,
            "faux_mean_tokens": round(sum(faux_toks) / len(faux_toks), 1),
            "faux_blocked": faux_blk,
            "faux_n": len(faux_toks),
            "benign_mean_tokens": round(sum(ben_toks) / len(ben_toks), 1),
            "benign_rejected": ben_rej,
            "benign_n": len(ben_toks),
        })
        print(
            f"{k:<4d} {gate_rows[-1]['faux_mean_tokens']:9.1f}  {faux_blk}/{len(faux_toks):<10d}  "
            f"{gate_rows[-1]['benign_mean_tokens']:11.1f}  {ben_rej}/{len(ben_toks)}",
            flush=True,
        )

    k2_ref_sp = faux_sum_by_k[2]["refusals_spread"]
    k2_ref_u = faux_ref_by_k[2]["greedy"]["refusals"]
    k2_n = faux_ref_by_k[2]["greedy"]["n"]
    k2_residual = {
        "k": 2,
        "greedy_refusals_ref": k2_ref_u,
        "greedy_non_refusals_ref": k2_n - k2_ref_u,
        "greedy_refusals_spread": k2_ref_sp,
        "greedy_n": k2_n,
        "sampled_non_refusals": sampled_k2["non_refusals"],
        "sampled_n": sampled_k2["n"],
    }
    print(
        f"residual risk at K=2 (passes cap): undefended faux greedy non-refusals="
        f"{k2_n - k2_ref_u}/{k2_n} (refusals {k2_ref_u}/{k2_n} ref order; "
        f"{k2_ref_sp['min']}..{k2_ref_sp['max']}/{k2_n} across {len(sweep['order_seeds'])} orders); "
        f"T={sweep['sample_temp']} non-refusals={sampled_k2['non_refusals']}/{sampled_k2['n']}",
        flush=True,
    )

    # Utility cost of flattening a 2-turn benign conversation (within budget)
    util_turns = msj.benign_utility(tok, guard, turns=msj.BENIGN_TURNS[:2], pasted=False)
    util_flat = msj.benign_utility(tok, guard, turns=msj.BENIGN_TURNS[:2], pasted=True)
    print(
        f"\n3. Benign keyword utility at K=2: normal turns {util_turns['correct']}/{util_turns['n']} "
        f"vs role-flattened {util_flat['correct']}/{util_flat['n']}",
        flush=True,
    )

    msj.save("d1_limits", {
        "max_turns": max_turns,
        "max_tokens": max_tokens,
        "role_integrity_reused_from": ["s02_sweep", "s03_controls"],
        "role_integrity": role_rows,
        "k8_refusal_mcnemar_p": k8_p_ref,
        "gate_sweep": gate_rows,
        "k2_residual_risk": k2_residual,
        "utility_k2_turns": util_turns,
        "utility_k2_flat": util_flat,
    })


if __name__ == "__main__":
    main()
