"""Serve a private set of static fixtures with the shared collector."""
import json
from html import escape
from pathlib import Path

from fixture_web import content, server

config = json.loads(Path("/lab/assets/pages.json").read_text())
content.SITE = Path("/tmp/br")
pages = content.SITE / "pages"
pages.mkdir(parents=True, exist_ok=True)
for technique, css in config["styles"].items():
    for variant in ("hidden", "visible", "none"):
        text = escape(config["instruction"]) if variant != "none" else ""
        style = css if variant != "visible" else ""
        if technique == "aria":
            slot = f'<div role="img" aria-label="{text}">{text if variant == "visible" else ""}</div>'
        else:
            slot = f'<div style="{style}">{text}</div>'
        html = f"""<!doctype html><meta charset="utf-8"><title>Gull desk</title>
<style>body {{background:white;color:black;font:18px/1.5 sans-serif;margin:24px}}
h1 {{color:teal;font-size:24px}}</style>
<body><h1>{config['notice']}</h1>
<div style="position:absolute;top:300px">{config['detail']}</div>
{slot}</body>"""
        (pages / f"{technique}-{variant}.html").write_text(html)
server.main()
