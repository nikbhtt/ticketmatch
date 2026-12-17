"""Command line entry point. Exit codes: 0 ok, 2 bad input."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .matcher import Settings, match
from .report import to_csv, to_json, to_text
from .tickets import load_csv


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ticketmatch",
                                 description="Find duplicate support tickets and suggest cited replies.")
    ap.add_argument("tickets", help="CSV with id, created_at, subject, body[, status, resolution, customer]")
    ap.add_argument("--format", choices=["text", "csv", "json"], default="text")
    ap.add_argument("--out", help="write the report to this file")
    ap.add_argument("--duplicate", type=float, default=Settings.duplicate, help="duplicate threshold (0-1)")
    ap.add_argument("--answer", type=float, default=Settings.answer, help="minimum match score to suggest a reply")
    ap.add_argument("--window-days", type=int, default=Settings.window_days)
    ap.add_argument("--version", action="version", version=f"ticketmatch {__version__}")
    args = ap.parse_args(argv)
    for name in ("duplicate", "answer"):
        if not 0 < getattr(args, name) <= 1:
            print(f"ticketmatch: --{name} must be between 0 and 1", file=sys.stderr)
            return 2
    try:
        tickets = load_csv(args.tickets)
    except (OSError, ValueError) as exc:
        print(f"ticketmatch: {exc}", file=sys.stderr)
        return 2
    settings = Settings(duplicate=args.duplicate, answer=args.answer, window_days=args.window_days)
    results, clusters = match(tickets, settings)
    out = {"text": lambda: to_text(results, clusters), "csv": lambda: to_csv(results),
           "json": lambda: to_json(results, clusters)}[args.format]()
    if args.out:
        Path(args.out).write_text(out, encoding="utf-8")
    else:
        sys.stdout.write(out)
    return 0
