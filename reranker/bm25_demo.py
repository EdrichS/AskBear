"""BM25 alone over the AskBear corpus: the baseline the reranker has to beat.

This is the demo from section 9.3 of NYITSCRAPE/Scraper_README.md, unchanged except that it finds
the corpus from this file's own location, so it runs from the reranker folder.

Run it:                      .venv/bin/python bm25_demo.py
Needs one package:           rank_bm25 (0.2.2 is the version the README's output was made with)
"""
import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi

CORPUS = Path(__file__).resolve().parent.parent / "NYITSCRAPE" / "data" / "processed" / "corpus.jsonl"
STOPWORDS = {"a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
             "from", "how", "i", "in", "is", "it", "of", "on", "or", "the", "to", "what",
             "when", "where", "which", "who", "with"}


def tokenize(text):
    """Lower-case words and numbers, without very common words."""
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


with open(CORPUS, encoding="utf-8") as fh:
    records = [json.loads(line) for line in fh]
print(f"indexing {len(records):,} records ...")
bm25 = BM25Okapi([tokenize(r["text"]) for r in records])


def search(query, k=3, **filters):
    """Top-k records for the query; filters match metadata, e.g. site="catalog.nyit.edu"."""
    scores = bm25.get_scores(tokenize(query))
    hits = [i for i, r in enumerate(records)
            if all(r["metadata"].get(key) == value for key, value in filters.items())]
    hits.sort(key=lambda i: scores[i], reverse=True)
    return [(records[i], scores[i]) for i in hits[:k]]


query = "What are the requirements for the Computer Science B.S.?"
for filters in ({}, {"site": "catalog.nyit.edu"}):
    print(f"\nquery: {query}  filters: {filters or 'none'}")
    for rank, (rec, score) in enumerate(search(query, **filters), 1):
        print(f"{rank}. [{rec['source']}] {rec['title']}  (BM25 {score:.1f})")
        print(f"   {rec['url']}")
