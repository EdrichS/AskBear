"""Step 9: the learning curve. How the second model does when it is trained on fewer questions.

    .venv/bin/python curve.py --features runs/all_features.tsv --qrels qrels_all.txt

For each question and each size n, a model with train.py's FIXED settings is trained on n of the other
questions, drawn at random (the same draws on every run), and ranks that question. The scores are
score.py's, averaged over the draws and then over the questions. The last size is always "every other
question": there is one way to draw that, so its row equals train.py's leave-one-question-out run.

The cross-encoder's row is printed first: it uses no training questions, so it is the line to beat.
"""
import argparse
import json

import numpy as np

from score import CORPUS, MEASURES, measures, read_qrels
from train import FIXED, NAMES, fit, load, order

SHOWN = [m for m in MEASURES if m != "Recall@100"]      # reranking cannot change Recall@100


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--features", required=True, help="a features table with labels, as written by features.py")
    ap.add_argument("--qrels", required=True, help="the labels of the same questions")
    ap.add_argument("--sizes", default="5,10,20,30,40", help="numbers of training questions, comma-separated")
    ap.add_argument("--draws", type=int, default=10, help="random training sets per question and size")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    import lightgbm as lgb

    rows, matrix, labels, qids = load(args.features)
    questions = sorted(set(qids))
    rows_of = {q: np.flatnonzero(qids == q) for q in questions}
    group_of = {}
    with open(CORPUS, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            group_of[rec["id"]] = rec["metadata"].get("dup_group")
    qrels = read_qrels(args.qrels, group_of)
    scored = [q for q in questions if any(g > 0 for g in qrels.get(q, {}).values())]

    def judge(q, scores):
        """score.py's measures for question q, its candidates ordered by these scores."""
        ranked = [rows[i]["id"] for i in order(matrix, rows_of[q], scores).tolist()]
        return measures([group_of[pid] or pid for pid in ranked], qrels[q])

    def line(name, per_question):
        means = "".join(f"{np.mean([r[m] for r in per_question]):10.4f}" for m in SHOWN)
        print(f"{name:>22s}{means}")

    everyone = len(questions) - 1
    sizes = sorted({int(n) for n in args.sizes.split(",") if int(n) < everyone} | {everyone})
    print(f"{len(scored)} questions scored; {args.draws} draws per question and size, seed {args.seed}\n")
    print(f"{'training questions':>22s}" + "".join(f"{m:>10s}" for m in SHOWN))
    line("0 (cross-encoder)", [judge(q, -matrix[rows_of[q], NAMES.index("ce_rank")]) for q in scored])

    rng = np.random.default_rng(args.seed)
    for n in sizes:
        per_question = []
        for held in scored:
            others = [q for q in questions if q != held]
            got = []
            for _ in range(1 if n == everyone else args.draws):
                picked = sorted(rng.choice(others, size=n, replace=False).tolist())
                model = fit(lgb, matrix, labels, rows_of, picked, *FIXED)
                got.append(judge(held, model.predict(matrix[rows_of[held]])))
            per_question.append({m: np.mean([g[m] for g in got]) for m in SHOWN})
        line(str(n), per_question)


if __name__ == "__main__":
    main()
