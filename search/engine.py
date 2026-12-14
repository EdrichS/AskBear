"""The search engine: an inverted index over the corpus, scored with BM25F.

Each passage is indexed in three fields:

    title    the record's title (page title and section heading, course code and name, document name)
    context  where the passage sits: breadcrumbs, heading path, program, school, degree, subject,
             and the words of the page address
    body     the passage text

Text is lower-cased, split into runs of letters and digits, stripped of very common words and
stemmed (Snowball English, also called Porter2). A course code such as "CSCI 335" also yields the
joined term "csci335", so the code matches as a unit.

BM25F (Robertson and Zaragoza, 2009) for a question q and a passage d:

    tf'(t, d) = sum over fields f of  w_f * tf(t, d, f) / (1 - b_f + b_f * len(d, f) / avglen(f))
    score     = sum over terms t of q  idf(t) * tf'(t, d) / (k1 + tf'(t, d))
    idf(t)    = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))

The index keeps the raw count of every term in every field, so the weights w_f, b_f and k1 are
chosen when searching and can be changed without building the index again.
"""
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import snowballstemmer

HERE = Path(__file__).resolve().parent
CORPUS = HERE.parent / "NYITSCRAPE" / "data" / "processed" / "corpus.jsonl"
INDEX = HERE / "index" / "askbear.npz"

FIELDS = ("title", "context", "body")
# The settings used unless a caller passes others. README.md says how they were chosen.
WEIGHTS = {"title": 2.0, "context": 1.0, "body": 1.0}
B = {"title": 0.5, "context": 0.5, "body": 0.75}
K1 = 1.2

# The same stop words as reranker/make_candidates.py, so the two differ only in what is listed above.
STOPWORDS = frozenset({"a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
                       "from", "how", "i", "in", "is", "it", "of", "on", "or", "the", "to", "what",
                       "when", "where", "which", "who", "with"})
WORD = re.compile(r"[a-z0-9]+")
POSSESSIVE = re.compile(r"['\u2019]s\b")
COURSE_CODE = re.compile(r"\b([a-z]{2,4})[ -]?(\d{3}[a-z]?)\b")
_stemmer = snowballstemmer.stemmer("english")
_stems = {}


def stem(word):
    if word not in _stems:
        _stems[word] = _stemmer.stemWord(word)
    return _stems[word]


def tokenize(text, stemming=True, course_codes=True):
    """The index terms of a text, in order: stemmed words, then any joined course codes."""
    text = POSSESSIVE.sub("", text.lower())     # "semester's" is "semester", not "semester" and "s"
    words = [w for w in WORD.findall(text) if w not in STOPWORDS]
    terms = [stem(w) for w in words] if stemming else words
    if course_codes:
        terms += [subject + number for subject, number in COURSE_CODE.findall(text)]
    return terms


def fields_of(record):
    """The three field texts of one corpus record."""
    meta = record["metadata"]
    context = list(meta.get("breadcrumbs") or []) + list(meta.get("heading_path") or [])
    context += list(meta.get("toc_path") or [])
    context += [meta.get(k) or "" for k in ("program", "school", "degree", "subject_name", "code")]
    url = urlsplit(record["url"])
    if record["source"] != "course":      # a course address is only its code, already in the title
        context.append(url.path + " " + url.fragment)
    return {"title": record["title"], "context": "\n".join(context), "body": record["text"]}


def build(corpus=CORPUS, out=INDEX, stemming=True, course_codes=True):
    """Read the corpus once and write the index file. Returns (passages, terms, postings)."""
    ids, groups, lengths = [], [], []
    postings = {}                          # term -> [passage numbers], [counts per field]
    with open(corpus, encoding="utf-8") as fh:
        for n, line in enumerate(fh):
            record = json.loads(line)
            ids.append(record["id"])
            groups.append(record["metadata"].get("dup_group") or "")
            counts, row = {}, []
            for f, text in enumerate(fields_of(record).values()):
                terms = tokenize(text, stemming, course_codes)
                row.append(len(terms))
                for term, c in Counter(terms).items():
                    counts.setdefault(term, [0] * len(FIELDS))[f] = c
            lengths.append(row)
            for term, c in counts.items():
                docs, tfs = postings.setdefault(term, ([], []))
                docs.append(n)
                tfs.append(c)

    vocab = sorted(postings)
    ptr = np.zeros(len(vocab) + 1, dtype=np.int64)
    for i, term in enumerate(vocab):
        ptr[i + 1] = ptr[i] + len(postings[term][0])
    post_doc = np.empty(ptr[-1], dtype=np.int32)
    post_tf = np.empty((ptr[-1], len(FIELDS)), dtype=np.uint16)
    for i, term in enumerate(vocab):
        docs, tfs = postings[term]
        post_doc[ptr[i]:ptr[i + 1]] = docs
        post_tf[ptr[i]:ptr[i + 1]] = np.minimum(tfs, 65535)

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, ids=np.array(ids), groups=np.array(groups),
                        lengths=np.array(lengths, dtype=np.float32), vocab=np.array(vocab), ptr=ptr,
                        post_doc=post_doc, post_tf=post_tf, options=np.array([stemming, course_codes]))
    return len(ids), len(vocab), int(ptr[-1])


class Index:
    """The index file, loaded. search() returns the best passages for a question."""

    def __init__(self, path=INDEX):
        if not Path(path).exists():
            raise SystemExit(f"{path} is missing: run build_index.py first")
        data = np.load(path)
        self.ids = data["ids"].tolist()
        self.groups = data["groups"].tolist()
        self.lengths = data["lengths"]
        self.term_no = {term: i for i, term in enumerate(data["vocab"].tolist())}
        self.ptr, self.post_doc, self.post_tf = data["ptr"], data["post_doc"], data["post_tf"]
        self.stemming, self.course_codes = (bool(x) for x in data["options"])
        self.n = len(self.ids)
        df = np.diff(self.ptr)
        self.idf = np.log(1 + (self.n - df + 0.5) / (df + 0.5))
        self.norm_len = self.lengths / self.lengths.mean(axis=0)      # len(d, f) / avglen(f)

    def scores(self, question, weights=None, b=None, k1=K1):
        """The BM25F score of every passage for the question (0 where no term matches)."""
        weights, b = weights or WEIGHTS, b or B
        w = np.array([weights[f] for f in FIELDS], dtype=np.float32)
        bf = np.array([b[f] for f in FIELDS], dtype=np.float32)
        scores = np.zeros(self.n, dtype=np.float64)
        for term, times in Counter(tokenize(question, self.stemming, self.course_codes)).items():
            t = self.term_no.get(term)
            if t is None:
                continue
            lo, hi = self.ptr[t], self.ptr[t + 1]
            docs = self.post_doc[lo:hi]
            tf = (w * self.post_tf[lo:hi] / (1 - bf + bf * self.norm_len[docs])).sum(axis=1)
            scores[docs] += times * self.idf[t] * tf / (k1 + tf)
        return scores

    def search(self, question, k=100, **settings):
        """The k best passages, best first, as (id, score); one passage per dup_group."""
        scores = self.scores(question, **settings)
        out, seen = [], set()
        for i in np.argsort(-scores, kind="stable"):
            group = self.groups[i]
            if group:
                if group in seen:
                    continue
                seen.add(group)
            out.append((self.ids[i], float(scores[i])))
            if len(out) == k:
                break
        return out
