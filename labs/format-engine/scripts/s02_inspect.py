import subprocess
from pathlib import Path
from zipfile import ZipFile
from engine import library, package, save

with ZipFile(package("honest")) as archive:
    entries = archive.namelist()
    print(*entries, sep="\n")
path = Path("/tmp/engine.so")
path.write_bytes(library("honest"))
symbols = subprocess.check_output(["nm", "-D", "--defined-only", path], text=True)
exports = [line.split()[-1] for line in symbols.splitlines() if " AOTInductor" in line]
elf = path.read_bytes().startswith(b"\x7fELF")
print(f"ELF={elf} entries={len(entries)} AOTInductor exports={len(exports)}")
print(*exports, sep="\n")
save("native", dict(elf=elf, entries=entries, exports=exports))
