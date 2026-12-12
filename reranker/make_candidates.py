"""Step 2: the reranker's input. For each question, BM25's top 100 passages.

    .venv/bin/python make_candidates.py

Reads questions.tsv (qid, group, question) and the corpus, and writes runs/bm25.jsonl: one line per
question with its 100 best passages in rank order, each with its BM25 score.

This is a stand-in for the team's search stage, using the same BM25 and tokenizer as bm25_demo.py
(the demo in section 9.3 of NYITSCRAPE/Scraper_README.md). When the real search exists, it only has
to write the same file.

Passages repeated nearly word for word for several programs share metadata["dup_group"]; only the
best-scoring one of each group is kept, as the scraper README advises.
"""
import argparse
import csv
import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi

HERE = Path(__file__).resolve().parent
CORPUS = HERE.parent / "NYITSCRAPE" / "data" / "processed" / "corpus.jsonl"
# The same stop words and tokenizer as bm25_demo.py, so both rank passages identically.
STOPWORDS = {"a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
             "from", "how", "i", "in", "is", "it", "of", "on", "or", "the", "to", "what",
             "when", "where", "which", "who", "with"}


def tokenize(text):
    """Lower-case words and numbers, without very common words."""
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


def read_questions(path):
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    ids = [r["qid"] for r in rows]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"{path}: a question id is repeated")
    return rows


def top_candidates(records, scores, k):
    """The k best records by score, keeping one record per dup_group."""
    order = sorted(range(len(records)), key=lambda i: scores[i], reverse=True)
    out, seen_groups = [], set()
    for i in order:
        group = records[i]["metadata"].get("dup_group")
        if group is not None:
            if group in seen_groups:
                continue
            seen_groups.add(group)
        out.append({"rank": len(out) + 1, "id": records[i]["id"], "score": round(float(scores[i]), 4)})
        if len(out) == k:
            break
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--questions", default=str(HERE / "questions.tsv"))
    ap.add_argument("--out", default=str(HERE / "runs" / "bm25.jsonl"))
    ap.add_argument("--k", type=int, default=100)
    args = ap.parse_args()

    questions = read_questions(args.questions)
    with open(CORPUS, encoding="utf-8") as fh:
        records = [json.loads(line) for line in fh]
    print(f"indexing {len(records):,} records ...")
    bm25 = BM25Okapi([tokenize(r["text"]) for r in records])
    by_id = {r["id"]: r for r in records}

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as out:
        for q in questions:
            cands = top_candidates(records, bm25.get_scores(tokenize(q["question"])), args.k)
            if len(cands) != args.k or len({c["id"] for c in cands}) != args.k:
                raise SystemExit(f"{q['qid']}: expected {args.k} distinct passages, got {len(cands)}")
            out.write(json.dumps({"qid": q["qid"], "question": q["question"], "run": "bm25",
                                  "candidates": cands}, ensure_ascii=False) + "\n")
            print(f"\n{q['qid']}  {q['question']}")
            for c in cands[:3]:
                rec = by_id[c["id"]]
                print(f"  {c['rank']}. [{rec['source']}] {rec['title'][:90]}  (BM25 {c['score']:.1f})")
    print(f"\nwrote {len(questions)} questions x {args.k} passages to {out_path}")


if __name__ == "__main__":
    main()
