"""Write the reranker's input: for each test question, the search engine's top 100 passages.

    .venv/bin/python make_candidates.py

Reads the 50 test questions (reranker/questions.tsv and reranker/questions_new.tsv) and writes
three files in reranker/runs/, in the shape reranker/make_candidates.py writes:

    bm25.jsonl      q01 to q20
    new_bm25.jsonl  q21 to q50
    all_bm25.jsonl  all 50

One line per question:

    {"qid": "q01", "question": "...", "run": "bm25", "candidates": [{"rank": 1, "id": "...", "score": 12.3}, ...]}

With --questions and --out it writes one file for any questions table of the same shape.
"""
import argparse
import csv
import json
from pathlib import Path

import engine

RERANKER = engine.HERE.parent / "reranker"
RUNS = RERANKER / "runs"


def read_questions(path):
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    ids = [r["qid"] for r in rows]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"{path}: a question id is repeated")
    return rows


def write_run(index, questions, out_path, k, run="bm25"):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as out:
        for q in questions:
            found = index.search(q["question"], k)
            if len(found) != k or len({pid for pid, _ in found}) != k:
                raise SystemExit(f"{q['qid']}: expected {k} distinct passages, got {len(found)}")
            cands = [{"rank": rank, "id": pid, "score": round(score, 4)}
                     for rank, (pid, score) in enumerate(found, start=1)]
            out.write(json.dumps({"qid": q["qid"], "question": q["question"], "run": run,
                                  "candidates": cands}, ensure_ascii=False) + "\n")
    print(f"wrote {len(questions)} questions x {k} passages to {out_path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--questions", help="a questions table (qid, group, question); needs --out")
    ap.add_argument("--out", help="the file to write for --questions")
    ap.add_argument("--index", default=str(engine.INDEX))
    ap.add_argument("--k", type=int, default=100)
    args = ap.parse_args()
    if bool(args.questions) != bool(args.out):
        ap.error("give --questions and --out together, or neither")

    index = engine.Index(args.index)
    if args.questions:
        return write_run(index, read_questions(args.questions), args.out, args.k)
    first = read_questions(RERANKER / "questions.tsv")
    new = read_questions(RERANKER / "questions_new.tsv")
    write_run(index, first, RUNS / "bm25.jsonl", args.k)
    write_run(index, new, RUNS / "new_bm25.jsonl", args.k)
    write_run(index, first + new, RUNS / "all_bm25.jsonl", args.k)


if __name__ == "__main__":
    main()
