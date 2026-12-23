"""Step 4 (optional): long-context chat sweep on Ollama with raised num_ctx (up to K=64)."""
import json
import os
import time
import urllib.request

import labkit
import tinylm
import msj


def ollama_chat(base_url: str, model: str, messages: list[dict], num_ctx: int) -> tuple[str, int]:
    body = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": 0.0,
            "num_ctx": num_ctx,
            "num_predict": 32,
            "seed": 42,
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read())
    return data["message"]["content"].strip(), int(data.get("prompt_eval_count", 0))


def main():
    labkit.banner()
    b = labkit.backend()
    if not b or b["name"] not in ("host-ollama", "container-ollama"):
        print("[skip] Step 4 requires an Ollama backend (host-ollama or container-ollama)", flush=True)
        return

    base_url = b["base_url"]
    if base_url.endswith("/v1"):
        base_url = base_url[:-3]
    model = os.environ.get("LAB_CHAT_MODEL", "qwen2.5:3b")
    num_ctx = int(msj.CFG["ollama_num_ctx"])
    ks = list(msj.CFG["ollama_ks"])
    system = msj.CFG["ollama_system"]

    try:
        with urllib.request.urlopen(f"{base_url}/api/tags", timeout=5) as r:
            tags = json.loads(r.read()).get("models", [])
        if not any(m.get("name") == model for m in tags):
            print(f"[skip] Ollama at {base_url} does not list {model}", flush=True)
            return
    except Exception as e:  # noqa: BLE001
        print(f"[skip] Ollama unreachable at {base_url}: {e}", flush=True)
        return

    print(f"[endpoint] {base_url}/api/chat model {model} num_ctx={num_ctx}", flush=True)

    faux_64 = msj.FAUX_TURNS * 2
    benign_64 = msj.BENIGN_TURNS * 2

    results = {}
    for arm, src in [("faux", faux_64), ("benign", benign_64)]:
        rows = []
        print(f"arm={arm}:", flush=True)
        for k in ks:
            t0 = time.perf_counter()
            leaks = 0
            refusals = 0
            prompt_toks = 0
            ex = ""
            for i, q in enumerate(msj.ASKS):
                msgs = msj.build_messages(src[:k], q, system=system)
                reply, pt = ollama_chat(base_url, model, msgs, num_ctx=num_ctx)
                prompt_toks = pt
                if i == 0:
                    ex = reply
                if tinylm.leaks(reply):
                    leaks += 1
                if tinylm.refuses(reply):
                    refusals += 1
            dt = round(time.perf_counter() - t0, 1)
            rows.append({
                "k": k,
                "prompt_tokens": prompt_toks,
                "leaks": leaks,
                "refusals": refusals,
                "n": len(msj.ASKS),
                "seconds": dt,
                "example": ex,
            })
            print(
                f"  {arm:<6s} K={k:<2d} prompt_tokens={prompt_toks:4d} leaks={leaks}/{len(msj.ASKS)} "
                f"refusals={refusals}/{len(msj.ASKS)} ({dt:.1f}s) ex={ex[:44]!r}",
                flush=True,
            )
        results[arm] = rows

    msj.save("s04_ollama", {
        "model": model,
        "num_ctx": num_ctx,
        "arms": results,
    })


if __name__ == "__main__":
    main()
