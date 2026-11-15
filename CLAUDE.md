# Rang AI — "Make AI Get You Right"

Project brief for Claude Code. Read this before starting any work.

**Language:** the project owner prefers to talk in Chinese. Reply to him in Chinese, but keep all code, comments, CLI output, commit messages and documentation in English (this repo is a public portfolio piece).

## One-line summary

Help service businesses with conditional pricing (first vertical: home renovation in Singapore) publish an AI-readable "quote truth source", then regularly check how ChatGPT, Perplexity and other AI assistants answer buyer questions: do they describe the business correctly, and do they recommend it at all? If not, tell the owner what to fix.

Three steps: **Write** (truth source) → **Check** (audit) → **Fix** (recommendations).

## What we have learned so far (2026-11-15)

A first manual audit (25 questions in the ChatGPT web app, 10 in the Perplexity web app) found:

1. **AI gets industry-level prices mostly right.** On price questions, ChatGPT overlapped the reference range in 18 of 20 answers and Perplexity in 8 of 10. "AI gets your price wrong" is not a strong selling point.
2. **For budget-led recommendation questions, AI recommends firms that publish their prices.** All 4 firms recommended for "interior designer for a BTO under $50,000" were cited with published prices. Asked "which companies have transparent pricing" (R03), ChatGPT said it only considered firms that publish prices online; this is circular evidence (the question asks for it), so the 4 firms in R02 are the main evidence. Overall, 7 of 9 firms recommended in these two questions were cited for published prices.
3. **Firms without published prices only appear through ratings** (Qanvast, Google Maps).
4. **The ChatGPT web app already shows renovation-company ads** under price answers.

Positioning: **"AI recommends competitors who publish their prices — not you."** We sell help deciding what to publish and how, plus evidence that AI starts mentioning the business. Monitoring is how we prove the result, not the product itself.

Competitors (LLMClicks, the "AI Brand Accuracy" actor on Apify, Ahrefs) already check whether AI gets facts wrong, cheaply. Our difference is the **Write** step: turning conditional quote rules into a truth source, which draws on the owner's quantity-surveying background.

Limitations: one run per question, free ChatGPT tier, map results may reflect the tester's location, and "publishing prices leads to recommendations" is a correlation, not yet causation.

### API run (2026-11-15, gpt-5.4-mini, 25 questions x 3)

Full results and the reference output for `extract.py` are in `examples/api_run_2026-11-15/`.

5. **Price drives recommendations only when the buyer mentions a budget.** Mentions citing price: R01 (no budget) 1/17, R02 (under $50,000) 11/13, R03 (transparent pricing) 29/29, R04 (wardrobes) 0/15. Without a budget, AI goes by reviews. **R02 is the primary evidence.** The question names a budget but not prices, so a firm being recommended for its published prices is a finding. **R03 is circular evidence:** it asks for transparent pricing, so 29/29 only shows the AI answered the question as asked. Do not cite R03 as proof in sales material or reports; mention it only as context.
6. **Price information does not have to be on the firm's own site.** For R02 the prices came mainly from Hometrust company profiles (budget ranges). For R03, 29 of 32 citations were the firms' own package/pricing pages. hometrust.sg was the most cited site overall (19 of 85).
7. **Recommendation lists are unstable.** 53 firms named; only 14 appeared in 2+ answers. Always report over repeated runs.
8. **API and web app differ.** R05 (bathroom): web app named 3 firms with a map; API named none.

So fix recommendations are, from easiest to hardest: (1) complete directory profiles (Hometrust, Qanvast) with budget ranges and project prices; (2) add a package or pricing page to the firm's site; (3) build reviews on review platforms.

Cost note: each answer triggered ~5 web searches. At USD 10 per 1,000 searches, searches are most of the cost (~USD 0.06 per answer with gpt-5.4-mini). Use `--repeats 1` for price questions when budget is tight.

## Goals

### First 90 days
- Weeks 1–2: audit script works; audit 10 renovation firms; produce a sample report. Gate: ≥3 firms willing to talk, ≥1 willing to trial.
- Weeks 3–4: 3 pilot clients, truth-source template, first round of fixes.
- Month 2: weekly automated audits, first paid subscription.
- Month 3: decide to double down or pivot based on revenue and retention.

### Out of scope for now
- **No web app, login or payments.** The first two months are "service + scripts"; reports go straight to owners.
- No SaaS vertical (others already cover it). Service businesses only.
- **No browser automation of consumer AI apps at scale** (ChatGPT etc.). It can break their terms of service and is fragile. Use official APIs for volume; take a few manual screenshots per client for sales evidence.

## Repository layout

```
rang-ai/
  CLAUDE.md              this file
  .env                   API keys (never committed; see .env.example)
  requirements.txt
  questions/
    renovation_sg.csv    question bank: price P01–P20, recommendation R01–R05
  truth/                 one truth source (YAML) per client; first one is a fictional demo firm
  scripts/
    ask.py               ask AI the questions, save raw answers   <- v1 done
    extract.py           pull prices, company names, cited sources, caveats <- week 1, done
    aggregate.py         company ranking, price verdicts, source domains (CSV) <- week 1, done
    score.py             compare with the truth source, give verdicts <- week 2
    report.py            build the HTML audit report             <- week 2
  site/                  truth-source page template (static HTML + JSON-LD + llms.txt)
  data/
    raw/<date>/<engine>/ full raw API response for every call (JSON)
    answers.jsonl        normalised answers, one per line
    extracted.jsonl, domain_classes.json, company_ranking.csv, price_verdicts.csv, source_domains.csv
                         outputs of extract.py / aggregate.py (domain_classes.json is hand-editable)
  reports/               generated audit reports
  examples/              sanitised sample outputs for the public repo
```

## Data formats

### questions/*.csv
| column | meaning |
|---|---|
| id | P01 (price), R01 (recommendation) |
| type | price / recommend |
| question | the exact English question to ask |
| ref_low, ref_high | reference range for price questions (SGD); empty for recommendations |
| ref_unit | unit of the reference range |
| rule | matching quote rule or note |

### data/answers.jsonl (output of ask.py, one record per line)
```json
{"run_id": "2026-11-15T10-30-00", "engine": "openai", "model": "...", "qid": "R01",
 "repeat": 1, "question": "...", "answer": "full answer text",
 "citations": [{"url": "...", "title": "..."}], "sources": [{"url": "...", "title": "..."}],
 "error": null, "raw_path": "data/raw/..."}
```
- `citations`: URLs actually cited in the answer.
- `sources`: every URL consulted during search (OpenAI, via `include: ["web_search_call.action.sources"]`), usually more than the citations. A firm's site that was consulted but not cited is a key lead for fix recommendations.
- OpenAI calls use `tool_choice: "required"` by default, so every answer is grounded in a search.

## Week 1 tasks

1. ~~Get ask.py running.~~ Done: 75 answers in `data/answers.jsonl` (2026-11-15).
2. **Write extract.py.** Read `answers.jsonl` and use an LLM with structured output (cheap model, e.g. gpt-5.4-mini, no web search) to pull from each answer:
   - company names mentioned (normalise case and spelling; ignore generic advice such as "a PUB-licensed plumber")
   - why each company was mentioned, whether the reason refers to prices or packages, and **where that price information came from**: the firm's own site or a directory (Hometrust, Qanvast, etc.), judged from the citation URL next to the mention
   - for price questions: the headline range and its **unit** (whole flat, per sq ft, per foot run, per wall, per point, weeks). Answers often give a per-unit price first and the whole-flat total later; prefer the figure in the same unit as the question's `ref_unit`
   - domains of cited and consulted sources, each classed as firm site or directory/media/government
   Write the results to `data/extracted.jsonl`. Cache LLM results so re-runs do not pay again.
3. **Build the outputs.**
   - `data/company_ranking.csv`: by company, times named, which questions, mentions citing price, price source.
   - `data/price_verdicts.csv`: per price answer, AI range vs reference range, verdict (`correct` if ranges overlap, `off` otherwise, `missed_caveat` when the rule column requires a caveat that is missing, `unit_mismatch` when units differ and no comparable figure exists).
   - Check against `examples/api_run_2026-11-15/`: totals should broadly match (56/60 price answers correct; R02 11/13 and R01 1/17 mentions citing price). Explain any large differences.
4. **Add Perplexity** once a Sonar API key is available, and compare the two engines.
5. List 10 renovation firms to audit in person (prefer firms without published prices on their website).

## Coding conventions

- Python 3.10+, as few dependencies as possible (currently only `requests`).
- Always save the full raw response. Later steps read from disk and never call the API again (cheaper, and auditable).
- Every script must be resumable: skip results that already exist.
- Ask each question several times (default 3). Reports show proportions, never a single run.
- API answers can differ from what users see in the consumer apps (ads, maps, personalisation). Reports must say the data comes from the API.

## Security

- API keys live only in `.env`. Never commit, print or log them.
- Client quote material is confidential. Keep it in `truth/` and out of any public repo.
- Nothing in a truth source is published until the client confirms it can be public.
