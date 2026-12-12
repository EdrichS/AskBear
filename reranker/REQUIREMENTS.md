# What the project has to deliver

Two sources: what was said in class on Nov 30, 2026 (from notes taken in that class; the written
requirements were promised on Canvas and were not there on Dec 1), and the team's own proposal of Nov 9.
When the Canvas document appears, check this page against it and correct it.

## Said in class on Nov 30

### The presentation, Mon Dec 14: 10 minutes, with a demo, every member speaks

1. **Background:** the problem, with examples, the motivation, and a typical application.
2. **Data, 1 to 2 slides:** which dataset; if collected by the team, how, and any problems met while
   collecting it; a few interesting or representative examples.
3. **Approach, 1 to 2 slides:** the algorithms or methods used. Highlight any original contribution.
4. **Experiments and results:** what was run, the results, the comparison of the baseline with the
   team's own approach, and a discussion of the results.
5. **Demo:** show it live, and keep a recorded version in case the live one fails.
6. **Conclusions:** the main contributions, what worked, what did not, and future work.

### The final submission: due Sun Dec 20, 2026; late submissions are not accepted

One member submits for the whole group:

- **The report, 4 to 10 pages:**
  - abstract;
  - description of the problem;
  - literature review: related work and how it relates to the project, with **at least 6 references**;
  - the data;
  - the approach in detail, with original contributions highlighted;
  - experiments and results: the evaluation metrics, the experiments run, the results;
  - conclusion: main contributions, what worked, what did not, future work;
  - **each member's own contribution to the project, stated clearly.**
- **The presentation slides.**
- **A recorded demo,** if there is a demo.
- **The source code:** a zip file, or (preferred) a link to the project on GitHub.

The presentations are on **Mon Dec 14, 2026**, in class.

## Promised in the proposal (Nov 9), for the ML ranking and its evaluation

- **The task:** given a question and the passages, return a ranked list of the passages most likely to
  answer it.
- **Search:** BM25 retrieves the top 100 candidates, "so the right passage is rarely missed".
- **ML ranking:** a learned model re-scores the candidates and returns the top 3 with source links.
- **Labeled questions:** real student questions plus questions generated from catalog passages, each
  linked to the passages that answer it. A held-out set is used only for testing.
- **Metrics:** Precision@3 for the final answer; MRR and nDCG@10 for ranking quality; Recall@100 for
  the search stage.
- **Baseline:** BM25 alone against BM25 plus the reranker. "The reranker has to beat search alone to
  earn its place."
- **Schedule:** step 5 is ML ranking ("model that picks the top 3"), step 6 testing and evaluation,
  step 7 the report, demo and presentation.

## What that means for the reranker's part

- **Slides:** the approach (how candidates are re-scored) and the results (BM25 alone against BM25 plus
  the reranker, on the held-out questions, with the four metrics).
- **Report:** the approach section for the reranker, its experiments and results, its share of the
  literature review (see [REFERENCES.md](REFERENCES.md)), and David's contribution statement.
- **Demo:** the top 3 passages with their links, for a typed question.
- **Code:** in this repository, runnable from a clean checkout with the processed data in place.
