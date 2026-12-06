# Rang AI — do AI assistants recommend your business?

**Live demo: [robortdog.github.io/rang-ai](https://robortdog.github.io/rang-ai/)** — key findings, charts and an explorer for all 75 AI answers.

When people plan a home renovation, more of them now ask ChatGPT or Perplexity first: *"Which renovation company should I use for a 4-room HDB flat under $50,000?"* Businesses whose prices depend on the job (renovation, moving, cleaning, events) rarely publish prices, so they have little control over what AI assistants say about them, or whether they are mentioned at all.

This project audits how AI assistants answer real buyer questions, compares the answers with a reference price list, and records which firms get recommended and why. It is the first step of a service idea: help these businesses publish an AI-readable "quote truth source", then measure whether AI starts describing and recommending them correctly.

**Status:** working audit pipeline, one completed run on the Singapore home-renovation market (November 2026). Personal project.

## Key findings

From 75 answers (25 buyer questions × 3 repeats, OpenAI `gpt-5.4-mini` with web search, location Singapore), plus an earlier manual check in the ChatGPT and Perplexity web apps:

1. **AI gets industry price ranges mostly right.** In the hand-checked analysis, 56 of 60 price answers were correct (their range overlapped the reference range). Of the other 4, one ran low (painting) and three rewiring answers gave a plausible range but never mentioned that old wiring needs a site inspection. So "AI gets your prices wrong" is a weak pitch.
2. **When the buyer states a budget, AI recommends firms whose prices are public.** For *"interior designer for a BTO under $50,000"*, 9–11 of 13 firm mentions (depending on the extraction run) gave a published price or budget range as the reason. Without a budget, price is almost never the reason (1 of 17 mentions); AI goes by reviews instead.
3. **The price does not have to be on the firm's own website.** For the budget question, just over half of the price information came from company profiles on a review directory (hometrust.sg, the most cited site overall: 19 of 85 citations); the rest came from the firms' own sites and from blogs. Filling in a directory profile is a much easier fix than rebuilding a website.
4. **Recommendations are unstable.** 53 firms were named across 15 recommendation answers; only 14 appeared more than once. A single run tells you little, so every question is asked three times.
5. **The API is not the app.** For *"who should renovate my bathroom"*, the ChatGPT web app named three firms and showed a map; the API named none. The web app also showed renovation-company ads under price answers.

The first hypothesis was "AI misquotes your prices". The data did not support it, so the project shifted to "AI recommends competitors who publish prices — not you".

Limitations: one market, one model, one day. The link between publishing prices and being recommended is a correlation, not yet causation. A question that explicitly asks about transparent pricing (R03) is not counted as evidence, because the question itself is about prices.

## How it works

```
questions/*.csv ──> ask.py ──> extract.py ──> aggregate.py ──> CSV results
 buyer questions    ask AI      LLM pulls      rank firms,
 + reference        with web    firms, prices, check prices,
 price ranges       search      sources        classify sources
```

| script | what it does |
|---|---|
| `scripts/ask.py` | Asks each question through the OpenAI Responses API (forced `web_search`) or the Perplexity Sonar API (the Perplexity path is written but not yet run). Saves the full raw response, the answer, the cited URLs and every URL consulted. Resumable. |
| `scripts/extract.py` | Uses an LLM with structured output (no web search) to pull firms, reasons, price figures with units, and the source of each price claim, and classifies every cited domain (firm site, directory, media, government). Saved responses are reused, so re-runs cost nothing; `--rebuild` regenerates `extracted.jsonl` from them without API calls. |
| `scripts/aggregate.py` | Reads `extracted.jsonl` only (no API calls) and writes `company_ranking.csv`, `price_verdicts.csv` and `source_domains.csv` to `data/`. |
| `scripts/build_site_data.py` | Bundles one run into `web/data/audit.json` for the demo site: questions, answer text, cited URLs, consulted domains, extracted firms and prices, and the three tables. Raw API responses are not published. |
| `scripts/check_site.py` | Checks that every page, asset and data file the site links to exists and works under the `/rang-ai/` base path. Runs in CI before deploy. |

LLM extraction varies a little between runs (for example, whether a firm's reason counts as "published prices"), so treat counts of 1–3 with care. The extractor quotes the answer text for every claim, and the pipeline checks the quote exists.

Price verdicts: `correct` (AI range overlaps the reference), `off`, `missed_caveat` (a required warning, such as a site inspection, is missing), `unit_mismatch`.

## Example output

`examples/api_run_2026-11-15/` holds a hand-checked analysis of the November 2026 run. It is the reference that the automated pipeline is checked against. Firm counts (53 firms, 74 mentions) and citation counts (85 cited, 382 consulted) match exactly, and 56 of 60 price verdicts agree. The 4 differences: three answers priced per wall instead of per foot run (the pipeline records them as `unit_mismatch`, the hand check called them correct) and one answer where the extractor picked the wrong price tier. The "reason is a published price" label differs on 4 firms.

## Run it yourself

```bash
pip install -r requirements.txt
cp .env.example .env          # add your OpenAI API key
python scripts/ask.py --engines openai --only R01 --repeats 1   # smoke test
python scripts/ask.py --engines openai                          # full run
python scripts/extract.py
python scripts/aggregate.py
```

Requires Python 3.10+ and an OpenAI API key (`extract.py` uses it too, for a cheap model without web search).

Cost: about USD 0.06 per answer with `gpt-5.4-mini`, mostly web-search calls (about 5 searches per answer). The full run of 75 answers cost roughly USD 4–5; extraction adds a small amount on top.

## Demo site

`web/` is a static site with no build step and no API keys: two pages (`index.html`, `explore.html`), a few scripts, and one data file. To rebuild the data after a new run and preview locally:

```bash
python scripts/build_site_data.py        # data/ -> web/data/audit.json
python scripts/check_site.py web
python -m http.server -d web 8000         # open http://localhost:8000/
```

Pushing to `main` deploys it via GitHub Actions. The answer text is rendered with [marked](https://github.com/markedjs/marked) and sanitised with [DOMPurify](https://github.com/cure53/DOMPurify), both vendored in `web/vendor/`.

## Repository layout

```
questions/   buyer questions with reference price ranges (Singapore renovation)
scripts/     ask.py, extract.py, aggregate.py
examples/    sanitised results from the November 2026 run
truth/       quote truth sources per client (not committed)
data/        raw answers and generated CSVs (not committed, except domain_classes.json)
web/         the static demo site (plain HTML/CSS/JS, deployed to GitHub Pages by .github/workflows/pages.yml)
CLAUDE.md    project brief used when building with Claude Code
```

The reference prices are compiled from public 2026 renovation cost guides for a fictional demo firm; they are not any real company's quote.

## Next steps

- `score.py` and `report.py`: a one-page audit report per business.
- A sample truth-source page (static HTML, JSON-LD, `llms.txt`) for the demo firm.
- Audit ten real renovation firms without published prices, then re-test after they publish to see whether recommendations change.

## About

Built by a quantity surveyor moving into AI and business analysis. Knowing how conditional quotes are put together is what the "write the truth source" step depends on. Built with Claude Code; see `CLAUDE.md` for the working brief.
