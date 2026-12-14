# AskBear

Ask a question about NYIT and get the passages that answer it: a search engine and an ML
reranker over 41,725 passages scraped from NYIT's public websites. CSCI 426 group project.

## Run it

```bash
git clone https://github.com/EdrichS/AskBear
cd AskBear
python run.py
```

`run.py` unpacks the corpus, makes the Python environment, builds the index, saves the test
runs and opens the web app at http://127.0.0.1:8426. It needs Python 3.11 or later and, the
first time, the network (about 1 GB of packages and a 91 MB model); the first run takes a few
minutes, later ones a few seconds. `python run.py --help` lists the options.

To reach it from other devices:

- **Same network:** `python run.py --host 0.0.0.0`, then open `http://<the computer's address>:8426`.
- **Anywhere:** leave it running and, in a second terminal, open a tunnel to port 8426, for
  example `ngrok http 8426` or `cloudflared tunnel --url http://127.0.0.1:8426`. The tunnel
  prints the public link. The app has no password: anyone with the link can use it.

## What is where

| Folder | What | Notes |
|---|---|---|
| `NYITSCRAPE/` | The scraper that collected the data | `NYITSCRAPE/Scraper_README.md` |
| `dataset/` | The search corpus, compressed (`corpus.jsonl.gz`, 41,725 passages) | written by the scraper |
| `search/` | The index and BM25F search: the top 100 passages for a question | `search/engine.py` |
| `reranker/` | The cross-encoder and the second model, the 50 test questions, the scoring | `reranker/README.md` |
| `app/` | The web app | `app/README.md` |
