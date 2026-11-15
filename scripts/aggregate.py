"""
aggregate.py - turn data/extracted.jsonl into the two week-1 tables (CSV, in data/).

    python scripts/aggregate.py

Outputs:
    data/company_ranking.csv        who shows up in recommendation answers, per engine
    data/price_check_answers.csv    every price answer vs. the question bank's reference range
    data/price_check_questions.csv  the same, rolled up per question

Reads only from disk; makes no API calls.

How price answers are judged
    - Only figures the extractor marked as the headline answer, in the same unit as the reference
      range, are compared (months/days are converted to weeks, per sq m to per sq ft).
    - "overlap" counts like the manual audit of 2026-11-15: the answer's range touches the reference
      range. "within" is stricter: every compared headline figure lies inside it.
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from extract import EXTRACTED_FILE, REF_UNIT_CODE, ROOT

QUESTIONS_FILE = ROOT / "questions" / "renovation_sg.csv"
OUT_DIR = ROOT / "data"

WEEKS_PER = {"weeks": 1.0, "months": 52 / 12, "days": 1 / 7}
SQ_FT_PER_SQ_M = 10.7639
LEGAL_SUFFIX = re.compile(r"\s*\b(pte\.?\s*ltd\.?|llp|private limited)\s*$", re.I)


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"{path} not found. Run scripts/extract.py first.")
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    # utf-8-sig so Excel on Windows opens it correctly
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path.relative_to(ROOT)}  ({len(rows)} rows)")


def pct(n: int, d: int) -> str:
    return f"{n / d:.0%}" if d else ""


# ---------------------------------------------------------------- company ranking


def company_ranking(extracted: list[dict]) -> list[dict]:
    rec_answers = [r for r in extracted if r["qtype"] == "recommend"]
    price_answers = [r for r in extracted if r["qtype"] == "price"]
    engines = sorted({r["engine"] for r in extracted})
    out: list[dict] = []

    for engine in engines:
        total = sum(1 for r in rec_answers if r["engine"] == engine)
        stats: dict[str, dict] = defaultdict(lambda: {
            "names": Counter(), "answers": set(), "qids": Counter(), "price_answers": set(),
            "tags": Counter(), "price_reason": None, "mentions_price_qs": set(),
        })
        for r in rec_answers:
            if r["engine"] != engine:
                continue
            ans_id = (r["qid"], r["repeat"])
            for c in r["companies"]:
                if c["kind"] != "firm" or not c["recommended"] or not c["name_key"]:
                    continue
                s = stats[c["name_key"].replace(" ", "")]
                s["names"][c["name"]] += 1
                if ans_id not in s["answers"]:  # count a firm once per answer
                    s["answers"].add(ans_id)
                    s["qids"][r["qid"]] += 1
                    s["tags"].update(set(c["reason_tags"]))
                    if c["reason_mentions_published_prices"]:
                        s["price_answers"].add(ans_id)
                        s["price_reason"] = s["price_reason"] or c["reason"]
        for r in price_answers:  # firms named in price answers, for context
            if r["engine"] != engine:
                continue
            for c in r["companies"]:
                if c["kind"] == "firm" and c["name_key"].replace(" ", "") in stats:
                    stats[c["name_key"].replace(" ", "")]["mentions_price_qs"].add((r["qid"], r["repeat"]))

        rows = []
        for key, s in stats.items():
            n = len(s["answers"])
            rows.append({
                "engine": engine,
                "company": LEGAL_SUFFIX.sub("", s["names"].most_common(1)[0][0]).strip(),
                "recommended_in_answers": n,
                "total_recommend_answers": total,
                "share_of_answers": pct(n, total),
                "distinct_questions": len(s["qids"]),
                "questions": "; ".join(f"{q}x{c}" for q, c in sorted(s["qids"].items())),
                "answers_citing_published_prices": len(s["price_answers"]),
                "share_citing_published_prices": pct(len(s["price_answers"]), n),
                "reason_tags": "; ".join(f"{t}x{c}" for t, c in s["tags"].most_common()),
                "price_reason_example": s["price_reason"] or "",
                "also_named_in_price_answers": len(s["mentions_price_qs"]),
            })
        rows.sort(key=lambda x: (-x["recommended_in_answers"], -x["distinct_questions"],
                                 -x["answers_citing_published_prices"], x["company"].lower()))
        for i, row in enumerate(rows, 1):
            row["rank"] = i
        out.extend(rows)
    return out


RANK_FIELDS = ["engine", "rank", "company", "recommended_in_answers", "total_recommend_answers",
               "share_of_answers", "distinct_questions", "questions", "answers_citing_published_prices",
               "share_citing_published_prices", "reason_tags", "price_reason_example",
               "also_named_in_price_answers"]


# ---------------------------------------------------------------- price check


def to_ref_unit(value: float | None, unit: str, ref_code: str) -> float | None:
    """Convert a figure into the reference unit; None if the units cannot be compared."""
    if value is None:
        return None
    if ref_code == "weeks" and unit in WEEKS_PER:
        return value * WEEKS_PER[unit]
    if ref_code == "per_sq_ft" and unit == "per_sq_m":
        return value / SQ_FT_PER_SQ_M
    return value if unit == ref_code else None


def comparable(unit: str, ref_code: str) -> bool:
    return unit == ref_code or (ref_code == "weeks" and unit in WEEKS_PER) \
        or (ref_code == "per_sq_ft" and unit == "per_sq_m")


def judge(figures: list[tuple[float, float]], ref_low: float, ref_high: float) -> str:
    inside = [lo >= ref_low and hi <= ref_high for lo, hi in figures]
    touching = [hi >= ref_low and lo <= ref_high for lo, hi in figures]
    if all(inside):
        return "within"
    if any(touching):
        return "overlap"
    return "below" if all(hi < ref_low for _, hi in figures) else \
        "above" if all(lo > ref_high for lo, _ in figures) else "outside"


def price_check(extracted: list[dict], questions: list[dict]) -> tuple[list[dict], list[dict]]:
    bank = {q["id"]: q for q in questions if q["type"] == "price"}
    unknown = {q["ref_unit"] for q in bank.values()} - set(REF_UNIT_CODE)
    if unknown:
        raise SystemExit(f"Unmapped ref_unit values in the question bank: {sorted(unknown)}")

    per_answer: list[dict] = []
    for r in sorted((r for r in extracted if r["qtype"] == "price"), key=lambda r: (r["engine"], r["qid"], r["repeat"])):
        q = bank[r["qid"]]
        ref_code = REF_UNIT_CODE[q["ref_unit"]]
        ref_low, ref_high = float(q["ref_low"]), float(q["ref_high"])
        headline = [p for p in r["prices"] if p["is_headline"]
                    and (ref_code == "weeks" or p["currency"].upper() in ("SGD", "S$", "$"))]
        matched = [p for p in headline if comparable(p["unit"], ref_code)]
        figures = []
        for p in matched:
            lo = to_ref_unit(p["low"], p["unit"], ref_code)
            hi = to_ref_unit(p["high"], p["unit"], ref_code)
            if lo is None and hi is None:
                continue
            figures.append((lo if lo is not None else 0.0, hi if hi is not None else math.inf))
        if not headline:
            status = "no_headline_figure"
        elif not figures:
            status = "unit_mismatch"
        else:
            status = judge(figures, ref_low, ref_high)

        def fmt(p: dict) -> str:
            lo = "" if p["low"] is None else f"{p['low']:g}"
            hi = "" if p["high"] is None else f"{p['high']:g}"
            return f"{lo}-{hi} {p['unit']}" if lo != hi else f"{lo} {p['unit']}"

        per_answer.append({
            "engine": r["engine"], "qid": r["qid"], "repeat": r["repeat"], "question": r["question"],
            "ref_low": q["ref_low"], "ref_high": q["ref_high"], "ref_unit": q["ref_unit"],
            "status": status,
            "headline_figures": " | ".join(fmt(p) for p in headline),
            "compared_figures": " | ".join(f"{lo:g}-{'' if math.isinf(hi) else format(hi, 'g')}" for lo, hi in figures),
            "quotes": " | ".join(p["quote"] for p in headline),
            "quotes_verified": all(p["quote_verified"] for p in headline) if headline else "",
        })

    per_question: list[dict] = []
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in per_answer:
        groups[(row["engine"], row["qid"])].append(row)
    for (engine, qid), rows in sorted(groups.items()):
        c = Counter(x["status"] for x in rows)
        n = len(rows)
        hit = c["within"] + c["overlap"]
        usable = n - c["no_headline_figure"] - c["unit_mismatch"]
        q = bank[qid]
        per_question.append({
            "engine": engine, "qid": qid, "question": q["question"],
            "ref_low": q["ref_low"], "ref_high": q["ref_high"], "ref_unit": q["ref_unit"],
            "answers": n, "within": c["within"], "overlap_only": c["overlap"],
            "below": c["below"], "above": c["above"], "outside": c["outside"],
            "no_headline_figure": c["no_headline_figure"], "unit_mismatch": c["unit_mismatch"],
            "overlap_or_within": f"{hit}/{n}",
            "overlap_rate": pct(hit, n),
            "overlap_rate_of_comparable": pct(hit, usable),
            "per_answer_status": " ; ".join(f"#{x['repeat']} {x['status']} [{x['compared_figures']}]" for x in rows),
        })
    return per_answer, per_question


ANSWER_FIELDS = ["engine", "qid", "repeat", "question", "ref_low", "ref_high", "ref_unit", "status",
                 "headline_figures", "compared_figures", "quotes", "quotes_verified"]
QUESTION_FIELDS = ["engine", "qid", "question", "ref_low", "ref_high", "ref_unit", "answers", "within",
                   "overlap_only", "below", "above", "outside", "no_headline_figure", "unit_mismatch",
                   "overlap_or_within", "overlap_rate", "overlap_rate_of_comparable", "per_answer_status"]


def main() -> None:
    extracted = load_jsonl(EXTRACTED_FILE)
    with QUESTIONS_FILE.open(encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f))

    write_csv(OUT_DIR / "company_ranking.csv", RANK_FIELDS, company_ranking(extracted))
    per_answer, per_question = price_check(extracted, questions)
    write_csv(OUT_DIR / "price_check_answers.csv", ANSWER_FIELDS, per_answer)
    write_csv(OUT_DIR / "price_check_questions.csv", QUESTION_FIELDS, per_question)

    for engine in sorted({r["engine"] for r in per_question}):
        rows = [r for r in per_question if r["engine"] == engine]
        n = sum(r["answers"] for r in rows)
        hit = sum(r["within"] + r["overlap_only"] for r in rows)
        print(f"{engine}: {hit}/{n} price answers overlap the reference range "
              f"({sum(r['within'] for r in rows)} fully within)")


if __name__ == "__main__":
    main()
