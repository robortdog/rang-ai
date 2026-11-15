# API run, 2026-11-15

Model `gpt-5.4-mini` via the OpenAI Responses API with `web_search` (`tool_choice: required`, location SG).
25 questions x 3 repeats = 75 answers. Total cost about USD 4-5, mostly web-search calls (~5 searches per answer).

These results were produced by hand-checked analysis and serve as the **reference output** for `scripts/extract.py`:
its results should broadly match these files.

| file | content |
|---|---|
| `company_ranking.csv` | companies named in the 15 recommendation answers, times named, which questions, how many mentions gave price as the reason |
| `price_verdicts.csv` | 60 price answers: headline range vs reference range, verdict, note |

## Findings

**Price answers.** 56 of 60 overlap the reference range, 3 miss a required caveat (P09 rewiring never mentions a site inspection), 1 is off (P13 painting skews low). Answers to the same question vary a lot between repeats (P09: 3,000-5,000 vs 6,000-15,000).

**Recommendation answers.** Price drives recommendations only when the buyer mentions a budget:

| question | mentions citing price | main sources cited |
|---|---|---|
| R01 4-room resale, no budget | 1 / 17 | review platforms (Hometrust, Terris) |
| R02 BTO designer under $50,000 | 11 / 13 | budget ranges on Hometrust company profiles |
| R03 transparent pricing | 29 / 29 | the firms' own package and pricing pages (29 of 32 citations) |
| R04 built-in wardrobes | 0 / 15 | in-house workshop, accreditations |
| R05 bathroom contractor | no firms named | licensing rules only |

- 53 distinct firms were named; only 14 appeared in 2 or more answers. Single runs are not meaningful.
- hometrust.sg was the most cited site (19 of 85 citations). 382 URLs were consulted, 85 cited.
- The API differs from the ChatGPT web app: for R05 the web app named 3 firms with a map; the API named none.

## Notes for extract.py

- Answers often give a per-unit price first (per sq ft, per foot run, per wall) and the whole-flat total later. Compare like with like and record unit mismatches instead of marking them wrong.
- For each recommended firm, record where the price information came from: the firm's own site or a directory profile (Hometrust, Qanvast, etc.).
