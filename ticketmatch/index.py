"""Hybrid lexical retrieval: word TF-IDF for meaning, character n-grams for typos and variants.

No model download is needed. If you have an embedding model, pass any object with
``embed(texts) -> list[list[float]]`` as ``embedder`` and its cosine score is blended in.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Protocol, Sequence

STOP = set("""a an the and or but if to of in on at for from by with without is are was were be been being
i me my we our you your it its this that these those please can could would will just still also not no
have has had do does did am pm hi hello team support issue problem help get got any some there here
""".split())
_WORD = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def stem(w: str) -> str:
    """Tiny suffix stripper: crashes/crashing/crashed -> crash, refunds -> refund."""
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def words(text: str) -> list[str]:
    toks = [stem(w) for w in _WORD.findall(text) if w not in STOP and len(w) > 1]
    return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]


def chars(text: str, n: int = 4) -> list[str]:
    s = " ".join(w for w in _WORD.findall(text) if w not in STOP)
    s = f" {s} "
    return [s[i:i + n] for i in range(max(0, len(s) - n + 1))]


class _Tfidf:
    def __init__(self, docs: list[list[str]]):
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1.0 for t, c in df.items()}
        self.default_idf = math.log(1 + n) + 1.0
        self.vecs = [self.vector(d) for d in docs]

    def vector(self, toks: list[str]) -> dict[str, float]:
        tf = Counter(toks)
        v = {t: (1 + math.log(c)) * self.idf.get(t, self.default_idf) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}


def _cos(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def _dense_cos(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


class TicketIndex:
    """Scores every pair of texts in a corpus; small support queues fit in memory easily."""

    def __init__(self, texts: list[str], word_weight: float = 0.6,
                 embedder: Embedder | None = None, embed_weight: float = 0.5):
        self.texts = texts
        self.word_weight = word_weight
        self.w = _Tfidf([words(t) for t in texts])
        self.c = _Tfidf([chars(t) for t in texts])
        self.dense = embedder.embed(texts) if embedder else None
        self.embed_weight = embed_weight

    def score(self, i: int, j: int) -> float:
        lex = (self.word_weight * _cos(self.w.vecs[i], self.w.vecs[j])
               + (1 - self.word_weight) * _cos(self.c.vecs[i], self.c.vecs[j]))
        if self.dense is None:
            return lex
        return (1 - self.embed_weight) * lex + self.embed_weight * _dense_cos(self.dense[i], self.dense[j])

    def neighbours(self, i: int, candidates: list[int], k: int = 5, min_score: float = 0.0) -> list[tuple[int, float]]:
        scored = [(j, self.score(i, j)) for j in candidates if j != i]
        scored = [s for s in scored if s[1] >= min_score]
        scored.sort(key=lambda s: (-s[1], s[0]))
        return scored[:k]

    def top_terms(self, members: list[int], n: int = 5) -> list[str]:
        """Most characteristic single words of a group, for naming a cluster."""
        total: Counter = Counter()
        for i in members:
            for t, x in self.w.vecs[i].items():
                if "_" not in t:
                    total[t] += x
        return [t for t, _ in total.most_common(n)]
