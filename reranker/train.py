"""Step 8: the second model. LambdaMART learns to rank each question's 100 candidates from features.

    .venv/bin/python train.py
    .venv/bin/python train.py --tune
    .venv/bin/python train.py --train runs/features.tsv --test runs/new_features.tsv --out runs/new_ltr.jsonl

Reads runs/features.tsv (written by features.py with --qrels, so that it has labels). The model is
LightGBM's LambdaMART: boosted trees trained to put the higher-graded passages first.

With only 20 labeled questions there is no separate test set, so the test is leave-one-question-out:
for each question, a model is trained on the other 19 and ranks that question's candidates. Every
question is ranked by a model that never saw it. The 20 rankings go to runs/ltr.jsonl, in the shape
score.py reads:

    .venv/bin/python score.py --qrels qrels.txt runs/rerank.jsonl runs/ltr.jsonl

Without --tune the settings are FIXED below. They were set before the first run and are not tuned on
these questions: small trees (7 leaves, at least 20 rows in a leaf), 100 of them, learning rate 0.05,
everything else LightGBM's default.

With --tune the settings are chosen, and the question being tested never takes part in the choice.
For each held-out question, the other 19 play training and validation data in turn: every setting in
the grid below is trained on 18 of them and judged on the 19th (nDCG@10, the course's form, on that
question's candidates), once for each of the 19. The setting with the best average is then retrained
on all 19 and ranks the held-out question. Equal averages go to the simpler setting. The rankings go
to runs/ltr_tuned.jsonl. The grid was also fixed before the first run.

With --train and --test there are two tables with different questions: one model with the FIXED
settings is trained on all the questions of the first and ranks each question of the second once.
"""
import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np

from score import dcg

HERE = Path(__file__).resolve().parent
NUMBERS = ["bm25_score", "bm25_rank", "ce_score", "ce_rank", "source_weight", "words"]
CATEGORIES = ["source", "site", "page_type"]
NAMES = NUMBERS + CATEGORIES
PARAMS = {"objective": "lambdarank", "learning_rate": 0.05,
          # the same result on every run
          "seed": 0, "deterministic": True, "force_row_wise": True, "num_threads": 1, "verbose": -1}
# A setting is (leaves in a tree, fewest rows allowed in a leaf, number of trees).
FIXED = (7, 20, 100)
GRID = [(leaves, min_rows, rounds)                  # simplest first; FIXED is one of them
        for leaves in (3, 7, 15) for min_rows in (20, 5) for rounds in (25, 50, 100, 200)]


def read_table(path):
    """The rows of one features table, which must have labels."""
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    if "label" not in rows[0]:
        raise SystemExit(f"{path} has no label column: run features.py with --qrels first")
    return rows


def load(*paths):
    """The rows sorted by question, the feature matrix, the labels and each row's question.

    Several tables are read as one, so that a category has the same number in each of them."""
    rows = sorted((r for path in paths for r in read_table(path)), key=lambda r: r["qid"])
    # A category becomes a whole number; an empty cell becomes "missing" (NaN, or -1 for a category).
    codes = {col: {value: n for n, value in enumerate(sorted({r[col] for r in rows} - {""}))}
             for col in CATEGORIES}
    matrix = np.array([[float(r[col]) if r[col] != "" else np.nan for col in NUMBERS]
                       + [codes[col].get(r[col], -1) for col in CATEGORIES] for r in rows], dtype=float)
    labels = np.array([int(r["label"]) for r in rows])
    return rows, matrix, labels, np.array([r["qid"] for r in rows])


def first_relevant(ranked_rows):
    """The rank of the first labeled passage in a list of rows, best first; None if there is none."""
    return next((n for n, r in enumerate(ranked_rows, start=1) if int(r["label"]) > 0), None)


def fit(lgb, matrix, labels, rows_of, questions, leaves, min_rows, rounds):
    """A LambdaMART model trained on these questions."""
    take = np.concatenate([rows_of[q] for q in questions])
    data = lgb.Dataset(matrix[take], label=labels[take], group=[len(rows_of[q]) for q in questions],
                       feature_name=NAMES, categorical_feature=CATEGORIES)
    return lgb.train({**PARAMS, "num_leaves": leaves, "min_data_in_leaf": min_rows}, data, num_boost_round=rounds)


def order(matrix, take, scores):
    """A question's row numbers, best model score first; equal scores keep the cross-encoder's order."""
    return take[np.lexsort((matrix[take, NAMES.index("ce_rank")], -scores))]


def tune(lgb, matrix, labels, rows_of, questions):
    """held-out question -> the setting that ranks the other questions best, each left out in turn."""
    judged = [q for q in questions if labels[rows_of[q]].max() > 0]   # nDCG needs a labeled candidate
    shapes = sorted({(leaves, min_rows) for leaves, min_rows, _ in GRID})
    most = max(rounds for _, _, rounds in GRID)
    # ndcg[setting][held, v]: question v's nDCG@10 under a model that saw neither held nor v.
    # One model serves both (a, b) and (b, a), and its first k trees are the model with k trees.
    ndcg = {setting: {} for setting in GRID}
    for a, b in combinations(questions, 2):
        others = [q for q in questions if q not in (a, b)]
        for leaves, min_rows in shapes:
            model = fit(lgb, matrix, labels, rows_of, others, leaves, min_rows, most)
            for held, v in ((a, b), (b, a)):
                if v not in judged:
                    continue
                for rounds in sorted({r for l, m, r in GRID if (l, m) == (leaves, min_rows)}):
                    scores = model.predict(matrix[rows_of[v]], num_iteration=rounds)
                    got = labels[order(matrix, rows_of[v], scores)].tolist()
                    ndcg[leaves, min_rows, rounds][held, v] = dcg(got[:10]) / dcg(sorted(got, reverse=True)[:10])
    chosen = {}
    for held in questions:
        means = [np.mean([ndcg[setting][held, v] for v in judged if v != held]) for setting in GRID]
        chosen[held] = GRID[int(np.argmax(means))]      # the first of equal averages: the simplest
    return chosen


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--features", default=str(HERE / "runs" / "features.tsv"))
    ap.add_argument("--tune", action="store_true", help="choose the settings for each question from the other 19")
    ap.add_argument("--train", help="with --test: train one model on every question of this features table")
    ap.add_argument("--test", help="with --train: rank the questions of this features table, none of them trained on")
    ap.add_argument("--out", help="default: runs/ltr.jsonl, or runs/ltr_tuned.jsonl with --tune")
    args = ap.parse_args()
    if bool(args.train) != bool(args.test) or (args.train and (args.tune or not args.out)):
        ap.error("--train and --test go together, with --out and without --tune")

    import lightgbm as lgb       # imported here so that load() can be used without it installed

    rows, matrix, labels, qids = load(args.train, args.test) if args.test else load(args.features)
    questions = sorted(set(qids))
    rows_of = {q: np.flatnonzero(qids == q) for q in questions}
    print(f"{len(rows):,} rows, {len(questions)} questions, {int((labels > 0).sum())} labeled passages among them")

    shared = None                 # with --train and --test: the one model that ranks every test question
    if args.test:
        seen = sorted({r["qid"] for r in read_table(args.train)})
        questions = sorted({r["qid"] for r in read_table(args.test)})
        if set(seen) & set(questions):
            raise SystemExit(f"in both tables: {', '.join(sorted(set(seen) & set(questions)))}")
        shared = fit(lgb, matrix, labels, rows_of, seen, *FIXED)
        print(f"trained on {len(seen)} questions ({seen[0]} to {seen[-1]}), ranking {len(questions)} others")

    if args.tune:
        pairs = len(questions) * (len(questions) - 1) // 2
        print(f"tuning: {len(GRID)} settings, {pairs * len({s[:2] for s in GRID}):,} models to train")
        chosen = tune(lgb, matrix, labels, rows_of, questions)
    else:
        chosen = {q: FIXED for q in questions}

    out_path = Path(args.out or HERE / "runs" / ("ltr_tuned.jsonl" if args.tune else "ltr.jsonl"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    gain = np.zeros(len(NAMES))
    print(f"\n{'':6s}{'leaves':>8s}{'min rows':>10s}{'trees':>7s}   first labeled passage at rank:"
          f"{'cross-encoder':>15s}{'LambdaMART':>12s}")
    with open(out_path, "w", encoding="utf-8") as out:
        for held in questions:
            leaves, min_rows, rounds = chosen[held]
            model = shared or fit(lgb, matrix, labels, rows_of, [q for q in questions if q != held],
                                  leaves, min_rows, rounds)
            gain += model.feature_importance(importance_type="gain")

            take = rows_of[held]
            scores = model.predict(matrix[take])
            score_of = dict(zip(take.tolist(), scores))
            ranked = [(rows[i], score_of[i]) for i in order(matrix, take, scores).tolist()]
            candidates = [{"rank": n, "id": r["id"], "score": round(float(s), 4),
                           "ce_rank": int(r["ce_rank"]), "bm25_rank": int(r["bm25_rank"])}
                          for n, (r, s) in enumerate(ranked, start=1)]
            if len({c["id"] for c in candidates}) != len(take):
                raise SystemExit(f"{held}: the ranking lost or repeated a candidate")
            out.write(json.dumps({"qid": held, "run": "lmart-tuned" if args.tune else "lambdamart",
                                  "candidates": candidates}) + "\n")

            before = first_relevant(sorted((rows[i] for i in take), key=lambda r: int(r["ce_rank"])))
            after = first_relevant([r for r, _ in ranked])
            print(f"{held:6s}{leaves:8d}{min_rows:10d}{rounds:7d}{'':33s}{str(before or '-'):>15s}{str(after or '-'):>12s}")

    print(f"\nwrote {len(questions)} questions to {out_path}")
    if args.tune:
        print("\nsettings chosen (leaves, min rows, trees):")
        for (leaves, min_rows, rounds), n in Counter(chosen.values()).most_common():
            print(f"  {leaves:2d}, {min_rows:2d}, {rounds:3d}   for {n} of {len(questions)} questions"
                  + ("   (the fixed setting)" if (leaves, min_rows, rounds) == FIXED else ""))
    print(f"\nshare of the trees' gain by feature, summed over the {len(questions)} models:")
    for name, share in sorted(zip(NAMES, gain / gain.sum()), key=lambda pair: -pair[1]):
        print(f"  {name:14s}{share:6.1%}")


if __name__ == "__main__":
    main()
