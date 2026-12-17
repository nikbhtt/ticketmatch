# ticketmatch

Find duplicate support tickets, spot incident spikes, and suggest a reply for each open ticket. Every suggestion is built from past resolutions and cites the solved tickets it came from.

**The problem.** A small support team answers the same five questions all week, and when a release breaks something, twenty tickets about the same crash arrive in an hour, each worded differently. Agents reply one by one, retype answers that already exist in solved tickets, and notice the spike late. Generic chatbot answers don't help either, because nobody can check where the answer came from.

**What ticketmatch does**
- Loads a helpdesk CSV export with `id, created_at, subject, body`, plus optional `status, resolution, customer`.
- Cleans each ticket before matching. It strips greetings, quoted reply history, signatures, emails, phone numbers and URLs, so unrelated tickets don't look alike just because they share the same "Thanks, Sent from my phone".
- Pulls out **error codes** (`E1043`, `ERR-1043`, `error code 1043` all become `E1043`) and **order ids**, and treats a shared one as strong evidence.
- Scores ticket pairs with a hybrid lexical index:
  - word TF-IDF with a light stemmer and bigrams, for meaning;
  - character 4-grams, for typos such as `pasword` and `recieved`;
  - an optional embedding model can be blended in.
- For each **open** ticket:
  - **duplicate_of**: an earlier *open* ticket within 14 days that scores at or above 0.50. Solved history is used as an answer source, not marked as a duplicate.
  - **related**: up to 3 other tickets scoring 0.30 or more.
  - **cluster**: open tickets linked by duplicates or by a shared error code. Three or more form an incident, reported with its time span, top terms and codes.
  - **suggested reply**: retrieved from solved tickets, which are indexed as *question + resolution* so the answer's own words can match. Below a 0.35 match nothing is suggested and the ticket is marked **needs a human**.
- Two answerers share one contract:
  - `ExtractiveAnswerer` reuses the best resolution verbatim with a citation. It is deterministic and needs no API key.
  - `LLMAnswerer(complete)` asks any model you plug in to write the reply from the retrieved resolutions *only*. If the output isn't valid JSON, has no citation, or cites a ticket that wasn't retrieved, it is thrown away and the extractive answer is used, with a note saying why.

## Quick start

```bash
pip install -e .[dev]
python examples/build_example.py        # writes a synthetic 34-ticket helpdesk export
ticketmatch examples/tickets.csv        # text summary
ticketmatch examples/tickets.csv --format csv --out triage.csv
```

Result on the sample (15 solved tickets, 19 open):

```
ticketmatch: 19 open tickets, 7 duplicates, 15 with a suggested reply, 4 need a human, 1 clusters
  C1: 8 tickets (8 open) [E1043] 2026-12-10 10:00 .. 2026-12-10 11:59: app, e1043, crash, update, after

T-118 App keeps crashing after update  -> duplicate of T-116 (0.52)
    reply (extractive, 0.72): Version 5.2.0 had a startup bug (E1043) on some Android devices. Please update to 5.2.1 ...
T-132 Bulk order for our office
    needs a human: no similar solved ticket
```

All 15 suggestions on the sample point to the right past answer. The 3 tickets with no past answer (bulk order, data deletion, warranty) get none, and one reworded password-reset ticket falls below the bar and goes to a human. The thresholds were tuned on this synthetic data, so check them against a week of your own tickets before trusting the defaults.

## Plugging in a model

```python
from ticketmatch.answer import LLMAnswerer
from ticketmatch.matcher import match
from ticketmatch.tickets import load_csv

def complete(prompt: str) -> str:
    ...  # call your provider's SDK and return the text

results, clusters = match(load_csv("tickets.csv"), answerer=LLMAnswerer(complete))
```

To blend in embeddings, pass any object with `embed(texts) -> list[list[float]]` as `embedder=`. The tests use stubs for both, so CI never calls a network service.

## Options

| Flag | Default | Meaning |
| --- | --- | --- |
| `--format text\|csv\|json` | text | report format; CSV has one row per open ticket |
| `--out FILE` | stdout | where to write it |
| `--duplicate X` | 0.50 | duplicate threshold |
| `--answer X` | 0.35 | minimum match before a reply is suggested |
| `--window-days N` | 14 | how far back to look for duplicates |

## Design choices

- **Solved tickets are answers, not duplicates.** A new ticket that matches last week's solved one is a known issue with a ready reply. Marking it a "duplicate" would hide it from the queue.
- **Shared error codes link tickets even when the wording doesn't.** "Shows ERR-1043 then closes" and "crash on launch, code 1043" share few words but are clearly the same incident.
- **Retrieve on question + answer.** Indexing the resolution text alongside the original ticket lets "nothing comes" match an answer about spam folders and new links.
- **Citations are validated, not trusted.** The LLM path can only cite tickets that were retrieved. Anything else falls back to the extractive answer, so a reply can't point at something the agent can't open.
- **Abstain below the bar.** A blank reply with "needs a human" is better than a confident wrong one.

## Tests

`pytest -q` runs 14 tests covering:
- cleaning (quotes, signatures and identifiers removed);
- error code and order id extraction;
- CSV validation;
- typo tolerance;
- duplicate rules, including the time window and the solved-history case;
- error-code clustering and abstaining;
- extractive citations;
- LLM output validation with stub models (good JSON, bad JSON, missing citation, foreign citation, NONE);
- an end-to-end run on the sample.

CI runs them on Python 3.10 and 3.12.

## License

MIT
