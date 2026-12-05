# Grok X Research Tool

> A small Python CLI that uses Grok (xAI) to research what people are saying about any topic on X and turns it into a structured Markdown report.

![Comparing two topics in demo mode](images/demo-compare.png)

*Demo mode comparing two bundled sample topics — no API key required.*

## Features

- **One command, one report.** Give it a topic and get a Markdown report with an Overview, Key Themes, Sentiment, Notable Voices/Claims, and Open Questions.
- **Powered by Grok.** Calls the OpenAI-compatible xAI API (`https://api.x.ai/v1/chat/completions`), defaulting to `grok-4`.
- **Demo mode.** Runs without an API key using bundled sample datasets, so you can see exactly what the output looks like before you sign up. The dataset matching your topic is picked automatically (falling back to the default dataset).
- **Multi-topic comparison.** `--compare TOPIC_A TOPIC_B` produces one report with a side-by-side table (sentiment split, number of key themes, dominant sentiment) followed by both full reports.
- **Save + history (monitoring foundation).** `--save` stores each report under `reports/` with a timestamped filename and appends a line to `reports/history.jsonl`. Run it on a schedule (e.g. cron) and the log builds up a record of how a topic changes over time; `--history` shows it as a table.
- **Minimal dependencies.** Only `requests` for live mode. Demo mode uses the Python standard library alone.
- **Script-friendly.** Write reports to a file with `--output`. Status messages go to stderr and the report goes to stdout. Exit codes are non-zero on errors.
- **Clear error handling.** Bad keys, unknown models, rate limits, timeouts, and network failures each produce a readable message.

## How it uses Grok

Grok, accessed through the xAI API, can draw on live posts from X. This tool sends Grok a structured research prompt asking it to:

1. Look at recent X discussion of your topic.
2. Group what it finds into **key themes**, each with a dominant sentiment.
3. Estimate an overall **sentiment split** (positive / neutral / negative) and explain what drives it.
4. Pick out **notable voices and claims**, marking unverified claims as such.
5. List the **open questions** and points of real disagreement.

The system prompt tells Grok to separate claims from verified facts and not to invent handles or quotes. The result is printed as Markdown.

**No API key?** The tool switches to **demo mode** automatically. It prints a notice and renders the same report structure from a bundled sample dataset, so you can try the workflow and output format with no account. Demo datasets live in `sample_data.json` (the default, *Return-to-office mandates*) and `samples/*.json`. The topic you pass is matched case-insensitively against each dataset's `topic` and `aliases`; if nothing matches, the default dataset is used and a note is printed to stderr. All bundled datasets are fictional; see [Example Output](#example-output).

> **Note:** How much live X data Grok uses depends on the model and on xAI's current search capabilities for your account. Treat the reports as a starting point for research. They are not an exhaustive or statistically rigorous measurement.

## Requirements

- Python 3.10+
- `requests` >= 2.31 (live mode only)
- An xAI API key (live mode only). Get one at [console.x.ai](https://console.x.ai).

## Setup

```bash
git clone https://github.com/<your-username>/grok-x-research.git
cd grok-x-research

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

export XAI_API_KEY="xai-..."   # omit to use demo mode
```

## Usage

```text
python grok_research.py "<topic>" [--model MODEL] [--output FILE] [--demo] [--save]
python grok_research.py --compare TOPIC_A TOPIC_B [--model MODEL] [--output FILE] [--demo] [--save]
python grok_research.py --history [TOPIC]
```

| Option | Description |
|---|---|
| `topic` | The topic to research. Required in live mode. |
| `--model MODEL` | xAI model to use. Default: `grok-4`. |
| `--output FILE`, `-o FILE` | Write the report to `FILE` instead of stdout. |
| `--demo` | Use the bundled sample data even if `XAI_API_KEY` is set. |
| `--compare TOPIC_A TOPIC_B` | Research two topics and print one Markdown comparison report. |
| `--save` | Also save the report to `reports/<topic-slug>-<YYYYMMDD-HHMMSS>.md` and append an entry to `reports/history.jsonl`. The report is still printed to stdout. Ignored (with a note) when `--output` is given. |
| `--history [TOPIC]` | Print the saved-report history as a Markdown table, optionally filtered by a topic substring, then exit. |

| Environment variable | Description |
|---|---|
| `XAI_API_KEY` | xAI API key. If unset, the tool runs in demo mode. |
| `GROK_RESEARCH_REPORTS_DIR` | Directory used by `--save` and `--history`. Default: `reports`. |

**Live research:**

```bash
python grok_research.py "humanoid robots"
python grok_research.py "EU AI Act enforcement" --model grok-4 --output reports/ai-act.md
```

**Demo mode** (no API key needed):

```bash
python grok_research.py --demo
```

If `XAI_API_KEY` is not set, the tool also falls back to demo mode automatically.

**Compare two topics:**

```bash
python grok_research.py --compare "AI smart glasses" "Nintendo Switch 2"
python grok_research.py --compare "humanoid robots" "self-driving cars" --output reports/robots-vs-cars.md
```

**Save reports and build a history (monitoring):**

```bash
python grok_research.py "AI smart glasses" --save
# stderr: Report saved to reports/ai-smart-glasses-...-20261205-090000.md

# e.g. crontab entry to track a topic every morning:
# 0 9 * * * cd /path/to/grok-x-research && XAI_API_KEY=... python grok_research.py "AI smart glasses" --save > /dev/null

python grok_research.py --history                 # all entries
python grok_research.py --history "smart glasses" # filter by topic substring
```

Each `--save` appends one JSON line per researched topic to `reports/history.jsonl` (two lines for `--compare`, both pointing at the same report file):

```json
{"timestamp": "2026-12-05T09:00:00Z", "topic": "AI smart glasses market sentiment", "mode": "demo", "model": null, "sentiment": {"positive_pct": 41, "neutral_pct": 33, "negative_pct": 26}, "file": "reports/ai-smart-glasses-market-sentiment-20261205-090000.md"}
```

`model` is `null` in demo mode. `sentiment` is `null` in live mode, because Grok's free-form report is not parsed into numbers. The same applies to the comparison table, which shows `n/a` for live results.

## Example Output

Excerpt from demo mode (`python grok_research.py --demo`), using the bundled sample topic *Return-to-office mandates*:

```markdown
# X Research Report: Return-to-office mandates

## Key Themes

1. **Productivity vs. control** _(negative)_ — The central debate: leaders cite
   collaboration and mentoring benefits, while many employees frame mandates as
   a trust and monitoring issue rather than a productivity one.
2. **Mandates as quiet layoffs** _(negative)_ — ...

## Sentiment

| Sentiment | Share | |
|---|---:|---|
| Positive | 18% | `████░░░░░░░░░░░░░░░░` |
| Neutral | 27% | `█████░░░░░░░░░░░░░░░` |
| Negative | 55% | `███████████░░░░░░░░░` |
```

Full example reports:

- [`examples/sample-output.md`](examples/sample-output.md): *Return-to-office mandates* (default dataset)
- [`examples/report-ai-smart-glasses.md`](examples/report-ai-smart-glasses.md): *AI smart glasses market sentiment*
- [`examples/report-nintendo-switch-2.md`](examples/report-nintendo-switch-2.md): *Nintendo Switch 2 user sentiment*

> **All bundled examples are generated in demo mode from fictional sample datasets** (`sample_data.json` and `samples/*.json`). Their handles, posts, figures, and claims are illustrative only. They do not represent real accounts, real posts, or real data. Each report says *Source: sample data (demo mode)* at the top.

## Development

```bash
pip install pytest requests
pytest -q
```

Tests run fully offline (demo mode, no `XAI_API_KEY` needed). CI runs them on every push and pull request (`.github/workflows/ci.yml`).

## Roadmap

- [x] **Scheduled monitoring foundation**: `--save` + `reports/history.jsonl` + `--history` record each run so a scheduled job can track how sentiment changes over time.
- [x] **Multi-topic comparison**: `--compare TOPIC_A TOPIC_B` compares two topics side by side.
- [ ] **Even G2 custom agent integration**: expose the tool as a custom agent so you can get research briefs on Even G2 smart glasses.
- [ ] **Export to JSON/CSV**: structured output for dashboards and further analysis.
- [ ] Configurable time windows and language filters.
- [ ] Streaming output for long reports.

## License

Released under the [MIT License](https://opensource.org/licenses/MIT).
