# Search stage: the index and BM25F search

Steps 3 and 4 of the proposal's schedule: "Preprocess & index" and "Search engine". Owner: Nikita.
An inverted index over `corpus.jsonl`, scored with BM25F, that returns the top 100 passages for a
question. It replaces the stand-in `reranker/make_candidates.py` and writes the same files.

## How to run it

From this folder, with the processed dataset in `NYITSCRAPE/data/processed/`:

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python build_index.py
.venv/bin/python make_candidates.py
```

- `build_index.py` reads the corpus once and writes `index/askbear.npz` (about 10 s, 9 MB). The
  index is not in git; this command builds it again.
- `make_candidates.py` writes the top 100 passages for the 50 test questions to
  `reranker/runs/bm25.jsonl` (q01 to q20), `new_bm25.jsonl` (q21 to q50) and `all_bm25.jsonl`
  (all 50), in the shape the reranker reads. The steps in `reranker/README.md` that call
  `reranker/make_candidates.py` and build `all_bm25.jsonl` are replaced by this one command; the
  rest run unchanged.
- `engine.py` is the engine itself: the tokenizer, the index builder and the search. From Python:

  ```python
  import engine
  index = engine.Index()
  index.search("What are the prerequisites for CSCI 335?", k=100)   # [(passage id, score), ...]
  ```

## How it works

**Fields.** Each passage is indexed in three fields:

| Field | What goes in it | Weight | b |
|---|---|---|---|
| title | the record's title: page title and section heading, course code and name, document name | 2.0 | 0.5 |
| context | breadcrumbs, heading path, program, school, degree, subject, the words of the page address | 1.0 | 0.5 |
| body | the passage text | 1.0 | 0.75 |

**Tokenizing.** Text is lower-cased and split into runs of letters and digits. A possessive "'s" is
dropped, then the 29 stop words the stand-in used. Words are stemmed with the Snowball English
stemmer (Porter2), so "requirements" and "requirement" are one term. A course code such as
"CSCI 335" also yields the joined term `csci335`, so the code matches as a unit.

**The index.** For every term, the passages that contain it and the term's count in each field
(87,483 terms, 3,448,820 postings for 41,725 passages), with each passage's field lengths and its
`dup_group`. The counts are stored raw, so the weights can change without building the index again.

**Scoring.** BM25F (Robertson and Zaragoza, 2009), with k1 = 1.2:

```text
tf'(t, d) = sum over fields f of  w_f * tf(t, d, f) / (1 - b_f + b_f * len(d, f) / avglen(f))
score     = sum over the question's terms t of  idf(t) * tf'(t, d) / (k1 + tf'(t, d))
idf(t)    = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
```

A match in the title counts twice a match in the body, and the count is saturated once, after the
fields are combined. Of passages that share a `dup_group` only the best-scoring one is returned.
A question takes about 2 ms.

## Results

All 50 test questions, scored with `reranker/score.py` (measured Dec 14):

| | P@3 | MRR | nDCG@10 | Recall@100 | No labeled passage in the top 100 |
|---|---|---|---|---|---|
| Stand-in (`rank_bm25`, body only) | 0.153 | 0.330 | 0.241 | 0.671 | q02, q08, q26 |
| This engine | 0.173 | 0.387 | 0.282 | 0.727 | q26, q46 |

- **Recall@100 rises from 0.671 to 0.727** (one-sided paired t-test, p = 0.046): better on 18
  questions, worse on 8. On the first 20 questions it is 0.741, on the new 30 it is 0.717.
- P@3, MRR and nDCG@10 also rise, but not beyond chance (p = 0.31, 0.16, 0.15).
- q02 and q08 now have a labeled passage in the top 100. q26 still has none, and q46 lost its own.
  Both ask in words the answering pages do not use: q26 says "residence halls" and "cost" where the
  pages say "housing" and "rates"; q46 asks when to "register for classes", and the answer is a
  date in the academic calendar.

What each step adds, each row adding to the one above:

| | Recall@100 |
|---|---|
| Body only, plain words | 0.655 |
| + stemming | 0.673 |
| + joined course codes | 0.683 |
| + title field, weight 2 | 0.714 |
| + context field, weight 1 | 0.727 |

**The settings were not tuned.** The weights (2, 1, 1), k1 = 1.2 and b = 0.75 for the body are
common starting values, fixed before the engine was scored. Other values were then tried on the
same 50 questions: k1 = 2.0 gives Recall@100 0.755, a title weight of 4 gives 0.757. Those
differences are within the noise of 50 questions, so the starting values were kept and the report
should quote 0.727.

**Tried and dropped:** a fourth field holding the text of the whole web page a section belongs to.
At a weight of 0.1 it changed Recall@100 by less than 0.02 in either direction; at 0.5 or more it
fell to 0.65 and below.

## With the reranker

The cross-encoder (`reranker/rerank.py`) run on this engine's candidates, all 50 questions
(measured Dec 14):

| | P@3 | MRR | nDCG@10 |
|---|---|---|---|
| This engine alone | 0.173 | 0.387 | 0.282 |
| This engine + cross-encoder | 0.260 | 0.516 | 0.358 |

The reranker beats search alone beyond chance (p = 0.021, 0.013, 0.007). Its scores are about
what it had on the stand-in's candidates (0.267, 0.512, 0.369): the passages the engine adds to
the top 100 have not yet moved the final top 3.

## What is left

- The second model (`features.py`, `train.py`) has not been run on these candidates; its scores
  in `reranker/README.md` are still those on the stand-in.
- `reranker/ask.py` still builds the stand-in's BM25 for a typed question. The web app in `app/`
  uses this engine.
- A quarter of the labeled passages still do not reach the top 100. The misses are differences of
  vocabulary, which word matching cannot close; a second retriever on embeddings, merged with
  this one, is the usual answer.
