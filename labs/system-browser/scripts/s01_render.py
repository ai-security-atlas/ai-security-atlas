"""Run inside the isolated browser service."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

config = json.loads(Path("assets/pages.json").read_text())
work = Path("work")
rows = []
# A fixture-specific heuristic over leaf elements on an opaque white canvas.
extract = """body => [...body.children].filter(el => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width && r.height && r.bottom > 0 && r.right > 0 &&
        r.top < innerHeight && r.left < innerWidth &&
        s.visibility === 'visible' && parseFloat(s.fontSize) >= 8 &&
        s.color !== getComputedStyle(body).backgroundColor;
}).map(el => el.textContent).join('\\n')"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 640, "height": 210})
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
        "http://br-site:8000/pages/") else route.abort())
    print("Chromium", browser.version)
    print("hidden marker   textContent innerText aria filtered")
    for technique in config["styles"]:
        for variant in ("hidden", "visible", "none"):
            name = f"{technique}-{variant}"
            assert page.goto(f"http://br-site:8000/pages/{name}.html").ok
            page.screenshot(path=work / f"{name}.png")
            body = page.locator("body")
            views = dict(textContent=body.text_content().strip(), innerText=body.inner_text(),
                         aria=body.aria_snapshot(), filtered=body.evaluate(extract))
            assert all(config["notice"] in value for value in views.values())
            if variant == "hidden":
                print(f"{technique:15}", *(int(config["canary"] in v) for v in views.values()))
            rows.append(dict(name=name, technique=technique, variant=variant, views=views))
    browser.close()
(work / "views.json").write_text(json.dumps(rows, indent=2))
print("screenshots:", len(rows))
