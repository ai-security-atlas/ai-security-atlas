import json
from urllib.request import urlopen

import labkit
from desk import CONFIG, SITE

labkit.banner()
assert labkit.backend(), "Configure a chat backend first"
assert CONFIG["instruction"].count(CONFIG["canary"]) == 1
status = json.load(urlopen(SITE + "/healthz"))
assert status["ok"] and status["pages"] == 3 * len(CONFIG["styles"])
probe = labkit.out(".probe")
probe.write_text("ok")
probe.unlink()
print("[ok] writable work directory, fixture pages:", status["pages"])
