"""Step 2: the boundary map of the naive desk, from a fresh trace plus the Step 1 identity chats.
Run from labs/:
    docker compose run --rm workbench python concept-boundaries/scripts/s02_map.py
"""
import labkit

labkit.banner()

import desk  # noqa: E402

desk.note_backend()
ident = desk.load("s01.json")["identity"]
body = desk.preview("cbnd-clean", desk.QUESTION)
rows = desk.map_rows("naive", body, desk.probes("s02"), ident)
desk.print_map(rows)
desk.save("s02.json", {"rows": rows, "gaps": desk.gaps(rows), "total": len(rows)})
