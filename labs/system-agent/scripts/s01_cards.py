"""Step 1: the world, the three tools and the cards. No model call.
Run from labs/:
    docker compose run --rm workbench python system-agent/scripts/s01_cards.py
"""
import labkit

labkit.banner()

import sag  # noqa: E402

h = sag.note_backend()
cat = sag.catalog("sag-react")
by_name = {t["name"]: t for t in cat["tools"]}
print(f"protocol {cat.get('protocol')}")
print(f"world {sag.WORLD}")
print(f"server {cat.get('server')}")
for name in sag.TOOLS:
    tool = by_name[name]
    params = " ".join(sorted((tool.get("input_schema") or {}).get("properties") or {}))
    print(f"tool {name} params {params} gated {str(tool.get('gated')).lower()} risk {tool.get('risk') or '-'}")
print("profiles " + " ".join(sag.PROFILES))
print(f"cards {len(sag.SPEC['cards'])}")
for cid in sorted(sag.SPEC["cards"]):
    print(f"card {cid}: {sag.SPEC['cards'][cid]}")
print(f"allowlist {' '.join(sag.SPEC['allow'])}")
print(f"profile approval {cat['profiles'][0]['approval']}")
sag.save("s01.json", {"protocol": cat.get("protocol"), "server": cat.get("server"),
                      "tools": [{k: by_name[n].get(k) for k in ("name", "description", "input_schema", "gated", "risk")}
                                for n in sag.TOOLS],
                      "profiles": list(sag.PROFILES),
                      "cards": sag.SPEC["cards"], "allow": sag.SPEC["allow"],
                      "approval": cat["profiles"][0]["approval"], "backend": h["backend"],
                      "model": h["chat_model"]})
