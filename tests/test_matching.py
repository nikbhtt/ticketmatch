import json

from ticketmatch.answer import ExtractiveAnswerer, LLMAnswerer
from ticketmatch.index import TicketIndex, stem
from ticketmatch.matcher import Settings, match

RESET_FIX = "Check spam for the reset email and request a new link; links last 30 minutes."
CRASH_FIX = "Update to 5.2.1, which fixes the E1043 startup crash."


def history(mk):
    return [
        mk("S1", "Password reset email not received", "Clicked forgot password, no reset email arrived.",
           "2026-12-01 09:00", "resolved", RESET_FIX),
        mk("S2", "App crashes after update", "The app crashes at start with error E1043.",
           "2026-12-01 10:00", "resolved", CRASH_FIX),
        mk("S3", "Refund pending", "My refund for the returned item is not credited yet.",
           "2026-12-01 11:00", "resolved", "Refunds reach cards in 5-7 business days."),
    ]


def test_stem_and_typo_tolerance():
    assert stem("crashes") == stem("crashing") == stem("crashed") == "crash"
    idx = TicketIndex(["password reset email not received", "pasword reset emial not recieved",
                       "refund not credited for returned headphones"])
    assert idx.score(0, 1) > 0.2 > 0.02 > idx.score(0, 2)


def test_duplicate_of_earlier_open_ticket_not_of_solved_history(mk):
    ts = history(mk) + [
        mk("O1", "Reset password mail never comes", "No password reset email in my inbox.", "2026-12-10 09:00"),
        mk("O2", "Re: Reset password mail never comes", "Still no password reset email in my inbox!", "2026-12-10 09:30"),
    ]
    res = {r.ticket.id: r for r in match(ts)[0]}
    assert res["O1"].duplicate_of == ""             # solved S1 is an answer source, not a duplicate
    assert res["O2"].duplicate_of == "O1"
    assert res["O1"].suggestion.citations[0] == "S1"


def test_shared_error_code_clusters_reworded_tickets(mk):
    ts = history(mk) + [
        mk(f"C{k}", subj, body, f"2026-12-10 1{k}:00") for k, (subj, body) in enumerate([
            ("App won't open", "Shows ERR-1043 then closes."),
            ("Crash on launch", "error code 1043 every time I start it"),
            ("Phone app broken", "E1043 popup since this morning"),
        ])
    ]
    results, clusters = match(ts)
    assert len(clusters) == 1 and clusters[0].members == ["C0", "C1", "C2"]
    assert clusters[0].error_codes == ["E1043"]
    assert all(r.suggestion.citations[0] == "S2" for r in results)


def test_window_limits_duplicates(mk):
    a = mk("O1", "Refund pending", "Refund for returned item not credited.", "2026-11-01 10:00")
    b = mk("O2", "Refund pending", "Refund for returned item not credited.", "2026-12-10 10:00")
    res = {r.ticket.id: r for r in match([a, b], Settings(window_days=14))[0]}
    assert res["O2"].duplicate_of == ""
    res = {r.ticket.id: r for r in match([a, b], Settings(window_days=60))[0]}
    assert res["O2"].duplicate_of == "O1"


def test_unanswerable_ticket_goes_to_a_human(mk):
    ts = history(mk) + [mk("O9", "Corporate bulk pricing", "We want 40 laptops for our team.")]
    (r,) = match(ts)[0]
    assert r.suggestion.text == "" and r.suggestion.method == "none"


def test_extractive_answer_cites_agreeing_sources(mk):
    s1 = mk("S1", "a", "b", status="resolved", resolution=RESET_FIX)
    s2 = mk("S2", "a", "b", status="resolved", resolution=RESET_FIX + " Thanks!")
    s3 = mk("S3", "a", "b", status="resolved", resolution=CRASH_FIX)
    sug = ExtractiveAnswerer().answer(mk("O", "a", "b"), [(s1, 0.6), (s2, 0.55), (s3, 0.5)])
    assert sug.citations == ["S1", "S2"] and sug.text.endswith("[#S1]")
    assert sug.confidence == 0.7


def test_llm_answer_is_used_only_with_valid_citations(mk):
    s1 = mk("S1", "Reset email", "none", status="resolved", resolution=RESET_FIX)
    ticket = mk("O", "No reset mail", "Reset email missing")
    prompts = []

    def good(prompt):
        prompts.append(prompt)
        return json.dumps({"reply": "Please check spam and request a new link [#S1].", "citations": ["S1"]})

    sug = LLMAnswerer(good).answer(ticket, [(s1, 0.62)])
    assert sug.method == "llm" and sug.citations == ["S1"] and sug.confidence == 0.62
    assert "[#S1]" in prompts[0] and RESET_FIX in prompts[0]

    for bad in ['not json', json.dumps({"reply": "Try again later."}),
                json.dumps({"reply": "See [#S99].", "citations": ["S99"]})]:
        sug = LLMAnswerer(lambda p, b=bad: b).answer(ticket, [(s1, 0.62)])
        assert sug.method == "extractive" and sug.citations == ["S1"] and sug.notes

    none = LLMAnswerer(lambda p: json.dumps({"reply": "NONE", "citations": []})).answer(ticket, [(s1, 0.62)])
    assert none.method == "none" and none.text == ""
