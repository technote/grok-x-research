# Grok X Research Tool

> A small Python CLI that uses Grok (xAI) to research what people are saying about any topic on X and turns it into a structured Markdown report.

## Features

- **One command, one report.** Give it a topic and get a Markdown report with an Overview, Key Themes, Sentiment, Notable Voices/Claims, and Open Questions.
- **Powered by Grok.** Calls the OpenAI-compatible xAI API (`https://api.x.ai/v1/chat/completions`), defaulting to `grok-4`.
- **Demo mode.** Runs without an API key using a bundled sample dataset, so you can see exactly what the output looks like before you sign up.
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

**No API key?** The tool switches to **demo mode** automatically. It prints a notice and renders the same report structure from `sample_data.json`, so you can try the workflow and output format with no account.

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
python grok_research.py "<topic>" [--model MODEL] [--output FILE] [--demo]
```

| Option | Description |
|---|---|
| `topic` | The topic to research. Required in live mode. |
| `--model MODEL` | xAI model to use. Default: `grok-4`. |
| `--output FILE`, `-o FILE` | Write the report to `FILE` instead of stdout. |
| `--demo` | Use the bundled sample data even if `XAI_API_KEY` is set. |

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

See the full report in [`examples/sample-output.md`](examples/sample-output.md).

*The sample dataset is illustrative. Its handles and posts are fictional.*

## Roadmap

- [ ] **Scheduled monitoring**: run on a schedule and track how themes and sentiment change over time.
- [ ] **Multi-topic comparison**: research several topics in one run and compare them side by side.
- [ ] **Even G2 custom agent integration**: expose the tool as a custom agent so you can get research briefs on Even G2 smart glasses.
- [ ] **Export to JSON/CSV**: structured output for dashboards and further analysis.
- [ ] Configurable time windows and language filters.
- [ ] Streaming output for long reports.

## License

Released under the [MIT License](https://opensource.org/licenses/MIT).
