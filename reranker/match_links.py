"""Step 5: the labels. Each row of the test questions table becomes passages of the corpus.

    .venv/bin/python match_links.py

Reads test_questions_sections.csv (qid, url, section, grade, answer / note: one row per question and
answering section) and the scraped data, and writes qrels.txt in the TREC qrels shape that score.py
reads: one line per question and passage, with the row's grade. It prints every row with the passages
it matched, and lists the rows that matched nothing.

How a row finds its passages, in this order:

    the page       the address without its anchor; an exact copy of a page stands for the copy kept
    a course       the catalog's course listing with a course code as the section
    a document     "page 3" as the section of a PDF
    no section     every passage of the page
    a heading      the section equals one of the passage's headings (its parents included)
    only: heading  the same, for the passages directly under that heading: its sub-sections stay out
    id: passage    one passage of the page by its id: a part of a section that was split in several
    the title      the section equals the page's title: the passages before the first heading
    a moved copy   the section's text was kept on another page as a near-copy: that passage
    a line         the section equals a line inside a passage, or the first cell of a table row there
                   (a heading the scraper did not split on)

A row with no address says the question, or a part of it, has no answer on the site: it gives no label.
When two rows of a question match the same passage, the higher grade is kept.
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "NYITSCRAPE" / "data" / "processed"


def address(url):
    """The address without anchor or trailing slash, the query sorted, the host in lower case."""
    u = urlsplit(url)
    query = "&".join(f"{k}={v}" for k, v in sorted(parse_qsl(u.query)))
    return f"{u.netloc.lower()}{u.path.rstrip('/')}" + (f"?{query}" if query else "")


def plain(text):
    """Lower-case letters and digits only, so that quotes, dashes and spacing cannot differ."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def lines(text):
    """Each line of a passage, and for a table row its first cell as well."""
    for line in text.split("\n"):
        yield plain(line)
        if "|" in line:
            yield plain(line.split("|")[0])


class Corpus:
    def __init__(self):
        self.by_id, self.on_page = {}, defaultdict(list)
        with open(DATA / "corpus.jsonl", encoding="utf-8") as fh:
            for line in fh:
                rec = json.loads(line)
                self.by_id[rec["id"]] = rec
                self.on_page[address(rec["metadata"].get("pdf_url") or rec["url"])].append(rec)
        self.copy_of = {}                              # an exact copy of a page -> the page kept
        with open(DATA / "pages.jsonl", encoding="utf-8") as fh:
            for line in fh:
                page = json.loads(line)
                if page.get("duplicate_of"):
                    self.copy_of[address(page["url"])] = address(page["duplicate_of"])
        self.title, self.moved = {}, defaultdict(list)  # a page's title; its sections kept elsewhere
        with open(DATA / "sections.jsonl", encoding="utf-8") as fh:
            for line in fh:
                sec = json.loads(line)
                page = address(sec["url"])
                self.title[page] = sec.get("page_title") or ""
                if sec.get("duplicate_of") in self.by_id and sec["section_id"] not in self.by_id:
                    self.moved[page].append((sec.get("heading_path") or [], sec["duplicate_of"]))

    def match(self, url, section):
        """(passage ids, how they were found) for one row of the table."""
        page = address(url)
        page = self.copy_of.get(page, page)
        only = section.lower().startswith("only:")     # "only: Heading": without its sub-sections
        section = section[5:].strip() if only else section
        want = plain(section)
        if section.lower().startswith("id:"):
            pid = section[3:].strip()
            rec = self.by_id.get(pid)
            here = rec and self.copy_of.get(a := address(rec["metadata"].get("pdf_url") or rec["url"]), a) == page
            return ([pid], "a passage id") if here else ([], "no such passage on the page")
        if page.startswith("catalog.nyit.edu/courses") and re.fullmatch(r"[A-Z]{3,4} \d{3}[A-Z]?", section):
            level = dict(parse_qsl(urlsplit(url).query)).get("cal", "UG")
            pid = f"course-{section.replace(' ', '-')}-{level}"
            return ([pid], "a course") if pid in self.by_id else ([], "no such course in the corpus")
        records = self.on_page.get(page, [])
        if not records and page not in self.title:
            return [], "the page is not in the corpus"
        if number := re.fullmatch(r"page (\d+)", section.strip().lower()):
            found = [r["id"] for r in records if r["metadata"].get("page") == int(number.group(1))]
            return found, "a document page" if found else "the document has no such page"
        if not want:
            return [r["id"] for r in records], "the whole page"
        paths = ((r["id"], r["metadata"].get("heading_path") or []) for r in records)
        found = [pid for pid, path in paths if want in (plain(h) for h in (path[-1:] if only else path))]
        if found:
            return found, "a heading, that section only" if only else "a heading"
        if want == plain(self.title.get(page, "")):
            found = [r["id"] for r in records if not r["metadata"].get("heading_path")]
            if found:
                return found, "the page's title"
        found = [kept for path, kept in self.moved.get(page, []) if want in (plain(h) for h in path)]
        if found:
            return found, "a copy kept on another page"
        found = [r["id"] for r in records if want in lines(r["text"])]
        if found:
            return found, "a line inside the passage"
        return [], "no heading or line with that name on the page"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--table", default=str(HERE / "test_questions_sections.csv"))
    ap.add_argument("--out", default=str(HERE / "qrels.txt"))
    args = ap.parse_args()

    with open(args.table, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    corpus = Corpus()

    grades, unmatched, no_answer = defaultdict(dict), [], []
    for n, row in enumerate(rows, start=2):            # line 1 of the file is the header
        qid, url, section = row["qid"].strip(), row["url"].strip(), row["section"].strip()
        if not url:
            no_answer.append(f"{qid}: {row['answer / note']}")
            continue
        grade = int(row["grade"])
        found, how = corpus.match(url, section)
        where = address(url).split("/", 1)[-1][-48:]
        print(f"{qid}  grade {grade}  {len(found):2d} passages  {section[:52] or '(whole page)':52s}  {how}")
        if not found:
            unmatched.append(f"line {n}, {qid}, grade {grade}: {section!r} on {where}: {how}")
        for pid in found:
            grades[qid][pid] = max(grades[qid].get(pid, 0), grade)

    with open(args.out, "w", encoding="utf-8") as out:
        out.write(f"# Written by match_links.py from {Path(args.table).name}. Shape: qid 0 passage_id grade\n")
        for qid in sorted(grades):
            for pid, grade in sorted(grades[qid].items(), key=lambda item: (-item[1], item[0])):
                out.write(f"{qid} 0 {pid} {grade}\n")

    total = sum(len(g) for g in grades.values())
    twos = sum(1 for g in grades.values() for grade in g.values() if grade == 2)
    print(f"\n{len(rows)} rows: {len(rows) - len(no_answer) - len(unmatched)} matched, "
          f"{len(unmatched)} matched nothing, {len(no_answer)} with no address")
    print(f"wrote {total} labels ({twos} of grade 2, {total - twos} of grade 1) for {len(grades)} questions to {args.out}")
    without_two = sorted(q for q in {r["qid"] for r in rows} if 2 not in grades.get(q, {}).values())
    if without_two:
        print(f"questions with no grade 2 passage: {', '.join(without_two)}")
    for title, items in (("matched nothing", unmatched), ("no answer on the site", no_answer)):
        if items:
            print(f"\n{title}:")
            for item in items:
                print(f"  {item}")


if __name__ == "__main__":
    main()
