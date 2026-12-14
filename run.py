"""Set up AskBear from a fresh clone and start the web app. One command, any system:

    python run.py

Each step is skipped when its result is already there:

    1. unpack the corpus    dataset/corpus.jsonl.gz -> NYITSCRAPE/data/processed/corpus.jsonl
    2. the environment      app/.venv with the packages of app/requirements.txt
    3. build the index      search/index/askbear.npz                     (about 10 s)
    4. the saved runs       reranker/runs/all_bm25.jsonl, all_rerank.jsonl, for the Test
                            questions tab                                (about 2 minutes, once)
    5. start the web app    app/server.py, on http://127.0.0.1:8426

    python run.py --host 0.0.0.0     also reachable from other computers on the network
    python run.py --port 9000        another port
    python run.py --no-open          do not open the browser
    python run.py --skip-runs        skip step 4; the Test questions tab then says it has no runs
    python run.py --setup-only       steps 1 to 4, then stop

It needs Python 3.11 or later (3.12 is what it was built with) and, the first time, the network:
about 1 GB of packages and the reranker's model (91 MB). After that it runs with the network off.
With uv installed (https://docs.astral.sh/uv/) the environment is made with Python 3.12 whatever
Python runs this file.
"""
import argparse
import gzip
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORPUS_GZ = ROOT / "dataset" / "corpus.jsonl.gz"
CORPUS = ROOT / "NYITSCRAPE" / "data" / "processed" / "corpus.jsonl"
VENV = ROOT / "app" / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "app" / "requirements.txt"
INDEX = ROOT / "search" / "index" / "askbear.npz"
RUNS = ROOT / "reranker" / "runs"
# Titles hold characters a Windows console cannot print in its default encoding.
ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def say(text):
    print(f"\n== {text}", flush=True)


def run(command, cwd=ROOT):
    subprocess.run([str(c) for c in command], cwd=cwd, env=ENV, check=True)


def works(*modules):
    """Whether the environment exists and can import the modules."""
    if not PYTHON.exists():
        return False
    check = subprocess.run([str(PYTHON), "-c", "import " + ", ".join(modules)], env=ENV, capture_output=True)
    return check.returncode == 0


def unpack_corpus():
    if CORPUS.exists():
        return
    say(f"1. unpacking the corpus to {CORPUS.relative_to(ROOT)}")
    CORPUS.parent.mkdir(parents=True, exist_ok=True)
    part = CORPUS.with_suffix(".part")
    with gzip.open(CORPUS_GZ, "rb") as src, open(part, "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    part.replace(CORPUS)


def make_environment():
    if works("numpy", "snowballstemmer", "scipy", "sentence_transformers"):
        return
    say("2. making the environment in app/.venv (about 1 GB of packages the first time)")
    uv = shutil.which("uv")
    if uv:
        if not PYTHON.exists():
            run([uv, "venv", "--python", "3.12", VENV])
        run([uv, "pip", "install", "--python", PYTHON, "-r", REQUIREMENTS])
    else:
        if sys.version_info < (3, 11):
            raise SystemExit("Python 3.11 or later is needed (or install uv, which fetches Python 3.12 itself)")
        if not PYTHON.exists():
            run([sys.executable, "-m", "venv", VENV])
        run([PYTHON, "-m", "pip", "install", "--upgrade", "pip"])
        run([PYTHON, "-m", "pip", "install", "-r", REQUIREMENTS])


def build_index():
    if INDEX.exists():
        return
    say("3. building the index")
    run([PYTHON, "build_index.py"], cwd=ROOT / "search")


def save_runs():
    if not (RUNS / "all_bm25.jsonl").exists():
        say("4. search: the top 100 passages for the 50 test questions")
        run([PYTHON, "make_candidates.py"], cwd=ROOT / "search")
    if not (RUNS / "all_rerank.jsonl").exists():
        say("4. reranker: re-scoring them (about 2 minutes; the first run downloads the model)")
        part = RUNS / "all_rerank.part"
        run([PYTHON, "rerank.py", "--candidates", RUNS / "all_bm25.jsonl", "--out", part], cwd=ROOT / "reranker")
        part.replace(RUNS / "all_rerank.jsonl")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8426)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--skip-runs", action="store_true")
    ap.add_argument("--setup-only", action="store_true")
    args = ap.parse_args()

    unpack_corpus()
    make_environment()
    build_index()
    if not args.skip_runs:
        save_runs()
    if args.setup_only:
        return say("set up; start the web app with: python run.py")
    say("5. starting the web app")
    command = [PYTHON, "server.py", "--host", args.host, "--port", args.port] + (["--no-open"] if args.no_open else [])
    try:
        run(command, cwd=ROOT / "app")
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)


if __name__ == "__main__":
    main()
