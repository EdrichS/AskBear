"""Step 6: the second model's inputs. One row per question and candidate passage.

    .venv/bin/python features.py --qrels qrels.provisional.txt

Reads runs/rerank.jsonl (written by rerank.py: each candidate with its BM25 and cross-encoder score)
and the corpus, and writes runs/features.tsv. The columns after qid and id:

    label          the passage's grade in the labels (0 = not labeled); only with --qrels
    bm25_score, bm25_rank      from the search stage
    ce_score, ce_rank          from the cross-encoder
    source         section (web page), document (PDF and Office files) or course
    site           the website the passage is on
    page_type      the scraper's kind of web page (policy, degree, curriculum, ...); web pages only
    source_weight  the scraper's weight for the kind of document (0.2 to 1.0); documents only
    words          the passage's length

A cell is empty where a column does not apply. Nothing is trained here: this is the table a
learning-to-rank model will be trained on once the labels are confirmed.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from score import read_qrels

HERE = Path(__file__).resolve().parent
CORPUS = HERE.parent / "NYITSCRAPE" / "data" / "processed" / "corpus.jsonl"
COLUMNS = ["bm25_score", "bm25_rank", "ce_score", "ce_rank", "source", "site", "page_type", "source_weight", "words"]


def passage_features(rec):
    meta = rec["metadata"]
    weight = meta.get("source_weight")
    return {"source": rec["source"], "site": meta.get("site") or "", "page_type": meta.get("page_type") or "",
            "source_weight": "" if weight is None else weight, "words": len(rec["text"].split())}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", default=str(HERE / "runs" / "rerank.jsonl"))
    ap.add_argument("--qrels", help="the labels, in the TREC qrels shape; adds the label column")
    ap.add_argument("--out", default=str(HERE / "runs" / "features.tsv"))
    args = ap.parse_args()

    with open(args.run, encoding="utf-8") as fh:
        questions = [json.loads(line) for line in fh]
    needed = {c["id"] for q in questions for c in q["candidates"]}
    passages, group_of = {}, {}
    with open(CORPUS, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            group_of[rec["id"]] = rec["metadata"].get("dup_group")
            if rec["id"] in needed:
                passages[rec["id"]] = passage_features(rec)
    if needed - passages.keys():
        raise SystemExit(f"{len(needed - passages.keys())} candidate ids are not in {CORPUS}")
    qrels = read_qrels(args.qrels, group_of) if args.qrels else None

    header = ["qid", "id"] + (["label"] if qrels is not None else []) + COLUMNS
    rows = []
    for q in questions:
        grades = qrels.get(q["qid"], {}) if qrels is not None else {}
        for c in q["candidates"]:
            row = {"qid": q["qid"], "id": c["id"], "bm25_score": c["bm25_score"], "bm25_rank": c["bm25_rank"],
                   "ce_score": c["score"], "ce_rank": c["rank"], **passages[c["id"]]}
            if qrels is not None:
                row["label"] = grades.get(group_of[c["id"]] or c["id"], 0)
            rows.append(row)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote {len(rows):,} rows ({len(questions)} questions) and {len(header)} columns to {out_path}")
    for col in ("source", "site", "page_type", "source_weight"):
        filled = [str(r[col]) for r in rows if r[col] != ""]
        top = ", ".join(f"{value} {n}" for value, n in Counter(filled).most_common(4))
        print(f"  {col:14s}{len(filled):5,} filled, {len(set(filled)):2d} values: {top}")
    words = sorted(r["words"] for r in rows)
    print(f"  {'words':14s}median {words[len(words) // 2]}, longest {words[-1]:,}")
    if qrels is not None:
        relevant = [r for r in rows if r["label"] > 0]
        print(f"  {'label':14s}{len(relevant)} rows are labeled relevant, in {len({r['qid'] for r in relevant})} questions")


if __name__ == "__main__":
    main()
