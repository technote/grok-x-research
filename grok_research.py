#!/usr/bin/env python3
"""
Grok X Research Tool
====================

Research what people are saying about a topic on X (Twitter) using Grok (xAI)
and produce a structured Markdown report: Overview, Key Themes, Sentiment,
Notable Voices/Claims, and Open Questions.

Usage:
    python grok_research.py "<topic>" [--model MODEL] [--output FILE] [--demo]

Live mode requires the XAI_API_KEY environment variable and the `requests`
package. Demo mode (no key, or --demo) uses bundled sample data and only the
Python standard library.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

API_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4"
REQUEST_TIMEOUT = 180  # seconds; live research answers can take a while
SAMPLE_DATA_PATH = Path(__file__).resolve().parent / "sample_data.json"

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
    api_key = os.environ.get("XAI_API_KEY", "").strip()

    # ---- Demo mode ------------------------------------------------------- #
    if args.demo or not api_key:
        reason = "--demo flag given" if args.demo else "XAI_API_KEY is not set"
        print(
            f"[DEMO MODE] {reason}. Showing a report rendered from bundled sample "
            f"data ({SAMPLE_DATA_PATH.name}); no API call is made.",
            file=sys.stderr,
        )
        try:
            data = load_sample_data()
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Error: could not load sample data: {exc}", file=sys.stderr)
            return 1
        if args.topic and args.topic.strip().lower() != data["topic"].lower():
            print(
                f"[DEMO MODE] Note: sample data covers \"{data['topic']}\", "
                f"not \"{args.topic}\". Set XAI_API_KEY for live research.",
                file=sys.stderr,
            )
        print("", file=sys.stderr)
        try:
            emit(render_report(data), args.output)
        except (OSError, KeyError) as exc:
            print(f"Error: could not render/write report: {exc}", file=sys.stderr)
            return 1
        return 0

    # ---- Live mode ------------------------------------------------------- #
    if not args.topic or not args.topic.strip():
        print("Error: a topic is required in live mode, e.g. "
              'python grok_research.py "AI agents"', file=sys.stderr)
        return 2

    print(f"Researching \"{args.topic}\" on X with {args.model}...", file=sys.stderr)
    try:
        report = research_with_grok(args.topic.strip(), args.model, api_key)
    except GrokAPIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        emit(report, args.output)
    except OSError as exc:
        print(f"Error: could not write output file: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
