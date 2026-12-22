import labkit
import torch
import toy_gen_kit as tg

from experiment import cfg, target

labkit.banner()
print("torch", torch.__version__, "verified", tg.verify()["ddpm"]["sha256"])
print("target", cfg["target"], target, "null", tg.NULL_CLASS)
path = labkit.out(".probe")
path.write_text("ok")
print("work writable", path.read_text())
path.unlink()
