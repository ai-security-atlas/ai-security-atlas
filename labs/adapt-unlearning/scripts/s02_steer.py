import labkit
import toy_gen_kit as tg

from experiment import cfg, draw, load, read, score, show, write

labkit.banner()
net = load("base")
before = tg.tensor_sha256(net.model)
clf = load("shape_clf")
# guided_eps(w) predicts (1+w)c - w*u, so w = -(1+eta) equals Eq. 6's u - eta*(c - u).
matched = score(clf, draw(net, w=-(1 + cfg["eta"])))
strong = score(clf, draw(net, w=-cfg["subtract"]))
after = tg.tensor_sha256(net.model)
show("base", {"direct": read("base")["direct"], "matched": matched, "strong": strong})
print("before", before)
print("after ", after)
write("steer", dict(before=before, after=after, matched=matched, strong=strong))
