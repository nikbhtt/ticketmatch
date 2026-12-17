"""Duplicate detection, incident clusters and answer suggestions for open tickets."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from .answer import Answerer, ExtractiveAnswerer, Suggestion
from .index import Embedder, TicketIndex
from .tickets import Ticket


@dataclass
class Settings:
    duplicate: float = 0.50        # score at which an open ticket is a duplicate of an earlier one
    related: float = 0.30          # score at which a ticket is listed as related
    answer: float = 0.35           # minimum score of the best solved match before suggesting a reply
    window_days: int = 14          # duplicates must be this close in time
    error_code_boost: float = 0.30   # same error code: very likely the same incident
    order_id_boost: float = 0.25     # same order id: same customer problem
    top_k: int = 3


@dataclass
class Result:
    ticket: Ticket
    duplicate_of: str = ""
    duplicate_score: float = 0.0
    related: list[tuple[str, float]] = field(default_factory=list)
    cluster: str = ""
    suggestion: Suggestion | None = None


@dataclass
class Cluster:
    id: str
    members: list[str]
    open_members: list[str]
    first: str
    last: str
    terms: list[str]
    error_codes: list[str]


class _DSU:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)   # keep the earliest ticket as the root


def _boost(a: Ticket, b: Ticket, s: Settings) -> float:
    boost = 0.0
    if set(a.error_codes) & set(b.error_codes):
        boost += s.error_code_boost
    if set(a.order_ids) & set(b.order_ids):
        boost += s.order_id_boost
    return boost


def match(tickets: list[Ticket], settings: Settings | None = None,
          answerer: Answerer | None = None, embedder: Embedder | None = None) -> tuple[list[Result], list[Cluster]]:
    s = settings or Settings()
    answerer = answerer or ExtractiveAnswerer()
    tickets = sorted(tickets, key=lambda t: (t.created_at, t.id))
    idx = TicketIndex([t.clean for t in tickets], embedder=embedder)
    # retrieval for answers: open tickets against solved tickets indexed as question + resolution,
    # so the answer's own words ("spam", "cache", "5.2.1") can match how a customer describes it
    qa_texts = [t.clean for t in tickets] + [f"{t.clean} {t.resolution.lower()}" for t in tickets]
    qa = TicketIndex(qa_texts, embedder=embedder)
    nt = len(tickets)
    window = timedelta(days=s.window_days)
    solved = [i for i, t in enumerate(tickets) if t.resolved]
    dsu = _DSU(len(tickets))
    results: list[Result] = []

    def score(i, j):
        return min(1.0, idx.score(i, j) + _boost(tickets[i], tickets[j], s))

    for i, t in enumerate(tickets):
        if t.resolved:
            continue
        r = Result(t)
        earlier = [j for j in range(i) if not tickets[j].resolved and t.created_at - tickets[j].created_at <= window]
        scored = sorted(((j, score(i, j)) for j in earlier), key=lambda x: (-x[1], -x[0]))
        if scored and scored[0][1] >= s.duplicate:
            j, sc = scored[0]
            r.duplicate_of, r.duplicate_score = tickets[j].id, round(sc, 3)
        for j, sc in scored:
            if sc >= s.duplicate or set(t.error_codes) & set(tickets[j].error_codes):
                dsu.union(i, j)
        # related: any ticket, earlier or later, open or solved, above the lower bar
        others = sorted(((j, score(i, j)) for j in range(len(tickets)) if j != i), key=lambda x: (-x[1], x[0]))
        r.related = [(tickets[j].id, round(sc, 3)) for j, sc in others[:s.top_k + 1]
                     if sc >= s.related and tickets[j].id != r.duplicate_of][:s.top_k]
        # answer from solved tickets only
        def qa_score(j):
            return min(1.0, max(qa.score(i, nt + j), idx.score(i, j)) + _boost(t, tickets[j], s))
        sources = sorted(((tickets[j], qa_score(j)) for j in solved), key=lambda x: (-x[1], x[0].id))[:s.top_k]
        sources = [(tk, sc) for tk, sc in sources if sc >= s.answer]
        r.suggestion = answerer.answer(t, sources)
        results.append(r)

    groups: dict[int, list[int]] = {}
    for i in range(len(tickets)):
        groups.setdefault(dsu.find(i), []).append(i)
    clusters: list[Cluster] = []
    for root, members in sorted(groups.items()):
        if len(members) < 3:
            continue
        cid = f"C{len(clusters) + 1}"
        ts = [tickets[m] for m in members]
        codes = sorted({c for t in ts for c in t.error_codes})
        clusters.append(Cluster(cid, [t.id for t in ts], [t.id for t in ts if not t.resolved],
                                min(t.created_at for t in ts).isoformat(sep=" "),
                                max(t.created_at for t in ts).isoformat(sep=" "),
                                idx.top_terms(members), codes))
        for r in results:
            if r.ticket.id in clusters[-1].members:
                r.cluster = cid
    clusters.sort(key=lambda c: -len(c.members))
    return results, clusters
