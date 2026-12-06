"""Bundle one audit run into a single JSON file for the static demo site (web/).

Reads only local files written by ask.py / extract.py / aggregate.py; no API calls.

    python scripts/build_site_data.py                      # reads data/, writes web/data/audit.json
    python scripts/build_site_data.py --data-dir ../other/data

What is published: the question bank, each answer's text, the URLs it cited, the
domains it consulted, the firms and prices pulled out by extract.py, and the three
aggregate tables. What is not: raw API responses (response ids, usage, request
settings) and local file paths.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_FILE = ROOT / "questions" / "renovation_sg.csv"
REFERENCE_DIR = ROOT / "examples" / "api_run_2026-11-15"
OUT_FILE = ROOT / "web" / "data" / "audit.json"

LEGAL_SUFFIX = re.compile(r"\s*\b(pte\.?\s*ltd\.?|private limited|llp)\b\.?$", re.I)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def clean_url(url: str) -> str:
    """Drop the utm_source=openai tag the API appends; keep everything else."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "utm_source"]
    return urlunsplit(parts._replace(query=urlencode(query)))


def domain_of(url: str | None) -> str | None:
    if not url:
        return None
    host = urlsplit(url).hostname or ""
    return host[4:] if host.startswith("www.") else host or None


def num(x: str) -> float | None:
    return float(x) if x not in ("", None) else None


def build(data_dir: Path) -> dict:
    questions = read_csv(QUESTIONS_FILE)
    answers = read_jsonl(data_dir / "answers.jsonl")
    extracted = {(r["qid"], int(r["repeat"])): r for r in read_jsonl(data_dir / "extracted.jsonl")}
    classes = json.loads((data_dir / "domain_classes.json").read_text(encoding="utf-8"))
    verdicts = {(r["qid"], int(r["repeat"])): r for r in read_csv(data_dir / "price_verdicts.csv")}
    ranking = read_csv(data_dir / "company_ranking.csv")
    domains = read_csv(data_dir / "source_domains.csv")
    ref_verdicts = {(r["qid"], int(r["repeat"])): r for r in read_csv(REFERENCE_DIR / "price_verdicts.csv")}

    out_answers = []
    for a in sorted(answers, key=lambda r: (r["qid"], int(r["repeat"]))):
        key = (a["qid"], int(a["repeat"]))
        ex = extracted.get(key, {})
        cited = [{"url": clean_url(c["url"]), "title": c.get("title") or "", "domain": domain_of(c["url"])}
                 for c in a.get("citations") or [] if c.get("url")]
        consulted = Counter(domain_of(s.get("url")) for s in a.get("sources") or [] if s.get("url"))
        firms, seen = [], {}
        for c in ex.get("companies", []):
            if c["kind"] != "firm" or not c["recommended"] or not c["name_key"]:
                continue
            k = c["name_key"].replace(" ", "")
            item = {
                "name": LEGAL_SUFFIX.sub("", c["name"]).strip(),
                "key": k,
                "reason": c["reason"],
                "price_reason": bool(c["reason_mentions_published_prices"]),
                "price_source": c["price_source"],
                "domains": c.get("citation_domains", []),
            }
            if k in seen:  # keep one entry per firm; prefer the one that cites price
                if item["price_reason"] and not firms[seen[k]]["price_reason"]:
                    firms[seen[k]] = item
                continue
            seen[k] = len(firms)
            firms.append(item)
        rec = {
            "qid": a["qid"],
            "repeat": int(a["repeat"]),
            "answer": a["answer"],
            "citations": cited,
            "consulted": [{"domain": d, "n": n} for d, n in consulted.most_common()],
            "firms": firms,
        }
        if a["qid"].startswith("P"):
            v = verdicts.get(key, {})
            ref = ref_verdicts.get(key, {})
            rec["price"] = {
                "ai_low": num(v.get("ai_low", "")),
                "ai_high": num(v.get("ai_high", "")),
                "verdict": v.get("verdict"),
                "note": v.get("note", ""),
                "hand_verdict": ref.get("verdict"),
                "caveat_required": ex.get("caveat_required"),
                "caveat_mentioned": ex.get("caveat_mentioned"),
            }
        out_answers.append(rec)

    # Recommendation summary per question (firm mentions, how many cite price, where from).
    rec_summary = {}
    firm_answers: dict[str, set] = defaultdict(set)
    firm_names: dict[str, Counter] = defaultdict(Counter)
    for r in out_answers:
        if not r["qid"].startswith("R"):
            continue
        s = rec_summary.setdefault(r["qid"], {"mentions": 0, "citing_price": 0, "sources": Counter(),
                                              "per_repeat": []})
        s["mentions"] += len(r["firms"])
        s["citing_price"] += sum(f["price_reason"] for f in r["firms"])
        s["sources"].update(f["price_source"] or "unknown" for f in r["firms"] if f["price_reason"])
        s["per_repeat"].append(sorted(f["key"] for f in r["firms"]))
        for f in r["firms"]:
            firm_answers[f["key"]].add((r["qid"], r["repeat"]))
            firm_names[f["key"]][f["name"]] += 1
    for qid, s in rec_summary.items():
        sets = [set(x) for x in s.pop("per_repeat")]
        union = set().union(*sets) if sets else set()
        s["distinct_firms"] = len(union)
        s["in_all_repeats"] = len(set.intersection(*sets)) if sets and union else 0
        s["sources"] = dict(s["sources"])

    counts = Counter(len(v) for v in firm_answers.values())
    rec_answers = [r for r in out_answers if r["qid"].startswith("R")]
    instability = {
        "distinct_firms": len(firm_answers),
        "firm_mentions": sum(len(v) for v in firm_answers.values()),
        "named_once": counts.get(1, 0),
        "named_2_plus": sum(n for k, n in counts.items() if k >= 2),
        "histogram": {str(k): counts[k] for k in sorted(counts)},
        "recommend_answers": len(rec_answers),
    }

    verdict_counts = Counter(r["price"]["verdict"] for r in out_answers if "price" in r)
    hand_counts = Counter(r["verdict"] for r in ref_verdicts.values())

    cited_rec = sum(int(d["cited_recommend"]) for d in domains)
    consulted_rec = sum(int(d["consulted_recommend"]) for d in domains)
    cited_all = sum(int(d["cited_all"]) for d in domains)
    consulted_all = sum(int(d["consulted_all"]) for d in domains)
    class_share = Counter()
    for d in domains:
        class_share[d["class"]] += int(d["cited_recommend"])

    first = answers[0]
    return {
        "meta": {
            "run_date": first.get("run_date"),
            "engine": first.get("engine"),
            "model": first.get("model"),
            "answers": len(answers),
            "questions": len(questions),
            "repeats": max(int(a["repeat"]) for a in answers),
            "location": "SG",
        },
        "questions": [
            {"id": q["id"], "type": q["type"], "question": q["question"],
             "ref_low": num(q["ref_low"]), "ref_high": num(q["ref_high"]),
             "ref_unit": q["ref_unit"], "rule": q["rule"]}
            for q in questions
        ],
        "answers": out_answers,
        "recommend_summary": dict(sorted(rec_summary.items())),
        "instability": instability,
        "verdicts": {"pipeline": dict(verdict_counts), "hand_checked": dict(hand_counts)},
        "ranking": [
            {"company": r["company"], "mentions": int(r["mentions_out_of_15_answers"]),
             "questions": r["questions"].split(), "citing_price": int(r["mentions_citing_price"]),
             "price_source": r["price_source"]}
            for r in ranking
        ],
        "domains": [
            {"domain": d["domain"], "class": d["class"],
             **{k: int(d[k]) for k in ("cited_recommend", "consulted_recommend", "cited_all", "consulted_all")}}
            for d in domains
        ],
        "domain_totals": {"cited_recommend": cited_rec, "consulted_recommend": consulted_rec,
                          "cited_all": cited_all, "consulted_all": consulted_all,
                          "cited_recommend_by_class": dict(class_share)},
        "domain_classes": {d: c for d, c in classes.items()},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--out", type=Path, default=OUT_FILE)
    args = ap.parse_args()
    site = build(args.data_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    m, i = site["meta"], site["instability"]
    print(f"wrote {args.out.relative_to(ROOT)} ({args.out.stat().st_size // 1024} KB): "
          f"{m['answers']} answers, {i['distinct_firms']} firms, verdicts {site['verdicts']['pipeline']}")


if __name__ == "__main__":
    main()
