"""Tests for deterministic QR entry pass generation and verification."""

from pathlib import Path

from generate_passes import (
    DEFAULT_EVENT,
    generate_all_passes,
    load_registrations,
    make_ticket_id,
)
from verify_pass import verify_ticket_id


def test_deterministic_ticket_ids():
    id_first = make_ticket_id("Aarav.Sharma@Example.Test ", DEFAULT_EVENT)
    id_second = make_ticket_id("aarav.sharma@example.test", DEFAULT_EVENT)
    id_other = make_ticket_id("priya.nair@example.test", DEFAULT_EVENT)

    assert id_first == id_second
    assert id_first != id_other
    assert id_first.startswith("TES-2026-")


def test_skips_blanks_and_case_whitespace_duplicates(tmp_path: Path):
    csv_file = tmp_path / "regs.csv"
    csv_file.write_text(
        "\n".join(
            [
                "name,email,year,branch",
                "Sample One,one@example.test,1,CSE",
                "sample one,ONE@example.test ,1,CSE",
                "Sample Two,two@example.test,2,ECE",
                ",,,",
                " , , , ",
                "Missing Email,,3,IT",
            ]
        ),
        encoding="utf-8",
    )

    regs, stats = load_registrations(csv_file, event=DEFAULT_EVENT)
    assert len(regs) == 2
    assert stats.skipped_duplicates == 1
    assert stats.skipped_blank == 2
    assert stats.skipped_incomplete == 1
    assert regs[0].name == "Sample One"
    assert regs[1].name == "Sample Two"


def test_rerun_produces_identical_ids_and_validates(tmp_path: Path):
    csv_file = tmp_path / "regs.csv"
    csv_file.write_text(
        "\n".join(
            [
                "name,email,year,branch",
                "Alice,alice@example.test,1,CSE",
                "Bob With A Very Long Full Name Indeed,bob@example.test,3,AI&DS",
            ]
        ),
        encoding="utf-8",
    )

    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"

    paths1, _, manifest1 = generate_all_passes(
        csv_file, out1, verify_html_path=None
    )
    paths2, _, manifest2 = generate_all_passes(
        csv_file, out2, verify_html_path=None
    )

    assert [p.name for p in paths1] == [p.name for p in paths2]
    assert manifest1["tickets"] == manifest2["tickets"]
    assert len(manifest1["tickets"]) == 2

    valid_id = next(iter(manifest1["tickets"].keys()))
    ok, record = verify_ticket_id(valid_id.lower(), manifest1)
    assert ok is True
    assert record is not None
    assert record["ticket_id"] == valid_id

    bad_ok, bad_record = verify_ticket_id("TES-2026-0000000000", manifest1)
    assert bad_ok is False
    assert bad_record is None


def test_sample_registrations_csv():
    sample_csv = Path(__file__).resolve().parent.parent / "registrations.csv"
    regs, stats = load_registrations(sample_csv, event=DEFAULT_EVENT)

    assert stats.total_rows >= 30
    assert stats.skipped_blank >= 2
    assert stats.skipped_duplicates >= 3
    assert len(regs) == len({r.ticket_id for r in regs})
