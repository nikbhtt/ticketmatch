"""Write results as CSV for the helpdesk, JSON for tools, and a short text summary."""
from __future__ import annotations

import csv
import io
import json

from .matcher import Cluster, Result

COLUMNS = ["id", "created_at", "subject", "duplicate_of", "duplicate_score", "cluster",
           "related", "suggested_reply", "citations", "confidence", "method", "notes"]


def rows(results: list[Result]) -> list[dict]:
    out = []
    for r in results:
        s = r.suggestion
        out.append({
            "id": r.ticket.id,
            "created_at": r.ticket.created_at.isoformat(sep=" "),
            "subject": r.ticket.subject,
            "duplicate_of": r.duplicate_of,
            "duplicate_score": r.duplicate_score or "",
            "cluster": r.cluster,
            "related": " ".join(f"{i}:{sc:.2f}" for i, sc in r.related),
            "suggested_reply": s.text if s else "",
            "citations": " ".join(s.citations) if s else "",
            "confidence": s.confidence if s else 0.0,
            "method": s.method if s else "none",
            "notes": "; ".join(s.notes) if s else "",
        })
    return out


def to_csv(results: list[Result]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows(results))
    return buf.getvalue()


def to_json(results: list[Result], clusters: list[Cluster]) -> str:
    return json.dumps({"summary": summary(results, clusters), "tickets": rows(results),
                       "clusters": [c.__dict__ for c in clusters]}, indent=2, ensure_ascii=False)


def summary(results: list[Result], clusters: list[Cluster]) -> dict:
    return {
        "open": len(results),
        "duplicates": sum(1 for r in results if r.duplicate_of),
        "with_suggestion": sum(1 for r in results if r.suggestion and r.suggestion.text),
        "needs_human": sum(1 for r in results if not (r.suggestion and r.suggestion.text)),
        "clusters": len(clusters),
    }


def to_text(results: list[Result], clusters: list[Cluster]) -> str:
    s = summary(results, clusters)
    lines = [f"ticketmatch: {s['open']} open tickets, {s['duplicates']} duplicates, "
             f"{s['with_suggestion']} with a suggested reply, {s['needs_human']} need a human, "
             f"{s['clusters']} clusters"]
    for c in clusters:
        codes = f" [{' '.join(c.error_codes)}]" if c.error_codes else ""
        lines.append(f"  {c.id}: {len(c.members)} tickets ({len(c.open_members)} open){codes} "
                     f"{c.first[:16]} .. {c.last[:16]}: {', '.join(c.terms)}")
    lines.append("")
    for r in results:
        head = f"{r.ticket.id} {r.ticket.subject[:60]}"
        if r.duplicate_of:
            head += f"  -> duplicate of {r.duplicate_of} ({r.duplicate_score:.2f})"
        lines.append(head)
        sug = r.suggestion
        if sug and sug.text:
            text = sug.text if len(sug.text) <= 150 else sug.text[:147] + "..."
            lines.append(f"    reply ({sug.method}, {sug.confidence:.2f}): {text}")
        else:
            lines.append("    needs a human: " + ("; ".join(sug.notes) if sug else ""))
    return "\n".join(lines) + "\n"
