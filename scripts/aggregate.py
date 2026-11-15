"""
aggregate.py - turn data/extracted.jsonl into the week-1 tables (CSV, in data/).

    python scripts/aggregate.py

Outputs (same columns as examples/api_run_2026-11-15/, plus the extras noted):
    data/company_ranking.csv   firms named in the recommendation answers
                               (+ price_source: where the price information came from)
    data/price_verdicts.csv    every price answer: AI range vs the question bank's reference range
    data/source_domains.csv    every cited/consulted domain with its class (firm_site, directory, ...)

Reads only from disk; makes no API calls. If a column named `engine` is present, more than one
engine is in the data; with a single engine it is left out to match the example files.

Verdicts for price answers (the one `is_primary` figure of the answer is compared):
    correct        ranges overlap and any required caveat is present
    off            ranges do not overlap
    missed_caveat  ranges overlap but the rule requires a caveat ("must mention ...") that is missing
    unit_mismatch  no figure in the reference unit (months/days are converted to weeks, per sq m to
                   per sq ft), so the answer is recorded, not marked wrong
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from extract import ANSWERS_FILE, DOMAIN_FILE, EXTRACTED_FILE, QUESTIONS_FILE, REF_UNIT_CODE, ROOT, SCHEMA_VERSION
from extract import domain_of, key_of

OUT_DIR = ROOT / "data"
WEEKS_PER = {"weeks": 1.0, "months": 52 / 12, "days": 1 / 7}
SQ_FT_PER_SQ_M = 10.7639
LEGAL_SUFFIX = re.compile(r"\s*\b(pte\.?\s*ltd\.?|llp|private limited)\s*$", re.I)


def load_extracted() -> list[dict]:
    if not EXTRACTED_FILE.exists():
        raise SystemExit(f"{EXTRACTED_FILE} not found. Run scripts/extract.py first.")
    latest: dict[str, dict] = {}
    for line in EXTRACTED_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("schema_version") == SCHEMA_VERSION:
                latest[key_of(r)] = r  # a later record for the same answer replaces the earlier one
    return list(latest.values())


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    # utf-8-sig so Excel on Windows opens it correctly
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path.relative_to(ROOT)}  ({len(rows)} rows)")


def with_engine(fields: list[str], rows: list[dict]) -> list[str]:
    return (["engine"] + fields) if len({r["engine"] for r in rows}) > 1 else fields


# ---------------------------------------------------------------- company ranking


def company_ranking(extracted: list[dict]) -> list[dict]:
    out: list[dict] = []
    for engine in sorted({r["engine"] for r in extracted}):
        answers = [r for r in extracted if r["engine"] == engine and r["qtype"] == "recommend"]
        total = len(answers)
        # firm -> {answer id -> (recommended in it, price reason, price source)}
        firms: dict[str, dict] = defaultdict(lambda: {"names": Counter(), "answers": {}})
        for r in answers:
            ans_id = (r["qid"], r["repeat"])
            for c in r["companies"]:
                if c["kind"] != "firm" or not c["recommended"] or not c["name_key"]:
                    continue
                f = firms[c["name_key"].replace(" ", "")]
                f["names"][c["name"]] += 1
                prev = f["answers"].get(ans_id)
                if prev is None or (c["reason_mentions_published_prices"] and not prev["price"]):
                    f["answers"][ans_id] = {"price": c["reason_mentions_published_prices"],
                                            "source": c["price_source"]}
        for f in firms.values():
            ids = f["answers"]
            sources = Counter(v["source"] for v in ids.values() if v["price"])
            name = LEGAL_SUFFIX.sub("", f["names"].most_common(1)[0][0]).strip()
            out.append({
                "engine": engine,
                "company": name,
                f"mentions_out_of_{total}_answers": len(ids),
                "questions": " ".join(sorted({q for q, _ in ids})),
                "mentions_citing_price": sum(v["price"] for v in ids.values()),
                "price_source": "; ".join(f"{s} x{n}" for s, n in sources.most_common()),
                "_n": len(ids),
            })
    out.sort(key=lambda x: (x["engine"], -x["_n"], x["company"].lower()))
    for row in out:
        del row["_n"]
    return out


# ---------------------------------------------------------------- price verdicts


def to_ref_unit(value: float | None, unit: str, ref_code: str) -> float | None:
    if value is None:
        return None
    if ref_code == "weeks" and unit in WEEKS_PER:
        return value * WEEKS_PER[unit]
    if ref_code == "per_sq_ft" and unit == "per_sq_m":
        return value / SQ_FT_PER_SQ_M
    return value


def comparable(unit: str, ref_code: str) -> bool:
    return unit == ref_code or (ref_code == "weeks" and unit in WEEKS_PER) \
        or (ref_code == "per_sq_ft" and unit == "per_sq_m")


def fmt_price(p: dict) -> str:
    lo = "" if p["low"] is None else f"{p['low']:g}"
    hi = "" if p["high"] is None else f"{p['high']:g}"
    return f"{lo} {p['unit']}" if lo == hi else f"{lo}-{hi} {p['unit']}"


def num(x: float | None) -> str:
    return "" if x is None else str(round(float(x), 2))


def price_verdicts(extracted: list[dict], questions: list[dict]) -> list[dict]:
    bank = {q["id"]: q for q in questions if q["type"] == "price"}
    unknown = {q["ref_unit"] for q in bank.values()} - set(REF_UNIT_CODE)
    if unknown:
        raise SystemExit(f"Unmapped ref_unit values in the question bank: {sorted(unknown)}")

    rows = []
    for r in sorted((r for r in extracted if r["qtype"] == "price"),
                    key=lambda r: (r["engine"], r["qid"], r["repeat"])):
        q = bank[r["qid"]]
        ref_code = REF_UNIT_CODE[q["ref_unit"]]
        ref_low, ref_high = float(q["ref_low"]), float(q["ref_high"])
        money_ok = lambda p: ref_code == "weeks" or p["currency"].upper() in ("SGD", "S$", "$")
        usable = [p for p in r["prices"] if money_ok(p) and comparable(p["unit"], ref_code)
                  and not (p["low"] is None and p["high"] is None)]
        primary = [p for p in usable if p["is_primary"]] or [p for p in usable if p["is_headline"]]
        note: list[str] = []
        ai_low = ai_high = None
        if primary:
            p = primary[0]
            ai_low = to_ref_unit(p["low"], p["unit"], ref_code)
            ai_high = to_ref_unit(p["high"], p["unit"], ref_code)
            lo, hi = (0.0 if ai_low is None else ai_low), (math.inf if ai_high is None else ai_high)
            overlap = hi >= ref_low and lo <= ref_high
            if p["unit"] != ref_code:
                note.append(f"converted from {p['unit']}")
            if not p["is_primary"]:
                note.append("no primary figure marked; used first headline figure")
            others = [fmt_price(x) for x in r["prices"] if x["is_headline"] and x is not p]
            if others:
                note.append("other headline figures: " + " | ".join(others[:4]))
            caveat_missing = bool(r["caveat_required"]) and not r["caveat_mentioned"]
            if not overlap:
                verdict = "off"
                note.insert(0, "below reference" if hi < ref_low else "above reference")
            elif caveat_missing:
                verdict = "missed_caveat"
                note.insert(0, f"range overlaps, but no mention of {r['caveat_required']}")
            else:
                verdict = "correct"
                if r["caveat_required"]:
                    note.insert(0, f"mentions {r['caveat_required']}")
        else:
            verdict = "unit_mismatch"
            other = [fmt_price(x) for x in r["prices"] if x["is_headline"]] or \
                    [fmt_price(x) for x in r["prices"]][:3]
            note.append(f"no figure in {q['ref_unit']}; " + ("headline: " + " | ".join(other) if other
                                                            else "no price given"))
            if r["caveat_required"]:
                note.append(("mentions " if r["caveat_mentioned"] else "no mention of ") + r["caveat_required"])
        rows.append({
            "engine": r["engine"], "qid": r["qid"], "repeat": r["repeat"],
            "ref_low": float(q["ref_low"]), "ref_high": float(q["ref_high"]),
            "ai_low": num(ai_low), "ai_high": num(ai_high),
            "verdict": verdict, "note": "; ".join(note),
        })
    return rows


VERDICT_FIELDS = ["qid", "repeat", "ref_low", "ref_high", "ai_low", "ai_high", "verdict", "note"]


# ---------------------------------------------------------------- source domains


def source_domains(answers: list[dict], classes: dict[str, str]) -> list[dict]:
    """URL-level counts per domain, over all answers and over the recommendation answers only."""
    stat: dict[str, Counter] = defaultdict(Counter)
    for a in answers:
        for field, name in (("citations", "cited"), ("sources", "consulted")):
            for item in a.get(field) or []:
                d = domain_of(item.get("url"))
                if not d:
                    continue
                stat[d][f"{name}_all"] += 1
                if a["qtype"] == "recommend":
                    stat[d][f"{name}_recommend"] += 1
    rows = [{"domain": d, "class": classes.get(d, "unclassified"), **{k: c[k] for k in SOURCE_COUNTS}}
            for d, c in stat.items()]
    rows.sort(key=lambda r: (-r["cited_recommend"], -r["cited_all"], -r["consulted_recommend"], r["domain"]))
    return rows


SOURCE_COUNTS = ["cited_recommend", "consulted_recommend", "cited_all", "consulted_all"]
SOURCE_FIELDS = ["domain", "class"] + SOURCE_COUNTS


# ---------------------------------------------------------------- main


def main() -> None:
    extracted = load_extracted()
    with QUESTIONS_FILE.open(encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f))

    ranking = company_ranking(extracted)
    rank_fields = [k for k in ranking[0] if k != "engine"]
    write_csv(OUT_DIR / "company_ranking.csv", with_engine(rank_fields, ranking), ranking)

    verdicts = price_verdicts(extracted, questions)
    write_csv(OUT_DIR / "price_verdicts.csv", with_engine(VERDICT_FIELDS, verdicts), verdicts)

    answers = [json.loads(l) for l in ANSWERS_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    classes = json.loads(DOMAIN_FILE.read_text(encoding="utf-8")) if DOMAIN_FILE.exists() else {}
    write_csv(OUT_DIR / "source_domains.csv", SOURCE_FIELDS, source_domains(answers, classes))

    # ---- console summary
    for engine in sorted({r["engine"] for r in verdicts}):
        c = Counter(r["verdict"] for r in verdicts if r["engine"] == engine)
        print(f"\n{engine} price answers ({sum(c.values())}): " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    per_q: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    sources: dict[str, Counter] = defaultdict(Counter)
    for r in extracted:
        if r["qtype"] != "recommend":
            continue
        seen: dict[str, tuple[bool, str | None]] = {}
        for c in r["companies"]:
            if c["kind"] == "firm" and c["recommended"]:
                k = c["name_key"].replace(" ", "")
                if k not in seen or (c["reason_mentions_published_prices"] and not seen[k][0]):
                    seen[k] = (c["reason_mentions_published_prices"], c["price_source"])
        per_q[r["qid"]][0] += len(seen)
        per_q[r["qid"]][1] += sum(v[0] for v in seen.values())
        for price, src in seen.values():
            if price:
                sources[r["qid"]][src] += 1
    print("\nmentions citing price / mentions (and where the price information came from):")
    for qid, (n, p) in sorted(per_q.items()):
        print(f"  {qid}: {p}/{n}  " + ", ".join(f"{s} {c}" for s, c in sources[qid].most_common()))


if __name__ == "__main__":
    main()
