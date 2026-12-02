"""Step 4: scoring. Each run is judged against the labeled answers, then two runs are compared.

    .venv/bin/python score.py --check
    .venv/bin/python score.py --qrels qrels.provisional.txt runs/bm25.jsonl runs/rerank.jsonl

The labels are read in the TREC qrels shape, one line per question and passage:

    q11 0 page-4a1db60f8d-s018 2

where the last number is the grade (0 = not relevant). Lines starting with # are skipped.

The measures, as defined in the course (Lectures 6 and 7), each averaged over the questions:

    P@3         relevant passages among the first 3, divided by 3
    MRR         1 / rank of the first relevant passage (0 if the run has none)
    nDCG@10     DCG = g1 + g2/log2(2) + g3/log2(3) + ..., where g is the grade at each rank, divided
                by the DCG of the ideal ranking: every labeled passage, best grade first
    Recall@100  relevant passages among the first 100, divided by all relevant passages

Many tools divide every rank, the first included, by log2(rank + 1) instead; their nDCG differs a little.

With two runs, the second is compared with the first by a paired t-test on the per-question
differences: t = mean / (standard deviation / sqrt(N)), with N - 1 degrees of freedom. The p-value is
one-sided: the chance of a t at least this large if the second run were no better than the first.

Passages that are near-copies of each other share metadata["dup_group"] in the corpus and count as one
passage, in the labels and in the runs. A question with no relevant label is left out of the averages.
"""
import argparse
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPUS = HERE.parent / "NYITSCRAPE" / "data" / "processed" / "corpus.jsonl"
MEASURES = ["P@3", "MRR", "nDCG@10", "Recall@100"]


def dcg(grades):
    """The course's DCG: the first grade in full, each later one divided by log2 of its rank."""
    return sum(g if rank == 1 else g / math.log2(rank) for rank, g in enumerate(grades, start=1))


def measures(ranking, grades):
    """The four measures for one question. ranking: passage ids, best first. grades: id -> grade."""
    got = [grades.get(pid, 0) for pid in ranking]
    relevant = sum(1 for g in grades.values() if g > 0)
    first = next((rank for rank, g in enumerate(got, start=1) if g > 0), None)
    ideal = sorted(grades.values(), reverse=True)
    return {"P@3": sum(1 for g in got[:3] if g > 0) / 3,
            "MRR": 1 / first if first else 0.0,
            "nDCG@10": dcg(got[:10]) / dcg(ideal[:10]),
            "Recall@100": sum(1 for g in got[:100] if g > 0) / relevant}


def paired_t(first, second):
    """t, degrees of freedom and one-sided p-value for 'second is better than first'."""
    from scipy import stats

    diffs = [b - a for a, b in zip(first, second)]
    n = len(diffs)
    mean = sum(diffs) / n
    sd = math.sqrt(sum((d - mean) ** 2 for d in diffs) / (n - 1))
    if sd == 0:
        return None, n - 1, None
    t = mean / (sd / math.sqrt(n))
    return t, n - 1, float(stats.t.sf(t, n - 1))


def read_qrels(path, group_of):
    """qid -> {passage: grade}, keeping the best grade when near-copies are both labeled."""
    qrels = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            qid, _, pid, grade = line.split()
            if pid not in group_of:
                raise SystemExit(f"{path}: {pid} is not in the corpus")
            key = group_of[pid] or pid
            grades = qrels.setdefault(qid, {})
            grades[key] = max(grades.get(key, 0), int(grade))
    return qrels


def read_run(path, group_of):
    """(run name, qid -> passage ids in rank order)."""
    name, run = Path(path).stem, {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            q = json.loads(line)
            name = q.get("run", name)
            ordered = sorted(q["candidates"], key=lambda c: c["rank"])
            run[q["qid"]] = [group_of[c["id"]] or c["id"] for c in ordered]
    return name, run


def check():
    """A question worked by hand: the script must give the same numbers."""
    ranking = ["p1", "p2", "p3", "p4", "p5"]
    grades = {"p2": 2, "p4": 1, "p9": 1}          # p9 is relevant and was not retrieved
    # P@3: only p2 in the first three, 1/3. MRR: first relevant at rank 2, 1/2.
    # DCG = 0 + 2/log2(2) + 0 + 1/log2(4) = 2.5. Ideal order 2, 1, 1: 2 + 1/1 + 1/log2(3) = 3.63093.
    # nDCG = 2.5 / 3.63093 = 0.68853. Recall: 2 of 3 relevant passages retrieved.
    expected = {"P@3": 1 / 3, "MRR": 0.5, "nDCG@10": 2.5 / (3 + 1 / math.log2(3)), "Recall@100": 2 / 3}
    by_hand = {"P@3": "0.3333", "MRR": "0.5000", "nDCG@10": "0.6885", "Recall@100": "0.6667"}
    got = measures(ranking, grades)
    ok = True
    for m in MEASURES:
        same = abs(got[m] - expected[m]) < 1e-12 and f"{got[m]:.4f}" == by_hand[m]
        ok &= same
        print(f"{m:11s} by hand {by_hand[m]}   script {got[m]:.4f}   {'ok' if same else 'DIFFERENT'}")
    # Differences 0.2, 0.0, 0.4, 0.2: mean 0.2, standard deviation sqrt(0.08 / 3), t = sqrt(6) = 2.4495.
    # The t table for 3 degrees of freedom, one tail: 2.353 at 0.05 and 3.182 at 0.025.
    t, df, p = paired_t([0.1, 0.5, 0.2, 0.3], [0.3, 0.5, 0.6, 0.5])
    same = abs(t - math.sqrt(6)) < 1e-9 and df == 3 and 0.025 < p < 0.05
    ok &= same
    print(f"t-test      by hand t = 2.4495, 3 degrees of freedom, p between 0.025 and 0.05   "
          f"script t = {t:.4f}, {df}, p = {p:.4f}   {'ok' if same else 'DIFFERENT'}")
    if not ok:
        raise SystemExit("the check failed")
    print("all checks passed")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="*", help="one or two run files, as written by make_candidates.py and rerank.py")
    ap.add_argument("--qrels", help="the labels, in the TREC qrels shape")
    ap.add_argument("--check", action="store_true", help="score a question worked by hand, then stop")
    ap.add_argument("--per-question", action="store_true", help="also print every question's numbers")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.qrels or not 1 <= len(args.runs) <= 2:
        ap.error("give --qrels and one or two run files, or --check")

    group_of = {}
    with open(CORPUS, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            group_of[rec["id"]] = rec["metadata"].get("dup_group")
    qrels = read_qrels(args.qrels, group_of)
    runs = [read_run(path, group_of) for path in args.runs]

    scored = sorted(qid for qid, grades in qrels.items() if any(g > 0 for g in grades.values()))
    for name, run in runs:
        if missing := [qid for qid in scored if qid not in run]:
            raise SystemExit(f"run {name} has no results for {', '.join(missing)}")
    unlabeled = sorted(set(runs[0][1]) - set(scored))
    print(f"{len(scored)} questions scored, {sum(len(qrels[q]) for q in scored)} labeled passages"
          + (f"; left out, no relevant label: {', '.join(unlabeled)}" if unlabeled else ""))

    table = {name: {qid: measures(run[qid], qrels[qid]) for qid in scored} for name, run in runs}
    names = [name for name, _ in runs]
    print(f"\n{'':11s}" + "".join(f"{name:>15s}" for name in names)
          + ("   difference       t   p (one-sided)" if len(names) == 2 else ""))
    for m in MEASURES:
        means = [sum(table[name][qid][m] for qid in scored) / len(scored) for name in names]
        line = f"{m:11s}" + "".join(f"{mean:15.4f}" for mean in means)
        if len(names) == 2:
            t, df, p = paired_t(*([table[name][qid][m] for qid in scored] for name in names))
            line += f"{means[1] - means[0]:+13.4f}" + (f"{t:8.2f}{p:16.4f}" if t is not None else f"{'-':>8s}{'-':>16s}")
        print(line)
    if len(names) == 2:
        print(f"\nt-test on {len(scored)} questions, {len(scored) - 1} degrees of freedom; "
              f"p below 0.05 means {names[1]} is better than {names[0]} beyond chance")

    if args.per_question:
        for m in MEASURES:
            print(f"\n{m}\n{'':6s}" + "".join(f"{name:>15s}" for name in names))
            for qid in scored:
                print(f"{qid:6s}" + "".join(f"{table[name][qid][m]:15.4f}" for name in names))


if __name__ == "__main__":
    main()
