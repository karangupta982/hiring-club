#!/usr/bin/env python3
"""Usage: python find_careers.py companies.tsv
Input lines:  Name<TAB>LinkedIn URL[<TAB>domain, optional, to correct a wrong guess]
Output:       careers.txt (for your second app) and report.csv (to review)
Python 3.8+, standard library only. LinkedIn itself is never fetched."""
import csv, json, re, sys
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlparse
from urllib.request import Request, urlopen

ATS = {  # name: (pattern found in a careers page, public board URL, jobs API)
    "greenhouse": (r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?([\w-]+)",
                   "https://job-boards.greenhouse.io/{}", "https://boards-api.greenhouse.io/v1/boards/{}/jobs"),
    "lever": (r"jobs\.lever\.co/([\w-]+)",
              "https://jobs.lever.co/{}", "https://api.lever.co/v0/postings/{}?mode=json"),
    "ashby": (r"jobs\.ashbyhq\.com/([\w.-]+)",
              "https://jobs.ashbyhq.com/{}", "https://api.ashbyhq.com/posting-api/job-board/{}"),
}

def fetch(url):
    """Return (final_url, text), or (None, '') on any failure."""
    try:
        with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=12) as r:
            return r.geturl(), r.read(2_000_000).decode("utf-8", "ignore")
    except Exception:
        return None, ""

def clean(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())

def find_domain(name, slug):
    _, body = fetch("https://autocomplete.clearbit.com/v1/companies/suggest?query=" + quote(name))
    try:
        hits = json.loads(body)
    except ValueError:
        return None, False
    s = clean(slug)
    for h in hits:  # domain that agrees with the LinkedIn slug, e.g. sensehq
        stem = clean(h["domain"].split(".")[0])
        if stem and (stem == s or s in (stem + "com", "join" + stem)):
            return h["domain"], True
    for h in hits:
        if clean(h["name"]) == clean(name):
            return h["domain"], False
    return None, False

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href:
            self.links.append(href)

def find_careers_page(domain):
    home = "https://" + domain
    final, html = fetch(home)
    parser = Links()
    parser.feed(html)
    candidates = [urljoin(final or home, h) for h in parser.links
                  if re.search(r"career|/jobs|join-us|work-with-us", h, re.I)]
    candidates += [home + p for p in ("/careers", "/company/careers", "/about/careers", "/jobs")]
    for url in candidates:
        if not url.startswith("http"):
            continue
        final, html = fetch(url)
        if final and urlparse(final).path.strip("/") or final and urlparse(final).netloc.startswith(("careers.", "jobs.")):
            if re.search(r"career|open (roles|positions)|job openings", html, re.I):
                return final, html
    return None, ""

def ats_in(text):
    for kind, (pattern, board, _) in ATS.items():
        m = re.search(pattern, text)
        if m and m.group(1) not in ("embed", "js"):
            return kind, board.format(m.group(1))
    return None, None

def guess_ats(name, slug):
    for token in dict.fromkeys([clean(name), slug, clean(slug)]):
        for kind, (_, board, api) in ATS.items():
            _, body = fetch(api.format(token))
            try:
                data = json.loads(body)
                jobs = data if isinstance(data, list) else data.get("jobs")
            except (ValueError, AttributeError):
                continue
            if jobs:
                return kind, board.format(token)
    return None, None

def resolve(name, linkedin, domain=""):
    slug = linkedin.rstrip("/").split("/")[-1].lower()
    sure = bool(domain)
    if not domain:
        domain, sure = find_domain(name, slug)
    page, html = find_careers_page(domain) if domain else (None, "")
    kind, board = ats_in((page or "") + " " + html)
    if board:  # the company's own page points to this board
        return board, kind, "ok" if sure else "check domain", page
    if page:
        return page, "own page", "ok" if sure else "check domain", page
    kind, board = guess_ats(name, slug)
    if board:
        return board, kind, "check: guessed board", ""
    return "", "", "not found", ""

def main(path):
    with open(path, encoding="utf-8-sig") as f, \
         open("careers.txt", "w", encoding="utf-8") as out, \
         open("report.csv", "w", newline="", encoding="utf-8") as rep:
        report = csv.writer(rep)
        report.writerow(["company", "url", "source", "status", "careers_page"])
        for line in f:
            parts = [p.strip() for p in line.split("\t")]
            if len(parts) < 2:
                continue
            url, source, status, page = resolve(*parts[:3])
            print(f"{parts[0]}: {url or '?'}  [{status}]")
            report.writerow([parts[0], url, source, status, page])
            if url:
                out.write(f"{parts[0]}: {url}\n")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "companies.tsv")
