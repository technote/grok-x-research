"""Tests for grok_research.py. Standard library + pytest only; never hits the network."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import grok_research as gr  # noqa: E402

SECTIONS = ["## Overview", "## Key Themes", "## Sentiment", "## Notable Voices/Claims", "## Open Questions"]


@pytest.fixture(autouse=True)
def offline_env(monkeypatch, tmp_path):
    """Force demo mode, isolate the reports dir, and block any live API call."""
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setenv("GROK_RESEARCH_REPORTS_DIR", str(tmp_path / "reports"))

    def _no_network(*_args, **_kwargs):
        raise AssertionError("tests must not call the xAI API")

    monkeypatch.setattr(gr, "research_with_grok", _no_network)
    return tmp_path / "reports"


# --------------------------------------------------------------------------- #
# sentiment_bar
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("pct, filled", [(0, 0), (50, 10), (100, 20), (-25, 0), (150, 20), (33.3, 7)])
def test_sentiment_bar_bounds(pct, filled):
    bar = gr.sentiment_bar(pct)
    assert len(bar) == 20
    assert bar.count("█") == filled
    assert bar.count("░") == 20 - filled


def test_sentiment_bar_custom_width():
    assert gr.sentiment_bar(100, width=5) == "█████"
    assert gr.sentiment_bar(0, width=5) == "░░░░░"


# --------------------------------------------------------------------------- #
# Datasets + render_report
# --------------------------------------------------------------------------- #
def all_datasets():
    return [gr.load_sample_data(p) for p in gr.dataset_paths()]


def test_bundled_datasets_are_marked_illustrative():
    datasets = all_datasets()
    assert len(datasets) >= 3
    for data in datasets:
        for field in ("topic", "generated_at", "note", "overview", "key_themes",
                      "sentiment", "notable_voices", "open_questions"):
            assert field in data
        assert "fictional" in data["note"].lower()
        s = data["sentiment"]
        assert s["positive_pct"] + s["neutral_pct"] + s["negative_pct"] == 100


@pytest.mark.parametrize("data", all_datasets(), ids=lambda d: d["topic"])
def test_render_report_contains_all_sections(data):
    report = gr.render_report(data)
    assert report.startswith(f"# X Research Report: {data['topic']}")
    assert "Source: sample data (demo mode)" in report
    positions = [report.index(section) for section in SECTIONS]
    assert positions == sorted(positions), "sections must appear in order"
    for voice in data["notable_voices"]:
        assert voice["handle"] in report
    for question in data["open_questions"]:
        assert question in report


@pytest.mark.parametrize(
    "query, expected_file",
    [
        ("AI smart glasses market sentiment", "ai_smart_glasses.json"),
        ("ai SMART glasses", "ai_smart_glasses.json"),
        ("smart glasses", "ai_smart_glasses.json"),
        ("Nintendo Switch 2", "nintendo_switch_2.json"),
        ("switch 2", "nintendo_switch_2.json"),
        ("Return-to-office mandates", "sample_data.json"),
        ("return to office", "sample_data.json"),
    ],
)
def test_select_dataset_by_topic(query, expected_file):
    data, path, matched = gr.select_dataset(query)
    assert matched is True
    assert path.name == expected_file
    assert data["topic"]


def test_select_dataset_falls_back_to_default():
    data, path, matched = gr.select_dataset("deep sea mining regulation")
    assert matched is False
    assert path == gr.SAMPLE_DATA_PATH
    assert data["topic"] == "Return-to-office mandates"


def test_select_dataset_without_topic_uses_default():
    _, path, matched = gr.select_dataset(None)
    assert path == gr.SAMPLE_DATA_PATH and matched is True


def test_demo_fallback_note_on_stderr(capsys):
    assert gr.main(["--demo", "deep sea mining regulation"]) == 0
    captured = capsys.readouterr()
    assert "Return-to-office mandates" in captured.out
    assert "sample data covers" in captured.err


# --------------------------------------------------------------------------- #
# Compare
# --------------------------------------------------------------------------- #
def test_render_compare_report():
    a = gr.generate_report("smart glasses", demo=True)
    b = gr.generate_report("switch 2", demo=True)
    report = gr.render_compare_report(a, b)
    assert report.startswith("# X Research Comparison:")
    assert "| Topic | Positive | Neutral | Negative | Key themes | Dominant sentiment |" in report
    assert "| AI smart glasses market sentiment | 41% | 33% | 26% | 6 | positive |" in report
    assert "| Nintendo Switch 2 user sentiment | 52% | 28% | 20% | 6 | positive |" in report
    # Both full reports appended (headings demoted one level).
    assert "## X Research Report: AI smart glasses market sentiment" in report
    assert "## X Research Report: Nintendo Switch 2 user sentiment" in report
    assert report.count("### Open Questions") == 2


def test_compare_cli(capsys):
    assert gr.main(["--demo", "--compare", "smart glasses", "switch 2"]) == 0
    out = capsys.readouterr().out
    assert "AI smart glasses market sentiment" in out
    assert "Nintendo Switch 2 user sentiment" in out
    assert "Dominant sentiment" in out


def test_compare_with_positional_topic_is_usage_error(capsys):
    assert gr.main(["topic", "--compare", "a", "b"]) == 2


def test_dominant_sentiment():
    assert gr.dominant_sentiment({"positive_pct": 18, "neutral_pct": 27, "negative_pct": 55}) == "negative"
    assert gr.dominant_sentiment({"positive_pct": 40, "neutral_pct": 20, "negative_pct": 40}) == "positive / negative"
    assert gr.dominant_sentiment(None) == "n/a"


# --------------------------------------------------------------------------- #
# --save and --history
# --------------------------------------------------------------------------- #
def read_history(reports_dir: Path) -> list[dict]:
    lines = (reports_dir / "history.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_save_writes_report_and_appends_history(offline_env, capsys):
    assert gr.main(["--demo", "smart glasses", "--save"]) == 0
    captured = capsys.readouterr()
    assert "# X Research Report: AI smart glasses market sentiment" in captured.out  # still on stdout
    assert "Report saved to" in captured.err

    saved = list(offline_env.glob("ai-smart-glasses-market-sentiment-*.md"))
    assert len(saved) == 1
    assert saved[0].read_text(encoding="utf-8") == captured.out

    entries = read_history(offline_env)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["topic"] == "AI smart glasses market sentiment"
    assert entry["mode"] == "demo"
    assert entry["sentiment"] == {"positive_pct": 41, "neutral_pct": 33, "negative_pct": 26}
    assert entry["file"] == str(saved[0])
    assert entry["timestamp"].endswith("Z")
    assert set(entry) == {"timestamp", "topic", "mode", "model", "sentiment", "file"}

    # Repeated runs accumulate history (scheduled-monitoring foundation).
    assert gr.main(["--demo", "smart glasses", "--save"]) == 0
    assert len(read_history(offline_env)) == 2
    assert len(list(offline_env.glob("ai-smart-glasses-*.md"))) == 2


def test_save_is_ignored_with_output(offline_env, tmp_path, capsys):
    out_file = tmp_path / "out.md"
    assert gr.main(["--demo", "switch 2", "--save", "--output", str(out_file)]) == 0
    assert "--save is ignored" in capsys.readouterr().err
    assert out_file.exists()
    assert not (offline_env / "history.jsonl").exists()


def test_compare_save_logs_both_topics(offline_env):
    assert gr.main(["--demo", "--compare", "smart glasses", "switch 2", "--save"]) == 0
    entries = read_history(offline_env)
    assert [e["topic"] for e in entries] == ["AI smart glasses market sentiment", "Nintendo Switch 2 user sentiment"]
    assert entries[0]["file"] == entries[1]["file"]
    assert Path(entries[0]["file"]).exists()


def test_history_without_file_is_friendly(capsys):
    assert gr.main(["--history"]) == 0
    assert "No history yet" in capsys.readouterr().out


def test_history_reads_entries_back(capsys):
    assert gr.main(["--demo", "smart glasses", "--save"]) == 0
    assert gr.main(["--demo", "switch 2", "--save"]) == 0
    capsys.readouterr()

    assert gr.main(["--history"]) == 0
    out = capsys.readouterr().out
    assert "| Time | Topic | Mode | Pos / Neu / Neg | File |" in out
    assert "AI smart glasses market sentiment" in out
    assert "Nintendo Switch 2 user sentiment" in out
    assert "41% / 33% / 26%" in out
    assert "_2 entries._" in out

    assert gr.main(["--history", "SWITCH"]) == 0
    out = capsys.readouterr().out
    assert "Nintendo Switch 2 user sentiment" in out
    assert "AI smart glasses" not in out
    assert "_1 entry._" in out
