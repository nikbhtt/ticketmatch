import pytest

from ticketmatch.tickets import clean_text, load_csv


def test_cleaning_drops_greeting_signature_quote_and_identifiers():
    body = ("Hi team,\nApp crashes with ERR-1043 on order #ORD1234567, mail me at a.b@example.com or 9876543210.\n"
            "\nThanks,\nRavi\n\nOn Mon, 1 Dec 2026 Support wrote:\n> We received your ticket about refunds")
    text = clean_text("App crash", body)
    assert "e1043" in text and "refunds" not in text and "ravi" not in text
    assert "example.com" not in text and "9876543210" not in text and "1234567" not in text
    assert not text.startswith("hi")


def test_error_codes_and_orders_are_extracted(mk):
    t = mk("T1", "Error code 1043", "Also saw E2001 on order #ORD7654321 and ord 1234567")
    assert t.error_codes == ["E1043", "E2001"]
    assert t.order_ids == ["1234567", "ORD7654321"]


def test_resolved_needs_status_and_resolution(mk):
    assert mk("a", "s", "b", status="Resolved", resolution="do x").resolved
    assert not mk("b", "s", "b", status="resolved").resolved
    assert not mk("c", "s", "b", status="open", resolution="draft").resolved


def test_load_csv_validates_columns_and_ids(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("id,subject,body\nT1,a,b\n")
    with pytest.raises(ValueError, match="created_at"):
        load_csv(p)
    p.write_text("id,created_at,subject,body\nT1,2026-12-01,a,b\nT1,2026-12-02,c,d\n")
    with pytest.raises(ValueError, match="duplicate ticket id"):
        load_csv(p)
    p.write_text("id,created_at,subject,body\nT2,02/12/2026 10:30,a,b\nT1,2026-12-01T09:00:00,c,d\n")
    assert [t.id for t in load_csv(p)] == ["T1", "T2"]
