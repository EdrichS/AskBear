"""Build the index: read the corpus once and write index/askbear.npz.

    .venv/bin/python build_index.py

--no-stemming and --no-course-codes build the index without that step, to measure what it adds.
"""
import argparse
import time

import engine


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--corpus", default=str(engine.CORPUS))
    ap.add_argument("--out", default=str(engine.INDEX))
    ap.add_argument("--no-stemming", action="store_true")
    ap.add_argument("--no-course-codes", action="store_true")
    args = ap.parse_args()

    start = time.time()
    passages, terms, postings = engine.build(args.corpus, args.out, not args.no_stemming,
                                             not args.no_course_codes)
    print(f"indexed {passages:,} passages: {terms:,} terms, {postings:,} postings, "
          f"in {time.time() - start:.0f} s")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
