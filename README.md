# larspunktexe — Trend Research Pipeline

A small, **read-only** content-research tool. It reads public trend signals from a few
sources to help an independent content creator decide which topics to make videos about
(AI tools, ADHD productivity, video editing). The output is a short list of content ideas.

It is **not** a bot that acts on any platform — it only *reads* public signals and produces
ideas for a human to act on.

## Sources (each is a `fetch() -> list[Signal]` module)

| Source | Access | Notes |
|---|---|---|
| YouTube (`sources/youtube.py`) | `yt-dlp`, no key | Velocity (views/day) of fresh niche videos |
| Hacker News (`sources/hackernews.py`) | Algolia API, no auth | Top stories per niche, last 30 days |
| Google Trends (`sources/google_trends.py`) | `pytrends`, no key | Rising/top queries (DE) — best-effort, rate-limited |
| TikTok (`sources/tiktok_cc.py`) | — | Blocked: no login-free public endpoint; returns `[]` |
| **Reddit** *(planned)* | Reddit Data API | **Read-only**, low-volume — pending API approval |

All source modules share one contract — a `Signal` dict:

```json
{ "source": "...", "niche": "...", "term": "...", "metric": "...",
  "value": 0, "unit": "...", "region": "DE|GLOBAL",
  "evidence_url": "...", "captured_at": "ISO-8601" }
```

A broken or rate-limited source returns `[]` and never raises — the pipeline keeps running
on the remaining sources.

## How the (planned) Reddit module would behave

- **Read-only.** No posting, commenting, voting, or messaging — ever.
- **Low volume.** A few calls/day across a small set of topic subreddits
  (e.g. r/ClaudeAI, r/ADHD, r/DaVinciResolve).
- **Public content only.** Post titles + scores. No private data, no DMs, no profile scraping.
- **No data resale, no ad targeting, no model training** on Reddit data.

## Orchestrator

`run_research.py` runs every source, merges + dedups the signals into a daily
`signals.json`, then `idea_synth.py` turns them into 2–3 concrete content ideas.

```bash
python3 run_research.py           # collect → ideas
python3 run_research.py --no-synth # signals only
```

Each module ships a `--selftest` / `selftest` self-check.

## Config

Secrets/keys are read from environment variables only (e.g. `GEMINI_API_KEY` for the
idea-synthesis step). Nothing sensitive is committed to this repo.
