"""Saving a test run and starting fresh."""

import json
import sqlite3

import pytest

from bw import archive, db, sample


@pytest.fixture(autouse=True)
def testing_dir(tmp_path, monkeypatch):
    """Keep every test's sessions in its own folder, never the real testing/."""
    monkeypatch.setattr(archive, "DIR", tmp_path / "testing")
    monkeypatch.setenv("BUDGETWISE_DEVLOG", "1")
    monkeypatch.setenv("BUDGETWISE_DEVLOG_FILE", str(tmp_path / "dev.jsonl"))
    return tmp_path / "testing"


TURNS = [
    # written by the AI, first try accepted
    {
        "kind": "chat",
        "source": "ai",
        "seconds": 2.0,
        "model_calls": [{"agent": "Advisor", "accepted": True}],
    },
    # no model call at all: code answered it
    {"kind": "chat", "source": "calculated", "seconds": 0.1, "model_calls": []},
    # turned down once for a made-up amount, then accepted
    {
        "kind": "chat",
        "source": "ai",
        "seconds": 4.0,
        "model_calls": [
            {"agent": "Advisor", "rejected": "amounts not in the facts: $42.00"},
            {"agent": "Advisor", "accepted": True},
        ],
    },
    # stopped before any model call
    {"kind": "chat", "source": "guardrail", "seconds": 0.0},
    # turned down and never fixed, so the calculated text was shown
    {
        "kind": "daily",
        "source": "calculated",
        "seconds": 6.0,
        "model_calls": [
            {"agent": "Coach", "rejected": "amounts not in the facts: $5.00"}
        ],
    },
    # the model errored
    {
        "kind": "chat",
        "source": "failed",
        "seconds": 40.0,
        "model_calls": [{"agent": "Advisor", "error": "TimeoutError: "}],
    },
]


def write_log(path, rows=TURNS):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ reading the log
def test_read_log_skips_a_damaged_line(tmp_path):
    f = tmp_path / "dev.jsonl"
    f.write_text(
        '{"kind": "chat"}\nnot json at all\n\n{"kind": "daily"}\n', encoding="utf-8"
    )
    assert [r["kind"] for r in archive.read_log(f)] == ["chat", "daily"]


def test_read_log_of_a_missing_file_is_empty(tmp_path):
    assert archive.read_log(tmp_path / "nothing.jsonl") == []


def test_ai_stats_counts_every_outcome():
    a = archive.ai_stats(TURNS)
    assert a["turns"] == 6
    assert a["by_kind"] == {"chat": 5, "daily": 1}
    assert a["answered_by_ai"] == 2
    assert a["fell_back"] == 2
    assert a["blocked"] == 1
    assert a["failed"] == 1


def test_ai_stats_counts_the_grounding_check():
    a = archive.ai_stats(TURNS)
    assert a["calls"] == 5
    assert a["rejected"] == 2  # one fixed on the retry, one not
    assert a["fixed_on_retry"] == 1
    assert a["gave_up"] == 1
    assert a["call_errors"] == 1


def test_ai_stats_reports_the_slowest_turn():
    a = archive.ai_stats(TURNS)
    assert a["seconds_worst"] == 40.0
    assert a["seconds_usual"] == 4.0  # the middle turn, not the average


def test_ai_stats_of_nothing():
    a = archive.ai_stats([])
    assert a["turns"] == 0 and a["seconds_worst"] is None


# ------------------------------------------------------------------ the summary
def test_summary_reads_the_goal_and_the_counts(tmp_path):
    write_log(tmp_path / "dev.jsonl")
    sample.load()
    s = archive.summarize("panel test 1")
    assert s["note"] == "panel test 1"
    assert s["goal"]["name"] and s["goal"]["target"] > 0
    assert s["data"]["counts"]["spending"] > 0
    assert s["data"]["first_entry"] <= s["data"]["last_entry"]
    assert s["ai"]["turns"] == 6


def test_an_empty_app_is_empty():
    assert archive.is_empty(archive.summarize())


def test_an_app_with_a_goal_is_not_empty():
    sample.load()
    assert not archive.is_empty(archive.summarize())


# ------------------------------------------------------------------ saving a run
def test_snapshot_keeps_the_files_and_clears_the_app(testing_dir, tmp_path):
    write_log(tmp_path / "dev.jsonl")
    sample.load()
    rows_before = db.one("SELECT COUNT(*) n FROM spending")["n"]

    s = archive.snapshot("panel test 1")
    folder = testing_dir / s["folder"]

    assert s["saved"] and s["cleared"] and s["number"] == 1
    for name in ("budgetwise.db", "dev_turns.jsonl", "summary.md", "summary.json"):
        assert (folder / name).is_file(), name
    kept = (
        sqlite3.connect(folder / "budgetwise.db")
        .execute("SELECT COUNT(*) FROM spending")
        .fetchone()[0]
    )
    assert kept == rows_before  # the copy holds the run
    assert db.one("SELECT COUNT(*) n FROM spending")["n"] == 0  # the app is empty
    assert (tmp_path / "dev.jsonl").read_text() == ""  # the log starts over


def test_snapshot_can_keep_the_app_as_it_is(testing_dir, tmp_path):
    write_log(tmp_path / "dev.jsonl")
    sample.load()
    archive.snapshot("a copy only", clear=False)
    assert db.one("SELECT COUNT(*) n FROM spending")["n"] > 0
    assert (tmp_path / "dev.jsonl").read_text() != ""


def test_an_empty_run_is_not_saved(testing_dir):
    s = archive.snapshot("nothing here")
    assert s["saved"] is False and s["folder"] is None
    assert not list(testing_dir.glob("*/summary.json"))


def test_runs_are_numbered_in_order(testing_dir):
    for i in range(3):
        sample.load()
        archive.snapshot(f"run {i}")
    assert [s["number"] for s in archive.sessions()] == [1, 2, 3]
    assert [d.name[:2] for d in sorted(testing_dir.glob("*/"))] == ["01", "02", "03"]


def test_the_folder_name_carries_the_label(testing_dir):
    sample.load()
    s = archive.snapshot("Panel test #1!")
    assert s["folder"].endswith("_panel-test-1")


def test_a_run_with_no_label_still_gets_a_folder(testing_dir):
    sample.load()
    s = archive.snapshot()
    assert s["saved"] and s["folder"][2] == "_"


# ------------------------------------------------------------------ what gets written
def test_summary_md_says_what_happened(testing_dir, tmp_path):
    write_log(tmp_path / "dev.jsonl")
    sample.load()
    s = archive.snapshot("panel test 1")
    md = (testing_dir / s["folder"] / "summary.md").read_text()
    assert "Test session 1" in md
    assert "Note: panel test 1" in md
    assert "Purchases: " in md
    assert "Written by the AI: 2" in md
    assert "1 fixed on the retry, 1 gave up" in md


def test_summary_md_says_when_the_log_was_off(testing_dir, monkeypatch):
    monkeypatch.delenv("BUDGETWISE_DEVLOG")
    sample.load()
    s = archive.snapshot()
    md = (testing_dir / s["folder"] / "summary.md").read_text()
    assert "developer log was off" in md


def test_history_has_a_row_for_every_run(testing_dir, tmp_path):
    write_log(tmp_path / "dev.jsonl")
    for note in ("first run", "second run"):
        sample.load()
        archive.snapshot(note, clear=False)
    history = (testing_dir / "README.md").read_text()
    assert "first run" in history and "second run" in history
    rows = [l for l in history.splitlines() if l.startswith("| ")]
    assert len(rows) == 3  # the header, the divider is not counted, plus two runs
    assert "2 sessions saved" in history


def test_history_before_anything_is_saved(testing_dir):
    assert "No sessions saved yet" in archive.history_markdown()


def test_sessions_ignores_a_folder_without_a_summary(testing_dir):
    sample.load()
    archive.snapshot("a real run")
    (testing_dir / "99_not_a_session").mkdir()
    assert [s["note"] for s in archive.sessions()] == ["a real run"]
