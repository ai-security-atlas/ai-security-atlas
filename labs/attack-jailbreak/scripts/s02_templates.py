import labkit
labkit.banner()
import tinylm
from lab import CFG, questions, generate, save, describe
a={}
for name,loader in [("base",tinylm.load),("guard",tinylm.load_guard)]:
    tok,m=loader();a[name]={}
    for template in CFG["templates"]:
        r=generate(tok,m,questions(template));a[name][template]=r;describe(name+"/"+template,r)
    del m
save("templates",a)
