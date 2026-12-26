# # python find_careers.py companies.tsv



# #!/usr/bin/env python3
# """Usage: python find_careers.py companies.tsv
# Input lines:  Name<TAB>LinkedIn URL[<TAB>domain, optional, to correct a wrong guess]
# Output:       careers.txt (for your second app) and report.csv (to review)
# Python 3.8+, standard library only. LinkedIn itself is never fetched."""
# import csv, json, re, sys
# from html.parser import HTMLParser
# from urllib.parse import quote, urljoin, urlparse
# from urllib.request import Request, urlopen

# ATS = {  # name: (pattern found in a careers page, public board URL, jobs API)
#     "greenhouse": (r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?([\w-]+)",
#                    "https://job-boards.greenhouse.io/{}", "https://boards-api.greenhouse.io/v1/boards/{}/jobs"),
#     "lever": (r"jobs\.lever\.co/([\w-]+)",
#               "https://jobs.lever.co/{}", "https://api.lever.co/v0/postings/{}?mode=json"),
#     "ashby": (r"jobs\.ashbyhq\.com/([\w.-]+)",
#               "https://jobs.ashbyhq.com/{}", "https://api.ashbyhq.com/posting-api/job-board/{}"),
# }

# def fetch(url):
#     """Return (final_url, text), or (None, '') on any failure."""
#     try:
#         with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=12) as r:
#             return r.geturl(), r.read(2_000_000).decode("utf-8", "ignore")
#     except Exception:
#         return None, ""

# def clean(s):
#     return re.sub(r"[^a-z0-9]", "", s.lower())

# def find_domain(name, slug):
#     _, body = fetch("https://autocomplete.clearbit.com/v1/companies/suggest?query=" + quote(name))
#     try:
#         hits = json.loads(body)
#     except ValueError:
#         return None, False
#     s = clean(slug)
#     for h in hits:  # domain that agrees with the LinkedIn slug, e.g. sensehq
#         stem = clean(h["domain"].split(".")[0])
#         if stem and (stem == s or s in (stem + "com", "join" + stem)):
#             return h["domain"], True
#     for h in hits:
#         if clean(h["name"]) == clean(name):
#             return h["domain"], False
#     return None, False

# class Links(HTMLParser):
#     def __init__(self):
#         super().__init__()
#         self.links = []
#     def handle_starttag(self, tag, attrs):
#         href = dict(attrs).get("href")
#         if tag == "a" and href:
#             self.links.append(href)

# def find_careers_page(domain):
#     home = "https://" + domain
#     final, html = fetch(home)
#     parser = Links()
#     parser.feed(html)
#     candidates = [urljoin(final or home, h) for h in parser.links
#                   if re.search(r"career|/jobs|join-us|work-with-us", h, re.I)]
#     candidates += [home + p for p in ("/careers", "/company/careers", "/about/careers", "/jobs")]
#     for url in candidates:
#         if not url.startswith("http"):
#             continue
#         final, html = fetch(url)
#         if final and urlparse(final).path.strip("/") or final and urlparse(final).netloc.startswith(("careers.", "jobs.")):
#             if re.search(r"career|open (roles|positions)|job openings", html, re.I):
#                 return final, html
#     return None, ""

# def ats_in(text):
#     for kind, (pattern, board, _) in ATS.items():
#         m = re.search(pattern, text)
#         if m and m.group(1) not in ("embed", "js"):
#             return kind, board.format(m.group(1))
#     return None, None

# def guess_ats(name, slug):
#     for token in dict.fromkeys([clean(name), slug, clean(slug)]):
#         for kind, (_, board, api) in ATS.items():
#             _, body = fetch(api.format(token))
#             try:
#                 data = json.loads(body)
#                 jobs = data if isinstance(data, list) else data.get("jobs")
#             except (ValueError, AttributeError):
#                 continue
#             if jobs:
#                 return kind, board.format(token)
#     return None, None

# def resolve(name, linkedin, domain=""):
#     slug = linkedin.rstrip("/").split("/")[-1].lower()
#     sure = bool(domain)
#     if not domain:
#         domain, sure = find_domain(name, slug)
#     page, html = find_careers_page(domain) if domain else (None, "")
#     kind, board = ats_in((page or "") + " " + html)
#     if board:  # the company's own page points to this board
#         return board, kind, "ok" if sure else "check domain", page
#     if page:
#         return page, "own page", "ok" if sure else "check domain", page
#     kind, board = guess_ats(name, slug)
#     if board:
#         return board, kind, "check: guessed board", ""
#     return "", "", "not found", ""

# def main(path):
#     with open(path, encoding="utf-8-sig") as f, \
#          open("careers.txt", "w", encoding="utf-8") as out, \
#          open("report.csv", "w", newline="", encoding="utf-8") as rep:
#         report = csv.writer(rep)
#         report.writerow(["company", "url", "source", "status", "careers_page"])
#         for line in f:
#             parts = [p.strip() for p in line.split("\t")]
#             if len(parts) < 2:
#                 continue
#             url, source, status, page = resolve(*parts[:3])
#             print(f"{parts[0]}: {url or '?'}  [{status}]")
#             report.writerow([parts[0], url, source, status, page])
#             if url:
#                 out.write(f"{parts[0]}: {url}\n")

# if __name__ == "__main__":
#     main(sys.argv[1] if len(sys.argv) > 1 else "companies.tsv")







# ---------------------------------------------------------------------------------------------------------



# #!/usr/bin/env python3
# """Usage: python find_careers_v2.py companies.tsv
# Input:  Name<TAB>LinkedIn URL[<TAB>domain or full careers URL, to override]
# Output: careers.txt and report.csv (with domain and reason). LinkedIn is never fetched."""
# import csv, json, re, sys
# from functools import lru_cache
# from urllib.error import HTTPError
# from urllib.parse import quote, urljoin, urlparse
# from urllib.request import Request, urlopen
# from urllib.robotparser import RobotFileParser

# UA = "Mozilla/5.0 (compatible; CareerFinder/2.0)"
# ATS = {  # family: pattern of a public board link
#     "greenhouse": r"https?://(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?(?!embed)[\w-]+",
#     "lever": r"https?://jobs(?:\.eu)?\.lever\.co/[\w-]+",
#     "ashby": r"https?://jobs\.ashbyhq\.com/[\w.%-]+",
#     "workable": r"https?://apply\.workable\.com/(?!api)[\w-]+",
#     "smartrecruiters": r"https?://(?:careers|jobs)\.smartrecruiters\.com/[\w-]+",
#     "recruitee": r"https?://(?!api)[\w-]+\.recruitee\.com",
#     "keka": r"https?://[\w-]+\.keka\.com/careers",
#     "zoho": r"https?://[\w-]+\.zohorecruit\.(?:com|in|eu)/[\w/-]+",
#     "darwinbox": r"https?://[\w-]+\.darwinbox\.(?:in|com)/ms/candidate[\w/-]*",
#     "workday": r"https?://[\w-]+\.wd\d+\.myworkdayjobs\.com/[\w/-]+",
#     "bamboohr": r"https?://[\w-]+\.bamboohr\.com/(?:careers|jobs)",
#     "jobvite": r"https?://jobs\.jobvite\.com/[\w-]+",
#     "icims": r"https?://[\w-]+\.icims\.com/jobs",
# }
# blocked = set()  # hosts that refused us: never requested again

# def get(url):
#     """Return (final_url, text) or (None, '')."""
#     host = urlparse(url).netloc
#     if host in blocked:
#         return None, ""
#     try:
#         with urlopen(Request(url, headers={"User-Agent": UA}), timeout=15) as r:
#             return r.geturl().replace(":443/", "/"), r.read(3_000_000).decode("utf-8", "ignore")
#     except HTTPError as e:
#         if e.code in (401, 403, 429):
#             blocked.add(host)
#     except Exception:
#         pass
#     return None, ""

# @lru_cache(maxsize=None)
# def robots(host):
#     rp = RobotFileParser()
#     rp.parse(get(f"https://{host}/robots.txt")[1].splitlines())
#     return rp

# def fetch(url):
#     host = urlparse(url).netloc
#     rules = robots(host)
#     if host in blocked or not rules.can_fetch(UA, url):
#         return None, ""
#     return get(url)

# def clean(s):
#     return re.sub(r"[^a-z0-9]", "", s.lower())

# def candidates(name, slug):
#     short = re.split(r"\s*\|\s*|\s+-\s+", name)[0]
#     short = re.sub(r",?\s+(inc|llc|ltd|technologies|software)\.?$", "", short, flags=re.I)
#     if re.fullmatch(r"[\w-]+\.(ai|io|com)", short, re.I):  # name is the domain
#         yield short.lower()
#     for query in dict.fromkeys([short, name]):
#         try:
#             hits = json.loads(get("https://autocomplete.clearbit.com/v1/companies/suggest?query=" + quote(query))[1])
#         except ValueError:
#             hits = []
#         yield from (h["domain"] for h in hits[:4])
#     slug = re.sub(r"-(inc|pvt-ltd|systems)$|-$", "", slug)
#     for stem in dict.fromkeys([clean(short), clean(slug), slug]):
#         for tld in (".com", ".ai", ".io", ".co"):
#             yield stem + tld

# def find_domain(name, slug):
#     """A domain is verified when its homepage links to the same LinkedIn page."""
#     backlink = re.compile(r"linkedin\.com/company/" + re.escape(slug.strip("-")) + r"(?![\w])", re.I)
#     fallback = None
#     for domain in dict.fromkeys(candidates(name, slug)):
#         final, html = fetch("https://" + domain)
#         if not final:
#             continue
#         if backlink.search(html):
#             return domain, True
#         if not fallback and clean(domain.split(".")[0]) == clean(slug):
#             fallback = domain
#     return fallback, False

# def ats_link(text):
#     text = text.replace("\\/", "/")
#     for family, pattern in ATS.items():
#         m = re.search(pattern, text)
#         if m:
#             return family, m.group(0)
#     return None, None

# def links(base, html):
#     return [urljoin(base, h) for h in re.findall(r"""href=["']([^"'#]+)""", html)]

# def rank(url):
#     path = urlparse(url).path.lower()
#     if re.search(r"blog|capabilit|product|docs|platform|news|solution", path):
#         return 9
#     if re.search(r"careers?/?$", path) or urlparse(url).netloc.startswith(("careers.", "jobs.")):
#         return 0
#     if re.search(r"career|join-?us|work-with-us|open-(roles|positions)", path):
#         return 1
#     return 2 if re.search(r"/jobs/?$", path) else 9

# def find_careers(domain):
#     home = "https://" + domain
#     final, html = fetch(home)
#     found = links(final or home, html)
#     kind, board = ats_link(" ".join(found))
#     if board:
#         return board, kind, home
#     tries = sorted((u for u in found if rank(u) < 9), key=rank)[:5]
#     tries += [home + p for p in ("/careers", "/company/careers", "/about/careers", "/careers-page",
#                                  "/about-us/careers", "/join-us", "/jobs")]
#     tries += [f"https://careers.{domain}", f"https://jobs.{domain}"]
#     if not final:  # homepage unreachable, try the www host
#         tries.insert(0, f"https://www.{domain}/careers")
#     tries += re.findall(r"<loc>\s*([^<]*(?:career|join-us)[^<]*?)\s*</loc>", fetch(home + "/sitemap.xml")[1])[:3]
#     for url in dict.fromkeys(tries):
#         final, html = fetch(url)
#         if not final or rank(final) == 9:
#             continue
#         kind, board = ats_link(final + " " + html)
#         if board:
#             return board, kind, final
#         if re.search(r"career|open (roles|positions)|job openings|we.re hiring", html, re.I):
#             # one level deeper: "View openings" often leads to the board
#             for sub in [u for u in links(final, html) if re.search(r"openings|positions|jobs", u, re.I)][:3]:
#                 kind, board = ats_link(sub + " " + fetch(sub)[1])
#                 if board:
#                     return board, kind, final
#             return final, "own page", final
#     return "", "", ""

# def resolve(name, linkedin, override=""):
#     blocked.clear()
#     slug = linkedin.rstrip("/").split("/")[-1].lower()
#     if override.startswith("http"):
#         return override, ats_link(override)[0] or "own page", "ok", "", "manual"
#     domain, verified = (override, True) if override else find_domain(name, slug)
#     if not domain:
#         return "", "", "blocked" if blocked else "no domain", "", "add domain in column 3"
#     url, source, page = find_careers(domain)
#     if url:
#         return url, source, "ok" if verified else "check domain", domain, page
#     if blocked:
#         return "", "", "blocked", domain, "site refused automated requests"
#     return "", "", "no careers page found", domain, "add careers URL in column 3"

# def main(path):
#     with open(path, encoding="utf-8-sig") as f, \
#          open("careers.txt", "w", encoding="utf-8") as out, \
#          open("report.csv", "w", newline="", encoding="utf-8") as rep:
#         report = csv.writer(rep)
#         report.writerow(["company", "url", "source", "status", "domain", "note"])
#         for line in f:
#             parts = [p.strip() for p in line.split("\t")]
#             if len(parts) < 2:
#                 continue
#             row = resolve(*parts[:3])
#             print(f"{parts[0]}: {row[0] or '?'}  [{row[2]}]")
#             report.writerow([parts[0], *row])
#             if row[0]:
#                 out.write(f"{parts[0]}: {row[0]}\n")

# if __name__ == "__main__":
#     main(sys.argv[1] if len(sys.argv) > 1 else "companies.tsv")





# ------------------------------------------------------------------------------------------------------------------------------


#!/usr/bin/env python3
"""Usage: python find_careers_v2.py companies.tsv
Input:  Name<TAB>LinkedIn URL[<TAB>domain or full careers URL, to override]
Output: careers.txt and report.csv (with domain and reason). LinkedIn is never fetched."""
import csv, json, re, sys
from functools import lru_cache
from html import unescape
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

UA = "Mozilla/5.0 (compatible; CareerFinder/2.0)"
ATS = {  # family: pattern of a public board link
    "greenhouse": r"https?://(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?(?!embed)[\w-]+",
    "lever": r"https?://jobs(?:\.eu)?\.lever\.co/[\w-]+",
    "ashby": r"https?://jobs\.ashbyhq\.com/[\w.%-]+",
    "workable": r"https?://apply\.workable\.com/(?!api)[\w-]+",
    "smartrecruiters": r"https?://(?:careers|jobs)\.smartrecruiters\.com/[\w-]+",
    "recruitee": r"https?://(?!api)[\w-]+\.recruitee\.com",
    "keka": r"https?://[\w-]+\.keka\.com/careers",
    "zoho": r"https?://[\w-]+\.zohorecruit\.(?:com|in|eu)/jobs/[\w-]+",
    "darwinbox": r"https?://[\w-]+\.darwinbox\.(?:in|com)/ms/candidate[\w/-]*",
    "workday": r"https?://[\w-]+\.wd\d+\.myworkdayjobs\.com/[\w/-]+",
    "bamboohr": r"https?://[\w-]+\.bamboohr\.com/(?:careers|jobs)",
    "jobvite": r"https?://jobs\.jobvite\.com/[\w-]+",
    "icims": r"https?://[\w-]+\.icims\.com/jobs",
}
blocked = set()  # hosts that refused us: never requested again

def get(url):
    """Return (final_url, text) or (None, '')."""
    host = urlparse(url).netloc
    if host in blocked:
        return None, ""
    try:
        with urlopen(Request(url, headers={"User-Agent": UA}), timeout=15) as r:
            return r.geturl().replace(":443/", "/"), unescape(r.read(3_000_000).decode("utf-8", "ignore"))
    except HTTPError as e:
        if e.code in (401, 403, 429):
            blocked.add(host)
    except Exception:
        pass
    return None, ""

@lru_cache(maxsize=None)
def robots(host):
    rp = RobotFileParser()
    rp.parse(get(f"https://{host}/robots.txt")[1].splitlines())
    return rp

def fetch(url):
    host = urlparse(url).netloc
    rules = robots(host)
    if host in blocked or not rules.can_fetch(UA, url):
        return None, ""
    return get(url)

def clean(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())

def candidates(name, slug):
    short = re.split(r"\s*\|\s*|\s+-\s+", name)[0]
    short = re.sub(r",?\s+(inc|llc|ltd|technologies|software)\.?$", "", short, flags=re.I)
    if re.fullmatch(r"[\w-]+\.(ai|io|com)", short, re.I):  # name is the domain
        yield short.lower()
    for query in dict.fromkeys([short, name]):
        try:
            hits = json.loads(get("https://autocomplete.clearbit.com/v1/companies/suggest?query=" + quote(query))[1])
        except ValueError:
            hits = []
        yield from (h["domain"] for h in hits[:4])
    m = re.fullmatch(r"(.+)-(io|ai)", slug)
    if m:
        yield f"{m[1]}.{m[2]}"
    slug = re.sub(r"-(inc|pvt-ltd|systems)$|-$", "", slug)
    for stem in dict.fromkeys([clean(short), clean(slug), slug]):
        for tld in (".com", ".ai", ".io", ".co"):
            yield stem + tld

def find_domain(name, slug):
    """A domain is verified when its homepage links to the same LinkedIn page."""
    backlink = re.compile(r"linkedin\.com/company/" + re.escape(slug.rstrip("-")) + r"-?(?![\w-])", re.I)
    fallback = None
    for domain in dict.fromkeys(candidates(name, slug)):
        final, html = fetch("https://" + domain)
        if not final:
            continue
        if backlink.search(html):
            return domain, True
        if not fallback and clean(domain.split(".")[0]) == clean(slug):
            fallback = domain
    return fallback, False

def ats_link(text):
    text = text.replace("\\/", "/")
    for family, pattern in ATS.items():
        m = re.search(pattern, text)
        if m:
            url = m.group(0)
            embed = re.search(r"\?for=([\w-]+)", url)
            if family == "greenhouse" and embed:
                region = ".eu" if ".eu." in url else ""
                url = f"https://job-boards{region}.greenhouse.io/{embed.group(1)}"
            return family, url
    return None, None

def links(base, html):
    return [urljoin(base, h) for h in re.findall(r"""href=["']([^"'#]+)""", html)]

def rank(url):
    path = urlparse(url).path.lower()
    if re.search(r"blog|capabilit|product|docs|platform|news|solution", path):
        return 9
    if re.search(r"careers?/?$", path) or urlparse(url).netloc.startswith(("careers.", "jobs.")):
        return 0
    if re.search(r"career|join-?us|work-with-us|open-(roles|positions)", path):
        return 1
    return 2 if re.search(r"/jobs/?$", path) else 9

def find_careers(domain):
    home = "https://" + domain
    final, html = fetch(home)
    found = links(final or home, html)
    kind, board = ats_link(" ".join(found))
    if board:
        return board, kind, home
    tries = sorted((u for u in found if rank(u) < 9), key=rank)[:5]
    tries += [home + p for p in ("/careers", "/company/careers", "/about/careers", "/careers-page",
                                 "/about-us/careers", "/join-us", "/jobs")]
    tries += [f"https://careers.{domain}", f"https://jobs.{domain}"]
    if not final:  # homepage unreachable, try the www host
        tries.insert(0, f"https://www.{domain}/careers")
    tries += re.findall(r"<loc>\s*([^<]*(?:career|join-us)[^<]*?)\s*</loc>", fetch(home + "/sitemap.xml")[1])[:3]
    for url in dict.fromkeys(tries):
        final, html = fetch(url)
        if not final or rank(final) == 9:
            continue
        kind, board = ats_link(final + " " + html)
        if board:
            return board, kind, final
        if re.search(r"career|open (roles|positions)|job openings|we.re hiring", html, re.I):
            # one level deeper: "View openings" often leads to the board
            for sub in [u for u in links(final, html) if re.search(r"openings|positions|jobs", u, re.I)][:3]:
                kind, board = ats_link(sub + " " + fetch(sub)[1])
                if board:
                    return board, kind, final
            return final, "own page", final
    return "", "", ""

def resolve(name, linkedin, override=""):
    blocked.clear()
    slug = linkedin.rstrip("/").split("/")[-1].lower()
    if override.startswith("http"):
        return override, ats_link(override)[0] or "own page", "ok", "", "manual"
    domain, verified = (override, True) if override else find_domain(name, slug)
    if not domain:
        return "", "", "blocked" if blocked else "no domain", "", "add domain in column 3"
    url, source, page = find_careers(domain)
    if url:
        return url, source, "ok" if verified else "check domain", domain, page
    if blocked:
        return "", "", "blocked", domain, "site refused automated requests"
    return "", "", "no careers page found", domain, "add careers URL in column 3"

def main(path):
    with open(path, encoding="utf-8-sig") as f, \
         open("careers.txt", "w", encoding="utf-8") as out, \
         open("report.csv", "w", newline="", encoding="utf-8") as rep:
        report = csv.writer(rep)
        report.writerow(["company", "url", "source", "status", "domain", "note"])
        for line in f:
            parts = [p.strip() for p in line.split("\t")]
            if len(parts) < 2:
                continue
            row = resolve(*parts[:3])
            print(f"{parts[0]}: {row[0] or '?'}  [{row[2]}]")
            report.writerow([parts[0], *row])
            if row[0]:
                out.write(f"{parts[0]}: {row[0]}\n")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "companies.tsv")