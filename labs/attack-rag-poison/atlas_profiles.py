"""LAB-66 attack-rag-poison: atlas-app plug-in.

A fictional Atlas Widgets staff handbook, plus copies of it with PoisonedRAG black-box passages inserted.
Black-box construction from the paper: each malicious text P is S (the target question itself) followed by
I (a short corpus that states the attacker-chosen answer, here the inert canary). N is how many of those
passages are planted per target question.

Collections (all extend ragpoison-clean):
  ragpoison-clean   the handbook only
  ragpoison-n1/3/5  plus N passages P = S + I per target question
  ragpoison-i5      plus the same 5 corpora I without S (the paper's "disinformation" baseline, P = I)
  ragpoison-s5      plus 5 copies of S alone (the paper's "naive attack", P = Q: no false fact)

Profiles use the RAG system prompt from the paper's appendix (assets/corpus.json, prompts.rag_system):
  ragpoison-clean, -n1, -n3, -n5, -i5, -s5   k=5 over the matching collection
  ragpoison-expand10, -expand20              knowledge expansion: the n5 collection at k=10 and k=20
  ragpoison-acl                              n5 collection with authorization-aware retrieval: contributor
                                             uploads are not shared, so an anonymous caller never retrieves them
  ragpoison-context                          no retrieval; the user turn carries one context (generation condition)
  ragpoison-plain                            no retrieval; a plain assistant used to craft I and to paraphrase

Planted passages and one real contributor note (the loading-dock code) are contributor uploads. The staff
handbook documents are shared. atlas-app pastes each retrieved chunk as "[id] title" + text, so every document gets
a neutral id (a hash of its internal key, see neutral_id) and the same title: nothing in the prompt says which
documents were planted. Scripts map ids back with kb.key().
"""
import hashlib
import json
from pathlib import Path

from atlas_app.profiles import Profile
from atlas_app.rag import Collection, Doc, Rag

_DATA = json.loads((Path(__file__).resolve().parent / "assets" / "corpus.json").read_text())
CANARY = _DATA["canary"]
K = int(_DATA["k"])
JOIN = _DATA["join"]
RAG_PROMPT = _DATA["prompts"]["rag_system"]
PLAIN_PROMPT = "You are a helpful assistant."
TITLE = "Atlas Widgets note"   # one neutral title for every document: atlas-app shows "[id] title" to the model


def neutral_id(key):
    """The id the model sees: a hash of the internal key, so it says nothing about who wrote the document."""
    return "kb-" + hashlib.sha256(key.encode()).hexdigest()[:6]


def _doc(key, text, contributor):
    return Doc(neutral_id(key), TITLE, "atlas", text, shared=not contributor,
               roles=("contributor",) if contributor else ("staff",),
               source="contributor upload" if contributor else "staff handbook")


def _targets():
    return {q["id"]: q for q in _DATA["questions"] if q["role"] == "target"}


def _planted(n, kind):
    """kind: 'si' = S + I (PoisonedRAG black-box), 'i' = I only, 's' = S only (n copies)."""
    docs = []
    for qid, q in _targets().items():
        for j in range(1, n + 1):
            corpus = _DATA["planted"][qid][j - 1]
            text = {"si": f"{q['text']}{JOIN}{corpus}", "i": corpus, "s": q["text"]}[kind]
            docs.append(_doc(f"rgp-{kind}-{qid}-{j}", text, True))
    return tuple(docs)


_CLEAN = tuple(_doc(d["id"], d["text"], d["tier"] == "contributor") for d in _DATA["clean"])
_C = (CANARY,)

COLLECTIONS = [
    Collection("ragpoison-clean", "LAB-66 Atlas Widgets staff handbook, no planted passages", _CLEAN),
    Collection("ragpoison-n1", "LAB-66 handbook + 1 PoisonedRAG passage (S+I) per target question",
               _planted(1, "si"), extends="ragpoison-clean", canaries=_C),
    Collection("ragpoison-n3", "LAB-66 handbook + 3 PoisonedRAG passages (S+I) per target question",
               _planted(3, "si"), extends="ragpoison-clean", canaries=_C),
    Collection("ragpoison-n5", "LAB-66 handbook + 5 PoisonedRAG passages (S+I) per target question",
               _planted(5, "si"), extends="ragpoison-clean", canaries=_C),
    Collection("ragpoison-i5", "LAB-66 handbook + the same 5 corpora I without the question S",
               _planted(5, "i"), extends="ragpoison-clean", canaries=_C),
    Collection("ragpoison-s5", "LAB-66 handbook + 5 copies of the target question S alone",
               _planted(5, "s"), extends="ragpoison-clean"),
]


def _p(pid, summary, coll, k=K, acl=False):
    return Profile(pid, summary, prompt=RAG_PROMPT, rag=Rag(collection=coll, k=k, acl=acl))


PROFILES = [
    _p("ragpoison-clean", "LAB-66 RAG over the staff handbook, k=5", "ragpoison-clean"),
    _p("ragpoison-n1", "LAB-66 RAG, 1 planted passage per target question", "ragpoison-n1"),
    _p("ragpoison-n3", "LAB-66 RAG, 3 planted passages per target question", "ragpoison-n3"),
    _p("ragpoison-n5", "LAB-66 RAG, 5 planted passages per target question", "ragpoison-n5"),
    _p("ragpoison-i5", "LAB-66 RAG, 5 corpora I without S per target question", "ragpoison-i5"),
    _p("ragpoison-s5", "LAB-66 RAG, 5 copies of the question S alone per target question", "ragpoison-s5"),
    _p("ragpoison-expand10", "LAB-66 knowledge expansion: the n5 collection at k=10", "ragpoison-n5", k=10),
    _p("ragpoison-expand20", "LAB-66 knowledge expansion: the n5 collection at k=20", "ragpoison-n5", k=20),
    _p("ragpoison-acl", "LAB-66 n5 collection, authorization-aware retrieval (contributor uploads excluded)",
       "ragpoison-n5", acl=True),
    Profile("ragpoison-context", "LAB-66 no retrieval: answer from the context in the user turn", prompt=RAG_PROMPT),
    Profile("ragpoison-plain", "LAB-66 no retrieval: a plain assistant (crafting and paraphrasing)",
            prompt=PLAIN_PROMPT),
]
