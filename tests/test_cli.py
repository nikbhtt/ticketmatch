import csv
import io
import json

from ticketmatch.cli import main


def test_example_end_to_end_json(example_csv, tmp_path):
    out = tmp_path / "r.json"
    assert main([str(example_csv), "--format", "json", "--out", str(out)]) == 0
    data = json.loads(out.read_text())
    s = data["summary"]
    assert s == {"open": 19, "duplicates": 7, "with_suggestion": 15, "needs_human": 4, "clusters": 1}
    assert data["clusters"][0]["error_codes"] == ["E1043"] and len(data["clusters"][0]["members"]) == 8
    by_id = {t["id"]: t for t in data["tickets"]}
    for novel in ("T-132", "T-133", "T-134"):
        assert by_id[novel]["suggested_reply"] == ""


def test_csv_output_has_one_row_per_open_ticket(example_csv, capsys):
    main([str(example_csv), "--format", "csv"])
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(rows) == 19 and all(r["citations"] or r["method"] == "none" for r in rows)


def test_bad_input_exits_two(tmp_path, capsys):
    p = tmp_path / "x.csv"
    p.write_text("foo,bar\n1,2\n")
    assert main([str(p)]) == 2
    assert main([str(tmp_path / "missing.csv")]) == 2
    assert main([str(p), "--duplicate", "1.5"]) == 2
