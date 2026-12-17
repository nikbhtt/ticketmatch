"""Suggest a reply for an open ticket from the resolutions of similar solved tickets.

Two answerers share one contract: they get the open ticket and the retrieved solved tickets,
and return text plus the ids they cite. Citations are checked against what was retrieved,
so an answer can never point at a ticket the agent can't open.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .tickets import Ticket

_CITE = re.compile(r"\[#([^\]\s]+)\]")


@dataclass
class Suggestion:
    text: str
    citations: list[str]
    confidence: float
    method: str                       # "extractive", "llm" or "none"
    notes: list[str] = field(default_factory=list)


class Answerer(Protocol):
    def answer(self, ticket: Ticket, sources: list[tuple[Ticket, float]]) -> Suggestion: ...


class ExtractiveAnswerer:
    """Reuse the best-matching resolution verbatim, cited. Deterministic and always available."""

    def answer(self, ticket: Ticket, sources: list[tuple[Ticket, float]]) -> Suggestion:
        if not sources:
            return Suggestion("", [], 0.0, "none", ["no similar solved ticket"])
        best, score = sources[0]
        cites = [best.id]
        # a second source that agrees (similar resolution wording) raises confidence
        agree = [t for t, s in sources[1:] if s >= score - 0.15 and _overlap(t.resolution, best.resolution) >= 0.5]
        cites += [t.id for t in agree[:2]]
        conf = min(1.0, score + 0.1 * len(agree))
        text = f"{best.resolution.strip()} [#{best.id}]"
        return Suggestion(text, cites, round(conf, 3), "extractive")


def _overlap(a: str, b: str) -> float:
    wa, wb = set(re.findall(r"[a-z]{3,}", a.lower())), set(re.findall(r"[a-z]{3,}", b.lower()))
    return len(wa & wb) / (min(len(wa), len(wb)) or 1)


PROMPT = """You draft replies for a customer support agent.
Use ONLY the past resolutions below. Cite each one you use as [#ID]. If none applies, reply exactly NONE.
Return JSON: {{"reply": "...", "citations": ["ID", ...]}}

Customer ticket:
{ticket}

Past resolutions:
{sources}
"""


class LLMAnswerer:
    """Ask a language model to write the reply from retrieved resolutions only.

    ``complete`` is any function prompt -> text, so any provider SDK can be plugged in.
    Output that is not valid JSON, cites nothing, or cites a ticket that was not retrieved
    is rejected and the extractive answer is used instead.
    """

    def __init__(self, complete: Callable[[str], str], fallback: Answerer | None = None):
        self.complete = complete
        self.fallback = fallback or ExtractiveAnswerer()

    def build_prompt(self, ticket: Ticket, sources: list[tuple[Ticket, float]]) -> str:
        src = "\n".join(f"[#{t.id}] (similarity {s:.2f}) {t.subject}: {t.resolution.strip()}" for t, s in sources)
        return PROMPT.format(ticket=f"{ticket.subject}\n{ticket.body.strip()[:1500]}", sources=src)

    def answer(self, ticket: Ticket, sources: list[tuple[Ticket, float]]) -> Suggestion:
        if not sources:
            return Suggestion("", [], 0.0, "none", ["no similar solved ticket"])
        allowed = {t.id for t, _ in sources}
        raw = self.complete(self.build_prompt(ticket, sources))
        problem = None
        try:
            data = json.loads(raw)
            reply, cites = str(data["reply"]).strip(), [str(c) for c in data.get("citations", [])]
        except (ValueError, KeyError, TypeError):
            problem = "model output was not the expected JSON"
        else:
            cites = sorted(set(cites) | set(_CITE.findall(reply)))
            if reply.upper() == "NONE":
                return Suggestion("", [], 0.0, "none", ["model found no applicable resolution"])
            if not cites:
                problem = "model reply had no citation"
            elif not set(cites) <= allowed:
                problem = f"model cited tickets that were not retrieved: {sorted(set(cites) - allowed)}"
        if problem:
            fb = self.fallback.answer(ticket, sources)
            fb.notes.append(problem + "; used extractive answer")
            return fb
        scores = {t.id: s for t, s in sources}
        conf = max(scores[c] for c in cites)
        return Suggestion(reply, cites, round(conf, 3), "llm")
