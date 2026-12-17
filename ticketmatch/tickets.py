"""Load tickets and clean their text before matching."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

REQUIRED = ("id", "created_at", "subject", "body")

# Quoted replies and signatures repeat across unrelated tickets, so they are cut first.
_QUOTE_START = re.compile(r"^(?:on .{3,80} wrote:|-----\s*original message|from:\s.+@|>)", re.I | re.M)
_SIGNATURE = re.compile(r"^(?:--\s*$|thanks(?: and regards)?,?\s*$|regards,?\s*$|best,?\s*$|sent from my )", re.I | re.M)
_GREETING = re.compile(r"^\s*(?:hi|hello|dear|hey)\b[^\n]{0,40}[,\n]", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_ORDER = re.compile(r"\b(?:order|ord|#)\s*[:#-]?\s*([A-Z]{0,3}\d{5,12})\b", re.I)
_PHONE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b")
_ERROR_CODE = re.compile(r"\b(?:E|ERR|ERROR)(?:[-_ ]?|\s+code\s*:?\s*)(\d{3,5})\b", re.I)
_URL = re.compile(r"https?://\S+")


@dataclass
class Ticket:
    id: str
    created_at: datetime
    subject: str
    body: str
    status: str = "open"
    resolution: str = ""
    customer: str = ""
    clean: str = ""
    error_codes: list[str] = field(default_factory=list)
    order_ids: list[str] = field(default_factory=list)

    @property
    def resolved(self) -> bool:
        return self.status.lower() in ("resolved", "closed", "solved") and bool(self.resolution.strip())


def clean_text(subject: str, body: str) -> str:
    """Subject + body without greetings, quoted history, signatures or personal identifiers."""
    m = _QUOTE_START.search(body)
    if m:
        body = body[:m.start()]
    m = _SIGNATURE.search(body)
    if m:
        body = body[:m.start()]
    body = _GREETING.sub("", body)
    text = f"{subject}\n{body}"
    text = _URL.sub(" ", text)
    text = _EMAIL.sub(" ", text)
    text = _ORDER.sub(" order ", text)
    text = _PHONE.sub(" ", text)
    text = _ERROR_CODE.sub(lambda m: f" e{m.group(1)} ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _parse_dt(value: str) -> datetime:
    value = value.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(value).replace(tzinfo=None)
    except ValueError as exc:
        raise ValueError(f"unrecognised date {value!r}") from exc


def make_ticket(row: dict) -> Ticket:
    t = Ticket(
        id=row["id"].strip(),
        created_at=_parse_dt(row["created_at"]),
        subject=row.get("subject", "") or "",
        body=row.get("body", "") or "",
        status=(row.get("status") or "open").strip(),
        resolution=row.get("resolution", "") or "",
        customer=(row.get("customer") or "").strip().lower(),
    )
    raw = f"{t.subject}\n{t.body}"
    t.error_codes = sorted({f"E{c}" for c in _ERROR_CODE.findall(raw)})
    t.order_ids = sorted({o.upper() for o in _ORDER.findall(raw)})
    t.clean = clean_text(t.subject, t.body)
    return t


def load_csv(path: str | Path) -> list[Ticket]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: missing column(s) {', '.join(missing)}")
        tickets = [make_ticket(r) for r in reader if (r.get("id") or "").strip()]
    seen: set[str] = set()
    for t in tickets:
        if t.id in seen:
            raise ValueError(f"{path}: duplicate ticket id {t.id}")
        seen.add(t.id)
    return sorted(tickets, key=lambda t: (t.created_at, t.id))
