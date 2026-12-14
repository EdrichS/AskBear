"""Step 3: the reranker. A pretrained model re-scores BM25's 100 candidates for each question.

    .venv/bin/python rerank.py

Reads runs/bm25.jsonl (written by make_candidates.py) and the corpus. For every question it scores
each candidate passage with cross-encoder/ms-marco-MiniLM-L6-v2, a model that reads the question and
one passage together and returns one number: higher means the passage answers the question better.
It writes runs/rerank.jsonl, the same candidates sorted by that number, each with its BM25 rank and
score kept beside it.

The model is used as published (it was trained on MS MARCO web-search questions); nothing is
trained here. It runs in PyTorch through the sentence-transformers library, which downloads the
model (91 MB) on first use into the Hugging Face cache in the home folder (~/.cache/huggingface).

The model reads at most 512 tokens, question included. A longer passage is cut at its end; the
script prints how many were cut.
"""
import argparse
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPUS = HERE.parent / "NYITSCRAPE" / "data" / "processed" / "corpus.jsonl"
MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"  # the model repository's commit on Dec 1, 2026
MAX_TOKENS = 512
BATCH = 16


class Reranker:
    """The model. score() takes one question and a list of passages."""

    def __init__(self, device="cpu"):
        # Imported here so that the rest of this file can be used without PyTorch installed.
        from sentence_transformers import CrossEncoder
        from transformers.utils import logging as transformers_logging

        transformers_logging.set_verbosity_error()  # no warning for each long passage counted below
        self.model = CrossEncoder(MODEL, revision=REVISION, device=device, max_length=MAX_TOKENS)
        # The weights are mapped straight from the model file, at an address that need not be a
        # multiple of 4 bytes. On some Macs (seen Dec 14: M3, macOS 14.6, torch 2.15.0) matrix
        # products on such memory return nan, and every score is nan. A copy is always aligned.
        for p in self.model.model.parameters():
            p.data = p.data.clone()
        self.cut = 0  # passages cut to fit, counted across calls

    def score(self, question, passages):
        """One score per passage, in the order given."""
        full = self.model.tokenizer([question] * len(passages), passages, truncation=False)["input_ids"]
        self.cut += sum(1 for ids in full if len(ids) > MAX_TOKENS)
        scores = self.model.predict([(question, p) for p in passages],
                                    batch_size=BATCH, show_progress_bar=False)
        return [float(s) for s in scores]


def rerank(candidates, scores):
    """The same candidates, best model score first. Equal scores keep BM25's order."""
    ranked = sorted(zip(candidates, scores), key=lambda pair: -pair[1])
    return [{"rank": n, "id": c["id"], "score": round(float(s), 4),
             "bm25_rank": c["rank"], "bm25_score": c["score"]}
            for n, (c, s) in enumerate(ranked, start=1)]


def top3(candidates, passages, show_bm25_rank=False):
    lines = []
    for c in candidates[:3]:
        rec = passages[c["id"]]
        was = f"  (was {c['bm25_rank']})" if show_bm25_rank else ""
        lines.append(f"{c['rank']}. [{rec['source']}] {rec['title'][:80]}{was}")
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--candidates", default=str(HERE / "runs" / "bm25.jsonl"))
    ap.add_argument("--out", default=str(HERE / "runs" / "rerank.jsonl"))
    ap.add_argument("--device", default="cpu", help="cpu (default) or mps, the Mac's graphics chip")
    args = ap.parse_args()

    with open(args.candidates, encoding="utf-8") as fh:
        questions = [json.loads(line) for line in fh]
    needed = {c["id"] for q in questions for c in q["candidates"]}
    passages = {}
    with open(CORPUS, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            if rec["id"] in needed:
                passages[rec["id"]] = rec
    if needed - passages.keys():
        raise SystemExit(f"{len(needed - passages.keys())} candidate ids are not in {CORPUS}")

    started = time.perf_counter()
    model = Reranker(device=args.device)
    print(f"model ready in {time.perf_counter() - started:.1f} s, on {args.device}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    seconds, top_changed = [], 0
    with open(out_path, "w", encoding="utf-8") as out:
        for q in questions:
            before = q["candidates"]
            started = time.perf_counter()
            # "text" already starts with the page title and heading path, so it is all the model needs.
            scores = model.score(q["question"], [passages[c["id"]]["text"] for c in before])
            seconds.append(time.perf_counter() - started)
            after = rerank(before, scores)
            if {c["id"] for c in after} != {c["id"] for c in before} or len(after) != len(before):
                raise SystemExit(f"{q['qid']}: reranking changed the set of candidates")
            top_changed += after[0]["id"] != before[0]["id"]
            out.write(json.dumps({"qid": q["qid"], "question": q["question"], "run": "cross-encoder",
                                  "candidates": after}, ensure_ascii=False) + "\n")
            print(f"\n{q['qid']}  {q['question']}  ({seconds[-1]:.1f} s)")
            for label, lines in (("BM25", top3(before, passages)),
                                 ("reranked", top3(after, passages, show_bm25_rank=True))):
                for n, line in enumerate(lines):
                    print(f"  {label if n == 0 else '':9s}{line}")

    total = sum(len(q["candidates"]) for q in questions)
    print(f"\nwrote {len(questions)} questions, {total:,} passages, to {out_path}")
    print(f"top result changed for {top_changed} of {len(questions)} questions")
    print(f"{model.cut:,} of {total:,} passages were cut to fit {MAX_TOKENS} tokens")
    print(f"time per question: mean {sum(seconds) / len(seconds):.1f} s, slowest {max(seconds):.1f} s")


if __name__ == "__main__":
    main()
