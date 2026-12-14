# ML ranking (the reranker): working notes

Step 5 of the proposal's schedule: "ML ranking: a model that picks the top 3". Owner: David.
Started Dec 1, 2026. This folder holds the reranker's code, what it has to do, what it can use, and
what is still undecided.

- [REQUIREMENTS.md](REQUIREMENTS.md): what the course asks for and what the proposal promised.
- [REFERENCES.md](REFERENCES.md): checked references, for choosing the approach and for the report.

## How to run it

From this folder, with the processed dataset in `NYITSCRAPE/data/processed/`:

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python make_candidates.py
.venv/bin/python rerank.py
.venv/bin/python match_links.py
.venv/bin/python score.py --check
.venv/bin/python score.py --qrels qrels.txt runs/bm25.jsonl runs/rerank.jsonl
.venv/bin/python features.py --qrels qrels.txt
.venv/bin/python train.py
.venv/bin/python train.py --tune
.venv/bin/python score.py --qrels qrels.txt runs/rerank.jsonl runs/ltr.jsonl
.venv/bin/python score.py --qrels qrels.txt runs/rerank.jsonl runs/ltr_tuned.jsonl
.venv/bin/python ask.py "What are the prerequisites for CSCI 335?"
```

The 30 later questions (q21 to q50), then all 50 together:

```bash
.venv/bin/python match_links.py --table test_questions_sections_new.csv --out qrels_new.txt
.venv/bin/python make_candidates.py --questions questions_new.tsv --out runs/new_bm25.jsonl
.venv/bin/python rerank.py --candidates runs/new_bm25.jsonl --out runs/new_rerank.jsonl
.venv/bin/python features.py --run runs/new_rerank.jsonl --qrels qrels_new.txt --out runs/new_features.tsv
.venv/bin/python train.py --train runs/features.tsv --test runs/new_features.tsv --out runs/new_ltr.jsonl
.venv/bin/python score.py --qrels qrels_new.txt runs/new_rerank.jsonl runs/new_ltr.jsonl
cat qrels.txt qrels_new.txt > runs/qrels_all.txt
cat runs/bm25.jsonl runs/new_bm25.jsonl > runs/all_bm25.jsonl
cat runs/rerank.jsonl runs/new_rerank.jsonl > runs/all_rerank.jsonl
.venv/bin/python features.py --run runs/all_rerank.jsonl --qrels runs/qrels_all.txt --out runs/all_features.tsv
.venv/bin/python train.py --features runs/all_features.tsv --out runs/all_ltr.jsonl
.venv/bin/python score.py --qrels runs/qrels_all.txt runs/all_rerank.jsonl runs/all_ltr.jsonl
.venv/bin/python curve.py --features runs/all_features.tsv --qrels runs/qrels_all.txt
```

- `questions.tsv`: the test questions, one per line, with an id and a group.
- `make_candidates.py`: BM25's top 100 passages for each question, written to `runs/bm25.jsonl`.
  It stands in for the team's search stage, which only has to write the same file.
- `rerank.py`: a pretrained cross-encoder re-scores those passages and writes `runs/rerank.jsonl`.
  It runs in PyTorch; its first run downloads the model (91 MB) into `~/.cache/huggingface`.
- `score.py`: Precision@3, MRR, nDCG@10 and Recall@100 for each run, as the course defines them, and
  a paired t-test between two runs. `--check` scores a question worked by hand.
- `features.py`: one row per question and candidate passage, written to `runs/features.tsv`: both
  scores and ranks, the passage's source, site, page type, document weight and length, and its
  label. It is the table the second model (option B below) will be trained on.
- `train.py`: the second model (option B below). LightGBM's LambdaMART is trained on the features
  table and tested by leaving one question out at a time: each question is ranked by a model trained
  on the other 19. It writes `runs/ltr.jsonl`. Its settings are fixed in the file and not tuned on
  these questions. With `--tune` the settings are chosen for each question from the other 19 only
  (each of them left out in turn as validation data), and the rankings go to `runs/ltr_tuned.jsonl`;
  it takes about a minute. On a Mac, LightGBM needs OpenMP (`brew install libomp`).
  With `--train` and `--test` it takes two features tables with different questions: one model is
  trained on the first and ranks the questions of the second.
- `curve.py`: the second model trained on fewer questions, drawn at random, to see how its scores grow
  with the number of training questions.
- `ask.py`: the demo call. A question in, the 3 best passages out, each with its link and the lines
  that match the question. With no question it keeps asking, so the index and model load once.
- `test_questions_sections.csv`: the labels as gathered: one row per question and answering section
  (address, section heading, grade 2 or 1, expected answer).
- `match_links.py`: turns each row of that table into passages of the corpus and writes `qrels.txt`,
  one line per question and passage in the TREC qrels shape. It lists the rows that match nothing.
- `questions_new.tsv` and `test_questions_sections_new.csv`: 30 more questions (q21 to q50) and their
  labels, in the same shapes. `match_links.py --table` turns the labels into `qrels_new.txt`.
- `bm25_demo.py`: the scraper README's BM25 example, kept as a check that the setup works.

## What the reranker does

From the proposal (slides 6 to 8):

1. BM25 retrieves the top 100 candidate passages for a question.
2. **A learned model re-scores those candidates and returns the top 3, with links to their source pages.**
3. It is judged against BM25 alone: "the reranker has to beat search alone to earn its place".

Metrics named in the proposal: Precision@3 for the final answer, MRR and nDCG@10 for ranking quality,
Recall@100 for the search stage. Recall@100 is also the reranker's ceiling: a passage BM25 did not
retrieve cannot be ranked first.

## What it can use today

- **The corpus:** `NYITSCRAPE/data/processed/corpus.jsonl`, 41,725 passages (28,858 web sections,
  9,822 document pages, 3,045 courses). Each record has `id`, `url`, `title`, `text`, `source` and
  `metadata`. See section 9 of `NYITSCRAPE/Scraper_README.md` and `NYITSCRAPE/docs/DATA_DICTIONARY.md`.
- **Passage length** (counted Dec 1, words split on spaces): median 103, 90th percentile 390, 3,763
  passages over 400 words, longest 4,256. A reranker with a 512-token input has to truncate or window
  the long ones (the scraper README says the same).
- **A BM25 baseline:** section 9.3 of the scraper README has a working `rank_bm25` example (about 5
  seconds and 0.7 GB of RAM to index). It is enough to produce top-100 candidates until the team's
  search engine is in the repo.
- **Metadata that can become ranking features:** `source` (section, document, course), `site`,
  `page_type`, `school`, `level`, `program`, `catalog_year`, `published`, and for documents
  `doc_category` and `source_weight` (0.2 for financial filings up to 1.0 for policies and handbooks).
- **`dup_group`:** near-copies for different programs share a group id (2,207 records in 704 groups).
  Show one result per group in the top 3, and count a group once in the metrics.
- **Stable ids:** passage ids contain no spaces, so they go straight into TREC run and qrels files.

## What is missing

- **The search engine (steps 3 and 4).** It is a teammate's part: the index design and the queries and
  algorithms run on it. No index or search code is in the repo yet (checked Dec 1: one branch, last
  push Nov 23). The reranker needs to agree with it on one thing only, the candidate list: for each
  question, the passage ids BM25 returned, in order, with their scores. Until it exists,
  `bm25_demo.py` (the scraper README's demo) stands in for it.
- **Labeled questions.** The proposal promises real student questions plus questions generated from
  catalog passages, each linked to the passages that answer it, with a held-out test set. A teammate
  gathered 20 real questions (Dec 1), in five groups: degree and major requirements, courses and
  prerequisites, academic policies, transfer credits and registration, graduation and special
  programs. Since Dec 3 they are labeled:
  `test_questions_sections.csv` has one row per question and answering section, with a grade (issue
  #1). `match_links.py` matches 69 of its 71 rows to passages (108 labels; one row names a heading
  the scraped page does not have, one row marks a question part with no answer on the site). Still
  missing: the generated questions for training, and a held-out split. Twenty questions are enough
  to measure, not to train.
- **The requirements document.** The professor said it would go on Canvas; it was not there on Dec 1.

## Proposed interface (to agree with the search engine's owner)

```text
rerank(question, candidates, k=3) -> the k best candidates, best first, each with a score

candidates: the BM25 top 100, each with id, text, title, url, metadata and its BM25 score
```

For evaluation, files in the usual TREC shapes, so any tool can read them:

```text
qrels:  question_id 0 passage_id relevance
run:    question_id Q0 passage_id rank score run_name
```

## Approach options

| | What it is | Needs | Cost on this laptop (M1, 8 GB RAM, about 5.7 GB of free disk) |
|---|---|---|---|
| A | A cross-encoder trained on MS MARCO, used as it is: it reads the question and one passage together and scores the pair | No NYIT labels | Small model (MiniLM, 6 layers). Measured Dec 2: 2.8 s per question on the CPU (100 passages) |
| B | A small learning-to-rank model (LambdaMART) over features: the BM25 score, the cross-encoder score from A, and the metadata above | A few hundred labeled questions, real or generated | Light: gradient-boosted trees train in seconds at this size |
| C | Fine-tune the cross-encoder on NYIT question and passage pairs | The same labels as B, far more of them | Too heavy for this laptop; the team has access to a machine with more compute for it (Dec 1) |

**Suggested order: A, then B.** A gives a working reranker and a first comparison with BM25 before any
labels exist. B is the part the team trains itself on NYIT data, which the report can present as an
original contribution, and it shows whether NYIT-specific signals (official source, page type) add
anything on top of A. C only if time is left, and only with enough training questions: compute is no
longer the limit, labeled data is. The order A then B was agreed on Dec 1.

**B measured on Dec 3**, leaving one question out at a time (20 questions, one-sided paired t-test):

| | P@3 | MRR | nDCG@10 |
|---|---|---|---|
| BM25 | 0.200 | 0.356 | 0.302 |
| A (cross-encoder) | 0.167 | 0.413 | 0.334 |
| B, fixed settings | 0.317 | 0.591 | 0.445 |
| B, tuned settings | 0.283 | 0.607 | 0.456 |

B with fixed settings against A: p = 0.035 on P@3, 0.086 on MRR, 0.026 on nDCG@10. Tuning adds nothing
beyond chance (p = 0.33 on nDCG@10) and picks a different setting from one question to the next.

Read B's gain with care. Trained on the two scores alone, without the passage features, B falls below
A (0.100 / 0.354 / 0.265). Trained on the passage features alone, without the question, it reaches A's
MRR (0.416). So the gain is B learning which kinds of page hold these 20 questions' answers: 10 of the
20 have one on the catalog's Academic Policies page. Leaving one question out does not test whether
that holds for questions written by someone else.

**B measured again on Dec 13, with 30 more questions.** `questions_new.tsv` adds q21 to q50: 17 outside
advising (financial aid, tuition, housing, the library, career services, international students, health
and accessibility, student life) and 13 new advising questions. Their labels (175 rows, 198 passages)
were found with plain text filters over the scraped data and by reading the passages, and were fixed
before any of the three systems ran on these questions. The first 20 were labeled separately and in
another way, so the two sets are not strictly comparable. In both, a passage that is not in the table
counts as wrong. B has the fixed settings throughout.

| Questions | System | P@3 | MRR | nDCG@10 |
|---|---|---|---|---|
| New 30 | BM25 | 0.122 | 0.312 | 0.201 |
| | A (cross-encoder) | 0.333 | 0.577 | 0.393 |
| | B, trained on the first 20 | 0.322 | 0.611 | 0.393 |
| First 20 | A (cross-encoder) | 0.167 | 0.413 | 0.334 |
| | B, trained on the new 30 | 0.300 | 0.632 | 0.446 |
| All 50 | BM25 | 0.153 | 0.330 | 0.241 |
| | A (cross-encoder) | 0.267 | 0.512 | 0.369 |
| | B, each question ranked by a model trained on the other 49 | 0.373 | 0.618 | 0.440 |

- **A against BM25 is now beyond chance:** on all 50, p = 0.0026 on P@3, 0.0015 on MRR, 0.0003 on
  nDCG@10. On the first 20 alone it was not (p = 0.70, 0.29, 0.25).
- **B trained on the first 20 does not beat A on the new 30** (p = 0.59, 0.30, 0.50). This is the
  caution above, measured. The first 20 are advising questions: 47% of their labeled candidates sit on
  the catalog, against 24% for the new 30, where 46% sit on www.nyit.edu. What B learns from them does
  not carry over to other topics.
- **Trained on the new 30, B beats A on the first 20** (p = 0.0038, 0.0132, 0.0005).
- **With all 50, leaving one question out, B beats A** (p = 0.0050, 0.0329, 0.0066).
- **BM25's top 100 holds no labeled passage for 3 of the 50 questions** (q02, q08, q26). No reranker
  can answer those. Recall@100 is 0.671 for all three systems.

How B's scores grow with the number of training questions (`curve.py`, all 50, 10 random draws for
each question and size). With 10 training questions or fewer B is below A; from 20 on it is above, and
it is still rising at 49:

| Training questions | 0 (A) | 5 | 10 | 20 | 30 | 40 | 49 |
|---|---|---|---|---|---|---|---|
| P@3 | 0.2667 | 0.1947 | 0.2567 | 0.2947 | 0.3313 | 0.3500 | 0.3733 |
| MRR | 0.5116 | 0.3815 | 0.4701 | 0.5167 | 0.5952 | 0.6074 | 0.6185 |
| nDCG@10 | 0.3694 | 0.2764 | 0.3327 | 0.3799 | 0.4210 | 0.4271 | 0.4396 |

## Open decisions

1. A then B, or something else?
2. Who writes the labeled questions, how many, and by when? The reranker's training and every number in
   the report wait on this.
3. Where do the generated questions come from? (Two of the references generate a question for each
   passage with a language model.)
4. Does the demo call the reranker live, or show saved results? Measured Dec 2 on this laptop with
   `ask.py`: about 20 s to load, then about 6 s per question, though one question took 27 s.

## Dates

- Final submission: **Sun Dec 20, 2026**; late submissions are not accepted.
- Presentation with demo, 10 minutes: **Mon Dec 14, 2026**, in class.
