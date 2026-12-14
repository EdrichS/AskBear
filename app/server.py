"""AskBear in the browser: type a question, get the passages that answer it.

    .venv/bin/python server.py

It serves one page (index.html) and a small JSON API on http://127.0.0.1:8426, and opens the page.
Only the standard library is used for the server; nothing is fetched from the network.

    /api/status       what is loaded
    /api/search?q=    the search engine's best passages (search/engine.py), in a few milliseconds
    /api/rerank?q=    the same top 100 re-scored by the cross-encoder (reranker/rerank.py), in seconds
    /api/tests        the 50 test questions, their labeled answers and the saved runs' top 3

The reranker loads in the background, so search answers at once. Without PyTorch installed the page
still works and shows search results only.
"""
import argparse
import json
import os
import re
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
RERANKER = HERE.parent / "reranker"
sys.path[:0] = [str(HERE.parent / "search"), str(RERANKER)]

import engine  # noqa: E402  (search/engine.py)
import score  # noqa: E402   (reranker/score.py)

CANDIDATES = 100          # passages handed to the reranker
SHOWN = 10                # passages sent to the page
KINDS = {"section": "Web page", "document": "Document", "course": "Course"}
RUNS = [("search", "Search (BM25F)", "all_bm25.jsonl"),
        ("rerank", "Search + reranker", "all_rerank.jsonl"),
        ("ltr", "Search + reranker + second model", "all_ltr.jsonl")]
WORD = re.compile(r"[A-Za-z0-9]+")


class AskBear:
    def __init__(self):
        started = time.perf_counter()
        self.index = engine.Index()
        self.records = {}
        with open(engine.CORPUS, encoding="utf-8") as fh:
            for line in fh:
                record = json.loads(line)
                self.records[record["id"]] = record
        self.model, self.model_state, self.model_error = None, "loading", ""
        self.model_lock = threading.Lock()
        self.reranked = {}                 # question -> answer, so a repeated question is instant
        self.tests = self.read_tests()
        print(f"index and {len(self.records):,} passages ready in {time.perf_counter() - started:.1f} s")
        threading.Thread(target=self.load_model, daemon=True).start()

    def load_model(self):
        try:
            import rerank
            cached = (Path.home() / ".cache" / "huggingface" / "hub"
                      / ("models--" + rerank.MODEL.replace("/", "--")) / "snapshots" / rerank.REVISION)
            if cached.exists():            # already downloaded: do not ask the network for anything
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
            started = time.perf_counter()
            self.model = rerank.Reranker()
            self.model.score("warm up", ["warm up"])
            self.model_state = "ready"
            print(f"reranker ready in {time.perf_counter() - started:.1f} s")
        except Exception as error:         # no PyTorch, or no model and no network
            self.model_state, self.model_error = "unavailable", f"{type(error).__name__}: {error}"
            print(f"reranker unavailable, showing search results only ({self.model_error})")

    # ---- one question ----

    def candidates(self, question, k):
        """The search engine's best k passages that match at least one word: [(id, score)]."""
        return [(pid, s) for pid, s in self.index.search(question, k) if s > 0]

    def card(self, pid, question_terms, **extra):
        record = self.records[pid]
        return {"id": pid, "title": record["title"], "url": record["url"],
                "site": urlsplit(record["url"]).netloc, "kind": KINDS.get(record["source"], record["source"]),
                "excerpt": excerpt(record["text"], question_terms), **extra}

    def search(self, question):
        started = time.perf_counter()
        terms = marked_terms(question)
        found = self.candidates(question, CANDIDATES)
        ms = (time.perf_counter() - started) * 1000
        results = [self.card(pid, terms, rank=rank, score=round(s, 2))
                   for rank, (pid, s) in enumerate(found[:SHOWN], start=1)]
        return {"question": question, "results": results, "candidates": len(found),
                "passages": self.index.n, "ms": round(ms, 1)}

    def rerank(self, question):
        if self.model_state != "ready":
            return {"error": "the reranker is " + self.model_state}
        if question in self.reranked:
            return self.reranked[question]
        import rerank
        terms = marked_terms(question)
        found = self.candidates(question, CANDIDATES)
        before = [{"rank": rank, "id": pid, "score": s} for rank, (pid, s) in enumerate(found, start=1)]
        started = time.perf_counter()
        with self.model_lock:
            scores = self.model.score(question, [self.records[c["id"]]["text"] for c in before]) if before else []
        seconds = time.perf_counter() - started
        results = [self.card(c["id"], terms, rank=c["rank"], score=round(c["score"], 2), search_rank=c["bm25_rank"])
                   for c in rerank.rerank(before, scores)[:SHOWN]]
        answer = {"question": question, "results": results, "candidates": len(before), "seconds": round(seconds, 1)}
        self.reranked[question] = answer
        return answer

    # ---- the test questions ----

    def read_tests(self):
        """The test questions with their labels, and each saved run's top 3 and scores."""
        group_of = {pid: r["metadata"].get("dup_group") for pid, r in self.records.items()}
        questions, qrels = [], {}
        for table, labels in (("questions.tsv", "qrels.txt"), ("questions_new.tsv", "qrels_new.txt")):
            if not (RERANKER / table).exists() or not (RERANKER / labels).exists():
                continue
            lines = (RERANKER / table).read_text(encoding="utf-8").splitlines()[1:]
            questions += [dict(zip(("qid", "group", "question"), line.split("\t"))) for line in lines if line.strip()]
            qrels.update(score.read_qrels(RERANKER / labels, group_of))
        questions = [q for q in questions if any(g > 0 for g in qrels.get(q["qid"], {}).values())]
        runs = []
        for key, name, filename in RUNS:
            path = RERANKER / "runs" / filename
            if not path.exists():
                continue
            ranked = {}
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    q = json.loads(line)
                    ranked[q["qid"]] = [c["id"] for c in sorted(q["candidates"], key=lambda c: c["rank"])]
            if any(q["qid"] not in ranked for q in questions):
                continue
            per = {q["qid"]: score.measures([group_of[p] or p for p in ranked[q["qid"]]], qrels[q["qid"]])
                   for q in questions}
            means = {m: sum(v[m] for v in per.values()) / len(per) for m in score.MEASURES}
            runs.append({"key": key, "name": name, "means": means, "ranked": ranked, "per": per})
        out = []
        for q in questions:
            grades = qrels[q["qid"]]
            row = {**q, "labeled": sum(1 for g in grades.values() if g > 0), "runs": {}}
            for run in runs:
                top = []
                for pid in run["ranked"][q["qid"]][:3]:
                    record = self.records[pid]
                    top.append({"title": record["title"], "url": record["url"],
                                "grade": grades.get(group_of[pid] or pid, 0)})
                row["runs"][run["key"]] = {"top": top, "found": round(run["per"][q["qid"]]["Recall@100"], 2)}
            out.append(row)
        return {"questions": out, "measures": score.MEASURES,
                "runs": [{"key": r["key"], "name": r["name"], "means": r["means"]} for r in runs]}


def marked_terms(question):
    """The question's terms worth marking in an excerpt: not the single letters of "B.S."."""
    return {t for t in engine.tokenize(question) if len(t) > 1}


def excerpt(text, question_terms, lines=2, width=260):
    """The lines of a passage that share the most words with the question, as pieces to mark.

    Returns a list of lines; each line is a list of [text, matches] pieces, where matches says the
    piece is a word of the question (after stemming).
    """
    body = [line.strip() for line in text.split("\n")[1:] if line.strip()]    # line 1 repeats the title
    if not body:
        body = [text.strip()]

    def hits(line):
        return len(question_terms & set(engine.tokenize(line)))

    best = sorted(sorted(range(len(body)), key=lambda i: -hits(body[i]))[:lines])
    out = []
    for i in best:
        line = body[i]
        if len(line) > width:              # keep the window of the line that starts near its first match
            first = next((m.start() for m in WORD.finditer(line)
                          if question_terms & set(engine.tokenize(m.group()))), 0)
            start = max(0, min(first - 60, len(line) - width))
            if start:
                start = line.find(" ", start) + 1
            line = ("… " if start else "") + line[start:start + width].rstrip() + (" …" if start + width < len(line) else "")
        pieces, at = [], 0
        for m in WORD.finditer(line):
            if question_terms & set(engine.tokenize(m.group())):
                if m.start() > at:
                    pieces.append([line[at:m.start()], False])
                pieces.append([m.group(), True])
                at = m.end()
        if at < len(line):
            pieces.append([line[at:], False])
        out.append(pieces)
    return out


class Handler(BaseHTTPRequestHandler):
    bear = None

    def do_GET(self):
        url = urlsplit(self.path)
        question = " ".join(parse_qs(url.query).get("q", [""])[0].split())[:300]
        bear = self.bear
        if url.path == "/":
            return self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if url.path == "/api/status":
            return self.send_json({"passages": bear.index.n, "reranker": bear.model_state,
                                   "tests": len(bear.tests["questions"])})
        if url.path == "/api/search":
            return self.send_json(bear.search(question))
        if url.path == "/api/rerank":
            return self.send_json(bear.rerank(question))
        if url.path == "/api/tests":
            return self.send_json(bear.tests)
        self.send(404, b"not found", "text/plain")

    def send_json(self, data):
        self.send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):          # one line per question is enough; see main()
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1",
                    help="127.0.0.1 (default): this computer only. 0.0.0.0: other computers on the network too")
    ap.add_argument("--port", type=int, default=8426)
    ap.add_argument("--no-open", action="store_true", help="do not open the page in the browser")
    args = ap.parse_args()

    try:
        server = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError:
        raise SystemExit(f"port {args.port} is taken by another program: try --port {args.port + 1}")
    Handler.bear = AskBear()
    address = f"http://127.0.0.1:{args.port}"
    print(f"AskBear is at {address}   (Ctrl+C stops it)")
    if args.host != "127.0.0.1":
        print(f"other computers reach it at http://<this computer's address>:{args.port}; it has no password")
    if not args.no_open:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
