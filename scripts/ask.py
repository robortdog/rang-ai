"""
ask.py - ask AI assistants the question bank and save their raw answers.

Usage (run from the project root):
    python scripts/ask.py --engines openai --only R01 --repeats 1     # smoke test, one question
    python scripts/ask.py --engines openai --type recommend           # all recommendation questions, 3 repeats
    python scripts/ask.py --engines openai,perplexity                 # every question, both engines
    python scripts/ask.py --dry-run                                   # list the calls without making them

Output:
    data/raw/<date>/<engine>/<qid>_<repeat>.json   full raw API response for each call
    data/answers.jsonl                              normalised answers, one per line

Raw files that already exist are skipped, so an interrupted run can simply be re-run.
To ask the same questions again on the same day, pass a new --run-date label.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_QUESTIONS = ROOT / "questions" / "renovation_sg.csv"
RAW_DIR = ROOT / "data" / "raw"
ANSWERS_FILE = ROOT / "data" / "answers.jsonl"

TIMEOUT_SECONDS = 120
MAX_RETRIES = 3


# ---------------------------------------------------------------- config


def load_env(path: Path) -> None:
    """Read .env without overriding variables already set. No python-dotenv needed."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ[key.strip()] = value.strip().strip('"').strip("'")


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Missing environment variable {name}. Set it in .env (see .env.example).")
    return value


# ---------------------------------------------------------------- question bank


def load_questions(path: Path, only: set[str] | None, qtype: str | None) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if only:
        rows = [r for r in rows if r["id"] in only]
        missing = only - {r["id"] for r in rows}
        if missing:
            sys.exit(f"Question IDs not found in the bank: {', '.join(sorted(missing))}")
    if qtype:
        rows = [r for r in rows if r["type"] == qtype]
    if not rows:
        sys.exit("No questions match the filters.")
    return rows


# ---------------------------------------------------------------- engines


def post_with_retry(url: str, headers: dict, payload: dict) -> dict:
    """POST with backoff on rate limits and server errors."""
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT_SECONDS)
        except requests.RequestException as e:
            last_error = f"network error: {e}"
        else:
            if resp.status_code == 200:
                return resp.json()
            # Other 4xx errors mean the request itself is wrong; retrying will not help.
            if resp.status_code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")
            last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
        wait = 5 * attempt
        print(f"    attempt {attempt} failed ({last_error}); retrying in {wait}s")
        time.sleep(wait)
    raise RuntimeError(f"Still failing after {MAX_RETRIES} attempts: {last_error}")


def ask_openai(question: str) -> tuple[dict, str, list[dict], list[dict], str]:
    """OpenAI Responses API with the web_search tool.
    Returns (raw response, answer text, cited sources, all consulted sources, model name)."""
    api_key = require_env("OPENAI_API_KEY")
    model = require_env("OPENAI_MODEL")
    tool: dict = {"type": "web_search"}
    country = os.environ.get("SEARCH_COUNTRY", "").strip()
    if country:
        # Localise search results to simulate a buyer in that country.
        tool["user_location"] = {"type": "approximate", "country": country}

    payload: dict = {
        "model": model,
        "tools": [tool],
        "input": question,
        # Return every URL consulted during search (usually more than the citations).
        "include": ["web_search_call.action.sources"],
    }
    # Force a search by default; otherwise the model may answer from memory with no sources.
    # Set OPENAI_TOOL_CHOICE=auto in .env to let the model decide.
    payload["tool_choice"] = os.environ.get("OPENAI_TOOL_CHOICE", "required").strip() or "required"
    effort = os.environ.get("OPENAI_REASONING_EFFORT", "").strip()
    if effort:
        payload["reasoning"] = {"effort": effort}

    raw = post_with_retry(
        "https://api.openai.com/v1/responses",
        {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        payload,
    )

    texts, citations, sources = [], [], []
    for item in raw.get("output", []):
        if item.get("type") == "web_search_call":
            action = item.get("action") or {}
            for s in action.get("sources") or []:
                if isinstance(s, dict) and s.get("url"):
                    sources.append({"url": s.get("url"), "title": s.get("title")})
            continue
        if item.get("type") != "message":
            continue
        for block in item.get("content", []):
            if block.get("type") != "output_text":
                continue
            texts.append(block.get("text", ""))
            for ann in block.get("annotations", []):
                if ann.get("type") == "url_citation":
                    citations.append({"url": ann.get("url"), "title": ann.get("title")})
    return raw, "\n".join(texts), dedupe(citations), dedupe(sources), raw.get("model", model)


def ask_perplexity(question: str) -> tuple[dict, str, list[dict], list[dict], str]:
    """Perplexity Sonar API (OpenAI chat-completions compatible)."""
    api_key = require_env("PERPLEXITY_API_KEY")
    model = os.environ.get("PERPLEXITY_MODEL", "sonar").strip() or "sonar"

    raw = post_with_retry(
        "https://api.perplexity.ai/chat/completions",
        {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        {"model": model, "messages": [{"role": "user", "content": question}]},
    )

    answer = raw.get("choices", [{}])[0].get("message", {}).get("content", "")
    citations = [
        {"url": r.get("url"), "title": r.get("title")} for r in raw.get("search_results") or []
    ]
    if not citations:  # older responses only return a list of URLs
        citations = [{"url": u, "title": None} for u in raw.get("citations") or []]
    # Perplexity's search_results are the consulted sources, so both lists are the same.
    return raw, answer, dedupe(citations), dedupe(citations), raw.get("model", model)


ENGINES = {"openai": ask_openai, "perplexity": ask_perplexity}


def dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for c in items:
        if c.get("url") and c["url"] not in seen:
            seen.add(c["url"])
            out.append(c)
    return out


# ---------------------------------------------------------------- main


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask AI assistants the question bank and save raw answers.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS, help="question bank CSV")
    parser.add_argument("--engines", default="openai", help="comma-separated: openai,perplexity")
    parser.add_argument("--repeats", type=int, default=3, help="times to ask each question (default 3)")
    parser.add_argument("--only", help="only these question IDs, comma-separated, e.g. R01,P05")
    parser.add_argument("--type", choices=["price", "recommend"], help="only one question type")
    parser.add_argument("--run-date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="label for this run; decides the raw-file folder")
    parser.add_argument("--pause", type=float, default=1.0, help="seconds to wait between calls")
    parser.add_argument("--dry-run", action="store_true", help="list the calls without making them")
    args = parser.parse_args()

    load_env(ROOT / ".env")

    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    unknown = [e for e in engines if e not in ENGINES]
    if unknown:
        sys.exit(f"Unknown engine(s): {', '.join(unknown)}. Choose from: {', '.join(ENGINES)}")

    only = {x.strip() for x in args.only.split(",")} if args.only else None
    questions = load_questions(args.questions, only, args.type)

    jobs = [(e, q, n) for e in engines for q in questions for n in range(1, args.repeats + 1)]
    print(f"{len(jobs)} calls: {len(questions)} questions x {len(engines)} engine(s) x {args.repeats} repeat(s)")
    if args.dry_run:
        for e, q, n in jobs:
            print(f"  {e} {q['id']} #{n}  {q['question']}")
        return

    run_id = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    ANSWERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    done = skipped = failed = 0

    for i, (engine, q, n) in enumerate(jobs, 1):
        raw_path = RAW_DIR / args.run_date / engine / f"{q['id']}_{n}.json"
        label = f"[{i}/{len(jobs)}] {engine} {q['id']} #{n}"
        if raw_path.exists():
            print(f"{label}  already done, skipping")
            skipped += 1
            continue

        print(f"{label}  {q['question'][:60]}")
        record = {
            "run_id": run_id, "run_date": args.run_date, "engine": engine, "model": None,
            "qid": q["id"], "qtype": q["type"], "repeat": n, "question": q["question"],
            "answer": None, "citations": [], "sources": [], "error": None,
            "raw_path": str(raw_path.relative_to(ROOT)),
            "asked_at": datetime.now().isoformat(timespec="seconds"),
        }
        try:
            raw, answer, citations, sources, model = ENGINES[engine](q["question"])
        except Exception as e:  # one failed call should not stop the run
            record["error"] = str(e)
            print(f"    failed: {e}")
            failed += 1
        else:
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            record.update(model=model, answer=answer, citations=citations, sources=sources)
            print(f"    ok: {len(answer)} chars, {len(citations)} cited, {len(sources)} consulted")
            done += 1

        with ANSWERS_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        time.sleep(args.pause)

    print(f"\nFinished: {done} done, {skipped} skipped, {failed} failed. "
          f"Results in {ANSWERS_FILE.relative_to(ROOT)}")
    if failed:
        print("Re-run the same command to retry failures; finished calls are skipped.")


if __name__ == "__main__":
    main()
