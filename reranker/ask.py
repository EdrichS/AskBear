"""The demo call: a question in, the 3 best passages with their links out.

    .venv/bin/python ask.py "What are the prerequisites for CSCI 335?"
    .venv/bin/python ask.py

With no question it keeps asking for one until an empty line, so the index and the model load once.

It chains the two stages the other scripts run separately: BM25 picks 100 passages (the stand-in
search of make_candidates.py), then the cross-encoder of rerank.py re-scores them.
"""
import argparse
import json
import time

from rank_bm25 import BM25Okapi

from make_candidates import CORPUS, tokenize, top_candidates
from rerank import Reranker, rerank


class AskBear:
    def __init__(self, device="cpu"):
        with open(CORPUS, encoding="utf-8") as fh:
            self.records = [json.loads(line) for line in fh]
        self.by_id = {r["id"]: r for r in self.records}
        self.bm25 = BM25Okapi([tokenize(r["text"]) for r in self.records])
        self.model = Reranker(device=device)

    def answer(self, question, k=3):
        """The k best passages, best first: rank, id, score, bm25_rank, bm25_score, title, url, text."""
        words = tokenize(question)
        if not words:
            return []
        candidates = top_candidates(self.records, self.bm25.get_scores(words), 100)
        scores = self.model.score(question, [self.by_id[c["id"]]["text"] for c in candidates])
        best = rerank(candidates, scores)[:k]
        return [{**c, **{f: self.by_id[c["id"]][f] for f in ("title", "url", "text")}} for c in best]


def excerpt(text, question, lines=2, width=220):
    """The lines of the passage that share the most words with the question, in the passage's order."""
    body = [line.strip() for line in text.split("\n")[1:] if line.strip()]   # the first line repeats the title
    words = set(tokenize(question))
    best = sorted(range(len(body)), key=lambda i: -len(words & set(tokenize(body[i]))))[:lines]
    return [body[i][:width] for i in sorted(best)]


def show(question, bear):
    started = time.perf_counter()
    results = bear.answer(question)
    if not results:
        print("  no searchable words in that question")
        return
    for r in results:
        print(f"\n  {r['rank']}. {r['title']}  (BM25 had it at {r['bm25_rank']})")
        print(f"     {r['url']}")
        for line in excerpt(r["text"], question):
            print(f"     {line}")
    print(f"\n  {time.perf_counter() - started:.1f} s")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("question", nargs="?")
    ap.add_argument("--device", default="cpu", help="cpu (default) or mps, the Mac's graphics chip")
    args = ap.parse_args()

    started = time.perf_counter()
    print("loading the index and the model ...")
    bear = AskBear(device=args.device)
    print(f"ready in {time.perf_counter() - started:.1f} s")
    if args.question:
        return show(args.question, bear)
    while True:
        try:
            question = input("\nquestion> ").strip()
        except EOFError:
            break
        if not question:
            break
        show(question, bear)


if __name__ == "__main__":
    main()
