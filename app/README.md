# The web app

One page to ask AskBear a question: the search engine (`search/`) finds 100 candidate passages,
the cross-encoder (`reranker/rerank.py`) re-scores them, and the page shows the top 3 with their
links and the lines that match.

## How to run it

From the repository root, `python run.py` sets everything up and starts it (see the main
`README.md`). By hand, from this folder, with the corpus unpacked and the index built
(`search/build_index.py`):

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python server.py
```

It opens http://127.0.0.1:8426 in the browser. `--port` picks another port, `--host 0.0.0.0`
lets other computers on the network reach it, `--no-open` leaves the browser alone. The first
start downloads the reranker's model (91 MB); after that it runs with the network off.

## What is on the page

- **Ask.** Type a question or pick an example. Search results show at once (a few milliseconds);
  the reranked top 3 replace them about 2 seconds later, each saying where search alone had it.
  The switch shows search alone again. The strip above the results shows the funnel: 41,725
  passages, 100 candidates, top 3, with the time of each stage. The address holds the question,
  so a result can be linked and reloaded.
- **Test questions.** The 50 labeled questions with each saved run's top 3 side by side, the
  labeled answers marked, and the table of the four measures. It reads `reranker/runs/all_bm25.jsonl`,
  `all_rerank.jsonl` and, if present, `all_ltr.jsonl` when the server starts, so it needs no model.

## How it is built

- `server.py`: the standard library's HTTP server, with four JSON addresses (`/api/status`,
  `/api/search`, `/api/rerank`, `/api/tests`). It listens on this computer only unless `--host` says otherwise.
- `index.html`: one static page, no build step, nothing loaded from the network.
- Without PyTorch installed the server still starts and the page shows search results only.
