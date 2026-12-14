# AskBear: notes for an agent

To set up and start the web app from a fresh clone, run one command from the repository root
and leave it running (it is a server; run it in the background):

    python run.py --no-open

- It is ready when it prints `AskBear is at http://127.0.0.1:8426`. The reranker loads a little
  later and prints `reranker ready`; until then the page shows search results only.
- Check it with `curl http://127.0.0.1:8426/api/status`: `"reranker": "ready"` means all of it is up.
- The first run needs the network (about 1 GB of packages, a 91 MB model) and takes a few
  minutes. Every step is skipped when its result exists, so running it again is safe.
- Python 3.11 or later is needed. If `uv` is installed, `run.py` uses it and fetches Python 3.12
  itself. On Windows use `py run.py --no-open` if `python` is not on the path.
- On Linux, pip's default PyTorch includes GPU libraries (several GB). The app only needs the
  CPU: to save the download, first run
  `python -m venv app/.venv && app/.venv/bin/pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu`,
  then `python run.py`.
- If port 8426 is taken, add `--port 8427`.

To make it reachable from outside the computer (for a presentation): keep `run.py` running and
start a tunnel to the port, `ngrok http 8426` or
`cloudflared tunnel --url http://127.0.0.1:8426`, then give the user the public link it prints.
For the local network only, start with `--host 0.0.0.0` instead. The app has no password.

Layout and details: `README.md`, then `search/README.md`, `reranker/README.md`, `app/README.md`.
Do not commit `app/.venv`, `search/index/`, `reranker/runs/` or `NYITSCRAPE/data/`: all are
rebuilt by `run.py`.
