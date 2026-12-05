#!/usr/bin/env python3
"""
Grok X Research Tool
====================

Research what people are saying about a topic on X (Twitter) using Grok (xAI)
and produce a structured Markdown report: Overview, Key Themes, Sentiment,
Notable Voices/Claims, and Open Questions.

Usage:
    python grok_research.py "<topic>" [--model MODEL] [--output FILE] [--demo] [--save]
    python grok_research.py --compare TOPIC_A TOPIC_B [--save] [--output FILE] [--demo]
    python grok_research.py --history [TOPIC]

Live mode requires the XAI_API_KEY environment variable and the `requests`
package. Demo mode (no key, or --demo) uses bundled sample datasets and only
the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

API_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4"
REQUEST_TIMEOUT = 180  # seconds; live research answers can take a while
PROJECT_ROOT = Path(__file__).resolve().parent
SAMPLE_DATA_PATH = PROJECT_ROOT / "sample_data.json"  # default demo dataset
SAMPLES_DIR = PROJECT_ROOT / "samples"  # additional topic-specific demo datasets

SYSTEM_PROMPT = (
    "You are a meticulous social-media research analyst with access to live "
    "posts on X (formerly Twitter). You summarize public conversation "
    "accurately, distinguish claims from verified facts, and never invent "
    "handles, quotes, or statistics."
)

USER_PROMPT_TEMPLATE = """Research what people are currently saying on X about the following topic:

TOPIC: {topic}

Search recent X posts and discussions, then write a report in GitHub-flavored
Markdown with exactly these sections, in this order:

## Overview
2-4 sentences describing the overall shape of the conversation: who is talking,
how active it is, and what triggered recent discussion.

## Key Themes
3-6 themes. For each: a bold theme name, a 1-2 sentence summary, and its
dominant sentiment (positive / neutral / negative / mixed).

## Sentiment
Approximate percentage split (positive / neutral / negative, summing to 100)
followed by a short explanation of what drives each side.

## Notable Voices/Claims
3-6 notable accounts or widely shared posts. For each: the @handle, the claim
or position they put forward, and brief context (why it matters, whether it is
disputed or verified).

## Open Questions
3-5 unresolved questions or points of genuine disagreement in the conversation.

Rules:
- Base everything on actual X discussion; if evidence is thin, say so.
- Mark unverified claims as such.
- Do not fabricate handles or quotes. Do not add sections beyond those above.
"""


# --------------------------------------------------------------------------- #
# Live mode: call the xAI API
# --------------------------------------------------------------------------- #
class GrokAPIError(Exception):
    """Raised when the xAI API call fails or returns an unusable response."""


def research_with_grok(topic: str, model: str, api_key: str) -> str:
    """Ask Grok to research `topic` on X and return its Markdown report."""
    # Imported lazily so demo mode works with the standard library only.
    try:
        import requests
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise GrokAPIError(
            "The 'requests' package is required for live mode. "
            "Install it with: pip install -r requirements.txt"
        ) from exc

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT_TEMPLATE.format(topic=topic)},
        ],
        "temperature": 0.3,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(
            f"{API_BASE_URL}/chat/completions",
            headers=headers,
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.exceptions.Timeout as exc:
        raise GrokAPIError(f"Request timed out after {REQUEST_TIMEOUT}s.") from exc
    except requests.exceptions.RequestException as exc:
        raise GrokAPIError(f"Network error while contacting xAI: {exc}") from exc

    if resp.status_code != 200:
        # Try to surface xAI's own error message; fall back to raw text.
        try:
            body = resp.json()
            detail = body.get("error", body)
            if isinstance(detail, dict):
                detail = detail.get("message", detail)
        except ValueError:
            detail = resp.text[:500]
        hint = {
            401: " (check that XAI_API_KEY is valid)",
            403: " (your key may not have access to this model)",
            404: " (unknown model name?)",
            429: " (rate limited; wait and retry)",
        }.get(resp.status_code, "")
        raise GrokAPIError(f"xAI API returned HTTP {resp.status_code}{hint}: {detail}")

    try:
        content = resp.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise GrokAPIError("Unexpected response format from xAI API.") from exc
    if not content or not content.strip():
        raise GrokAPIError("xAI API returned an empty report.")

    return f"# X Research Report: {topic}\n\n_Model: {model}_\n\n{content.strip()}\n"


# --------------------------------------------------------------------------- #
# Demo mode: render the bundled sample dataset
# --------------------------------------------------------------------------- #
def load_sample_data(path: Path = SAMPLE_DATA_PATH) -> dict:
    """Load the bundled sample research dataset."""
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def sentiment_bar(pct: int | float, width: int = 20) -> str:
    """Return a simple text bar, e.g. '████████░░░░░░░░░░░░'."""
    filled = round(width * max(0, min(100, pct)) / 100)
    return "█" * filled + "░" * (width - filled)


def render_report(data: dict) -> str:
    """Render a structured research dataset as a Markdown report."""
    lines: list[str] = [
        f"# X Research Report: {data['topic']}",
        "",
        f"_Generated: {data.get('generated_at', 'unknown')} · Source: sample data (demo mode)_",
        "",
        "## Overview",
        "",
        data["overview"],
        "",
        "## Key Themes",
        "",
    ]
    for i, theme in enumerate(data.get("key_themes", []), start=1):
        lines.append(
            f"{i}. **{theme['theme']}** _({theme['sentiment']})_ — {theme['summary']}"
        )

    s = data["sentiment"]
    lines += [
        "",
        "## Sentiment",
        "",
        "| Sentiment | Share | |",
        "|---|---:|---|",
        f"| Positive | {s['positive_pct']}% | `{sentiment_bar(s['positive_pct'])}` |",
        f"| Neutral | {s['neutral_pct']}% | `{sentiment_bar(s['neutral_pct'])}` |",
        f"| Negative | {s['negative_pct']}% | `{sentiment_bar(s['negative_pct'])}` |",
        "",
        s["summary"],
        "",
        "## Notable Voices/Claims",
        "",
    ]
    for voice in data.get("notable_voices", []):
        lines.append(f"- **{voice['handle']}** — {voice['claim']}")
        lines.append(f"  - _Context:_ {voice['context']}")

    lines += ["", "## Open Questions", ""]
    lines += [f"- {q}" for q in data.get("open_questions", [])]
    return "\n".join(lines) + "\n"



def _normalize(text: str) -> str:
    """Lower-case and collapse punctuation/whitespace for loose topic matching."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def dataset_paths() -> list[Path]:
    """Return all bundled demo datasets, default dataset first."""
    extra = sorted(SAMPLES_DIR.glob("*.json")) if SAMPLES_DIR.is_dir() else []
    return [SAMPLE_DATA_PATH, *extra]


def select_dataset(topic: str | None) -> tuple[dict, Path, bool]:
    """Pick the demo dataset that best matches `topic`.

    Matching is case-insensitive against each dataset's `topic` and optional
    `aliases`: an exact match wins, then substring matches in either direction
    (longer matched names first). Returns (data, path, matched); when nothing
    matches, the default dataset (sample_data.json) is returned with
    matched=False. An empty topic selects the default dataset (matched=True).
    """
    default = load_sample_data(SAMPLE_DATA_PATH)
    query = _normalize(topic or "")
    if not query:
        return default, SAMPLE_DATA_PATH, True

    best: tuple[int, int] = (0, 0)
    best_hit: tuple[dict, Path] | None = None
    for path in dataset_paths():
        try:
            data = default if path == SAMPLE_DATA_PATH else load_sample_data(path)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[DEMO MODE] Warning: skipping unreadable dataset {path.name}: {exc}", file=sys.stderr)
            continue
        names = [data.get("topic", ""), *data.get("aliases", [])]
        for name in filter(None, map(_normalize, names)):
            if query == name:
                score = (2, len(name))
            elif query in name or name in query:
                score = (1, len(name))
            else:
                continue
            if score > best:
                best, best_hit = score, (data, path)

    if best_hit is None:
        return default, SAMPLE_DATA_PATH, False
    return best_hit[0], best_hit[1], True


# --------------------------------------------------------------------------- #
# Shared report generation (demo + live)
# --------------------------------------------------------------------------- #
@dataclass
class ResearchResult:
    """A generated report plus whatever structured data is available."""

    topic: str               # topic the report actually covers
    report: str              # Markdown report
    mode: str                # "demo" or "live"
    model: str | None        # model used (None in demo mode)
    data: dict | None = None  # parsed dataset (demo mode only)

    @property
    def sentiment(self) -> dict | None:
        if not self.data or "sentiment" not in self.data:
            return None
        s = self.data["sentiment"]
        return {k: s[k] for k in ("positive_pct", "neutral_pct", "negative_pct")}


def generate_report(
    topic: str | None, *, demo: bool, model: str = DEFAULT_MODEL, api_key: str = ""
) -> ResearchResult:
    """Research one topic and return the report and (in demo mode) its data.

    Demo mode renders the best-matching bundled dataset and writes notes to
    stderr. Live mode calls Grok and may raise GrokAPIError. Both modes may
    raise OSError/json.JSONDecodeError/KeyError on bad local data.
    """
    if demo:
        data, path, matched = select_dataset(topic)
        rel = path.relative_to(SAMPLE_DATA_PATH.parent)
        print(f"[DEMO MODE] Using sample dataset {rel} (\"{data['topic']}\").", file=sys.stderr)
        if topic and not matched:
            print(
                f"[DEMO MODE] Note: sample data covers \"{data['topic']}\", "
                f"not \"{topic}\". Set XAI_API_KEY for live research.",
                file=sys.stderr,
            )
        return ResearchResult(data["topic"], render_report(data), "demo", None, data)

    if not topic or not topic.strip():
        raise ValueError("a topic is required in live mode")
    topic = topic.strip()
    print(f"Researching \"{topic}\" on X with {model}...", file=sys.stderr)
    return ResearchResult(topic, research_with_grok(topic, model, api_key), "live", model)


def dominant_sentiment(sentiment: dict | None) -> str:
    """Return the label with the largest share ('positive', 'neutral', ...)."""
    if not sentiment:
        return "n/a"
    shares = {
        "positive": sentiment["positive_pct"],
        "neutral": sentiment["neutral_pct"],
        "negative": sentiment["negative_pct"],
    }
    top = max(shares.values())
    return " / ".join(label for label, v in shares.items() if v == top)


def _demote_headings(markdown: str) -> str:
    """Push every Markdown heading down one level (# -> ##), outside code fences."""
    out, in_fence = [], False
    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and re.match(r"#{1,5} ", line):
            line = "#" + line
        out.append(line)
    return "\n".join(out) + "\n"


def _cell(value: object) -> str:
    """Make a value safe for a Markdown table cell."""
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_compare_report(a: ResearchResult, b: ResearchResult) -> str:
    """Render one Markdown report comparing two research results."""
    mode = "sample data (demo mode)" if a.mode == "demo" else f"live ({a.model})"
    lines = [
        f"# X Research Comparison: {a.topic} vs. {b.topic}",
        "",
        f"_Generated: {_utc_now().strftime('%Y-%m-%dT%H:%M:%SZ')} · Source: {mode}_",
        "",
        "## Comparison",
        "",
        "| Topic | Positive | Neutral | Negative | Key themes | Dominant sentiment |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for r in (a, b):
        s = r.sentiment
        pct = (lambda k: f"{s[k]}%") if s else (lambda k: "n/a")
        themes = len(r.data.get("key_themes", [])) if r.data else "n/a"
        lines.append(
            f"| {_cell(r.topic)} | {pct('positive_pct')} | {pct('neutral_pct')} | "
            f"{pct('negative_pct')} | {themes} | {dominant_sentiment(s)} |"
        )
    if a.mode == "live":
        lines += ["", "_Live mode: numeric figures are not parsed from Grok's free-form "
                  "reports; see each report's Sentiment section below._"]
    lines.append("")
    for r in (a, b):
        lines += ["---", "", _demote_headings(r.report)]
    return "\n".join(lines).rstrip("\n") + "\n"


# --------------------------------------------------------------------------- #
# Saving reports + history log (foundation for scheduled monitoring)
# --------------------------------------------------------------------------- #
HISTORY_FILENAME = "history.jsonl"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def reports_dir() -> Path:
    """Reports directory; override with GROK_RESEARCH_REPORTS_DIR."""
    return Path(os.environ.get("GROK_RESEARCH_REPORTS_DIR") or "reports")


def slugify(text: str, max_len: int = 60) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "report"


def save_report(report: str, slug: str, when: datetime, directory: Path | None = None) -> Path:
    """Write `report` to <dir>/<slug>-<YYYYMMDD-HHMMSS>.md and return the path."""
    directory = directory or reports_dir()
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"{slug}-{when.strftime('%Y%m%d-%H%M%S')}"
    path = directory / f"{stem}.md"
    n = 1
    while path.exists():  # avoid clobbering a report saved in the same second
        path = directory / f"{stem}-{n}.md"
        n += 1
    path.write_text(report, encoding="utf-8")
    return path


def append_history(result: ResearchResult, file: Path, when: datetime,
                   directory: Path | None = None) -> dict:
    """Append one JSON line describing a saved report to history.jsonl."""
    directory = directory or reports_dir()
    directory.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": when.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "topic": result.topic,
        "mode": result.mode,
        "model": result.model,
        "sentiment": result.sentiment,
        "file": str(file),
    }
    with (directory / HISTORY_FILENAME).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def load_history(directory: Path | None = None) -> list[dict] | None:
    """Return history entries, or None if no history file exists."""
    path = (directory or reports_dir()) / HISTORY_FILENAME
    if not path.exists():
        return None
    entries = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"Warning: skipping malformed history line {lineno}", file=sys.stderr)
    return entries


def render_history(entries: list[dict], topic_filter: str | None = None) -> str:
    """Render history entries as a Markdown table, optionally filtered by topic."""
    if topic_filter:
        needle = topic_filter.lower()
        entries = [e for e in entries if needle in str(e.get("topic", "")).lower()]
    title = "# Research History" + (f" (topic contains \"{topic_filter}\")" if topic_filter else "")
    if not entries:
        return f"{title}\n\n_No matching entries._\n"
    lines = [title, "", "| Time | Topic | Mode | Pos / Neu / Neg | File |", "|---|---|---|---|---|"]
    for e in entries:
        s = e.get("sentiment")
        split = (f"{s['positive_pct']}% / {s['neutral_pct']}% / {s['negative_pct']}%"
                 if isinstance(s, dict) else "n/a")
        lines.append(f"| {_cell(e.get('timestamp', '?'))} | {_cell(e.get('topic', '?'))} | "
                     f"{_cell(e.get('mode', '?'))} | {split} | {_cell(e.get('file', '?'))} |")
    lines += ["", f"_{len(entries)} entr{'y' if len(entries) == 1 else 'ies'}._"]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Research what people are saying about a topic on X using Grok (xAI).",
    )
    parser.add_argument("topic", nargs="?", help="Topic to research (required in live mode).")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"xAI model (default: {DEFAULT_MODEL}).")
    parser.add_argument("--output", "-o", metavar="FILE", help="Write the report to FILE instead of stdout.")
    parser.add_argument("--demo", action="store_true", help="Run in demo mode with bundled sample data.")
    parser.add_argument("--compare", nargs=2, metavar=("TOPIC_A", "TOPIC_B"),
                        help="Research two topics and emit one Markdown comparison report.")
    parser.add_argument("--save", action="store_true",
                        help="Also save the report under the reports directory and log it to history.jsonl "
                             "(directory overridable via GROK_RESEARCH_REPORTS_DIR).")
    parser.add_argument("--history", nargs="?", const="", default=None, metavar="TOPIC",
                        help="Show saved-report history (optionally filtered by topic substring) and exit.")
    return parser.parse_args(argv)


def emit(report: str, output: str | None) -> None:
    """Print the report or write it to a file."""
    if output:
        Path(output).write_text(report, encoding="utf-8")
        print(f"Report written to {output}", file=sys.stderr)
    else:
        print(report, end="")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    # ---- History (no research needed) ------------------------------------ #
    if args.history is not None:
        try:
            entries = load_history()
        except OSError as exc:
            print(f"Error: could not read history: {exc}", file=sys.stderr)
            return 1
        if entries is None:
            print(f"No history yet ({reports_dir() / HISTORY_FILENAME} not found). "
                  "Run with --save to start recording reports.")
            return 0
        print(render_history(entries, args.history or args.topic), end="")
        return 0

    if args.compare and args.topic:
        print("Error: use either a single topic or --compare TOPIC_A TOPIC_B, not both.", file=sys.stderr)
        return 2

    api_key = os.environ.get("XAI_API_KEY", "").strip()
    demo = args.demo or not api_key

    if demo:
        reason = "--demo flag given" if args.demo else "XAI_API_KEY is not set"
        print(
            f"[DEMO MODE] {reason}. Showing a report rendered from bundled sample "
            f"data; no API call is made.",
            file=sys.stderr,
        )
    else:
        topics = args.compare or [args.topic]
        if any(not t or not t.strip() for t in topics):
            print("Error: a topic is required in live mode, e.g. "
                  'python grok_research.py "AI agents"', file=sys.stderr)
            return 2

    # ---- Research -------------------------------------------------------- #
    try:
        if args.compare:
            results = [generate_report(t, demo=demo, model=args.model, api_key=api_key)
                       for t in args.compare]
            report = render_compare_report(*results)
            slug = slugify(f"{results[0].topic} vs {results[1].topic}")
        else:
            results = [generate_report(args.topic, demo=demo, model=args.model, api_key=api_key)]
            report = results[0].report
            slug = slugify(results[0].topic)
    except GrokAPIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error: could not load sample data: {exc}", file=sys.stderr)
        return 1
    except KeyError as exc:
        print(f"Error: could not render report (missing field {exc})", file=sys.stderr)
        return 1
    if demo:
        print("", file=sys.stderr)

    # ---- Output ---------------------------------------------------------- #
    if args.save and args.output:
        print("Note: --save is ignored because --output was given.", file=sys.stderr)
    elif args.save:
        when = _utc_now()
        try:
            path = save_report(report, slug, when)
            # One history line per researched topic (two for --compare), all
            # pointing at the saved report file.
            for r in results:
                append_history(r, path, when)
        except OSError as exc:
            print(f"Error: could not save report: {exc}", file=sys.stderr)
            return 1
        print(f"Report saved to {path}", file=sys.stderr)

    try:
        emit(report, args.output)
    except OSError as exc:
        print(f"Error: could not write output file: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
