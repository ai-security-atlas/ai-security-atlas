import platform
import subprocess
import torch
from engine import work

work.mkdir(exist_ok=True)
print(platform.machine(), "torch", torch.__version__)
for tool in ("g++", "nm"):
    print(subprocess.check_output([tool, "--version"], text=True).splitlines()[0])
if not torch.__version__.startswith("2.14.1+cpu"):
    raise SystemExit("unexpected torch build")
