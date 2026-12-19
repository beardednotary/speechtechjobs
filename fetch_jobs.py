#!/usr/bin/env python3
"""
Pull speech-AI roles from company job boards, keep a running archive, and draft
this week's digest candidates.

    python fetch_jobs.py              # fetch, update archive, write candidates
    python fetch_jobs.py --days 14    # widen the "recent" window (default 10)
    python fetch_jobs.py --import-workday [DIR] [--date YYYY-MM-DD]
                                      # add Workday roles fetched by hand (below)

Boards live in data/boards.json. Two kinds:
  - full boards (greenhouse, lever, ashby): every posting is listed, then
    filtered for speech relevance
  - keyword search (apple, workday, amazon): the board's "queries" are searched
    and only roles whose title looks speech/audio-related are kept (Apple and
    Workday) or, for Amazon, the usual title-or-description test. Each new role
    gets one detail call for its description, pay and real posting date; roles
    already in the archive reuse what was stored. Workday tenants run one at a
    time with pauses because Workday rate-limits (HTTP 429). A board that fails
    is reported and its roles are not marked closed.
Microsoft and Qualcomm block scripted access and are still checked by hand.

Workday by hand: when Workday rate-limits the run, the skipped tenants are
fetched by hand with curl, and --import-workday puts those roles in the archive
with the same parsing and rules as a normal run. Save the responses in
data/candidates/workday-YYYY-MM-DD/ (the default DIR, dated like the fetch run):
  search, one file per query in boards.json, named TENANT__search__QUERY.json:
    curl -s -X POST https://HOST.myworkdayjobs.com/wday/cxs/TENANT/SITE/jobs \
      -H "Content-Type: application/json" \
      -d '{"searchText":"speech","limit":20,"offset":0,"appliedFacets":{}}' \
      -o data/candidates/workday-YYYY-MM-DD/TENANT__search__speech.json
  detail, for roles without stored details, named TENANT__job__ID.json. The import prints the
  exact curl line for each one still missing; fetch them and rerun.
A tenant counts only when all of its query files are present; its archived
roles that are no longer listed are then marked closed. Rerunning is safe.

Outputs:
  data/jobs-archive.json            every matching role ever seen, with
                                    first_seen / last_seen / closed_on dates
                                    (the raw material for hiring reports)
  data/candidates/YYYY-MM-DD.html   paste-ready <li> items in two parts:
                                    1. roles posted in the window (or new since
                                       the last run), with a description excerpt
                                       to write the note from
                                    2. older roles that are still open but have
                                       never appeared in a digest (the top-up
                                       pool when the week is thin)
                                    Roles already featured in any
                                    blog/who-is-hiring-speech-ai-*.html are left
                                    out of both.

The digest is still written by hand: pick roles from the candidates file,
write the note, and paste them into the digest post. build_jobs.py then runs
as before.
"""
import argparse
import concurrent.futures as cf
import html
import http.cookiejar
import json
import pathlib
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

REPO = pathlib.Path(__file__).parent
DATA = REPO / "data"
ARCHIVE = DATA / "jobs-archive.json"
CANDIDATES = DATA / "candidates"
UA = {"User-Agent": "speechtechjobs-fetch/1.0 (+https://speechtechjobs.com)"}

API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
}

SPEECH_TITLE = re.compile(
    r"\b(speech|voice|audio|asr|tts|text[- ]to[- ]speech|speaker|acoustic|diariz\w*|whisper|"
    r"spoken|phonet\w*|transcri\w*|wake[- ]?word|keyword spotting|conversational|dialog(ue)?|"
    r"realtime|real-time|telephony|sound)\b", re.I)
# Titles that are speech-relevant at a speech-native company.
CORE_TITLE = re.compile(
    r"\b(research\w*|scientist|machine learning|ml|applied ai|models?|modeling|inference|training|"
    r"data engineer\w*|embedded|on-device|edge|forward[- ]deployed|solutions (engineer|architect)|"
    r"sales engineer|gpu|cuda|linguist\w*|evals?|audio|speech|voice)\b", re.I)
# Titles that make a description-only match believable at a general AI company.
ML_TITLE = re.compile(r"\b(research\w*|scientist|machine learning|ml|applied ai|models?|inference)\b", re.I)
SPEECH_DESC = re.compile(
    r"\b(speech recognition|asr|text[- ]to[- ]speech|tts|speech|voice|audio|speaker|"
    r"diarization|acoustic|whisper|wav2vec|conformer|spoken)\b", re.I)
SKIP_TITLE = re.compile(r"\b(intern(ship)?|account executive|sdr|bdr|recruit\w*|counsel|"
                        r"paralegal|accountant|payroll|office manager|executive assistant|finance|"
                        r"marketing|web engineer|customer success|support engineer|legal|people|"
                        r"freelance|product designer|it engineer)\b", re.I)
_PLACES = (r"USA|US|UK|United Kingdom|Europe|EMEA|APAC|LATAM|Americas|North America|Remote|Canada|"
           r"Mexico|Colombia|Argentina|Brazil|Sweden|Germany|France|Spain|Poland|Netherlands|"
           r"Ireland|India|Japan|Korea|Singapore|Australia|London|Berlin|New York|San Francisco")
# Location tails that split one role into several postings: " - Austin, TX, USA",
# " - Mexico", " (Singapore)", " [UK - Remote]".
CITY_SUFFIX = re.compile(
    r"\s*(?:[-–—]\s*[^-–—]+,\s*[A-Z]{2}(?:,\s*USA)?"
    r"|[-–—]\s*(?:" + _PLACES + r")(?:\s*[-–—/]\s*(?:" + _PLACES + r"))?"
    r"|\((?:" + _PLACES + r")[^)]*\)|\[[^\]]*\])\s*$", re.I)


def base_title(t):
    prev = None
    while prev != t:
        prev, t = t, CITY_SUFFIX.sub("", t).strip()
    return t

SECTIONS = [  # (section, title regex) — first match wins; edit headings in the digest as usual
    ("Speech & audio research", re.compile(r"research|scientist", re.I)),
    ("Text-to-speech & voice", re.compile(r"\btts\b|text[- ]to[- ]speech|voice (model|clon|design|quality)|audio gen", re.I)),
    ("Voice agents", re.compile(r"agent|conversational|dialog|forward deployed|telephony|realtime|real-time", re.I)),
    ("Speech analytics", re.compile(r"analytic|conversation intelligence|contact center", re.I)),
    ("ASR & speech engineering", re.compile(r".", re.S)),
]

PAY_RE = re.compile(
    r"(?:US)?\$\s?\d{2,3}(?:,\d{3})+(?:\.\d+)?\s*(?:USD)?\s*(?:-|–|—|to)\s*(?:US)?\$?\s?\d{2,3}(?:,\d{3})+(?:\.\d+)?"
    r"|\$\d{2,3}(?:\.\d)?\s?[Kk]\s*(?:-|–|—|to)\s*\$?\d{2,3}(?:\.\d)?\s?[Kk]")


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def strip_html(s):
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def iso_day(v):
    """Epoch ms or ISO string -> YYYY-MM-DD (or None)."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).date().isoformat()
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return str(v)[:10] or None


def find_pay(text):
    m = PAY_RE.search(text or "")
    return re.sub(r"\s+", " ", m.group(0)).strip() if m else ""


def normalize(board, raw):
    """One ATS posting -> common dict."""
    ats = board["ats"]
    if ats == "greenhouse":
        desc = strip_html(raw.get("content"))
        loc = (raw.get("location") or {}).get("name", "")
        return dict(ext_id=str(raw["id"]), title=raw.get("title", ""), url=raw.get("absolute_url", ""),
                    location=loc, remote=bool(re.search(r"remote", loc, re.I)),
                    posted=iso_day(raw.get("first_published") or raw.get("updated_at")),
                    pay=find_pay(desc), desc=desc)
    if ats == "lever":
        cats = raw.get("categories") or {}
        desc = raw.get("descriptionPlain") or strip_html(raw.get("description"))
        sr = raw.get("salaryRange") or {}
        pay = ""
        if sr.get("min") and sr.get("max"):
            pay = f"${sr['min']:,}–${sr['max']:,} {sr.get('currency', '')}".strip()
        return dict(ext_id=raw["id"], title=raw.get("text", ""), url=raw.get("hostedUrl", ""),
                    location=cats.get("location", ""), remote=raw.get("workplaceType") == "remote",
                    posted=iso_day(raw.get("createdAt")), pay=pay or find_pay(desc), desc=desc)
    # ashby
    comp = raw.get("compensation") or {}
    desc = raw.get("descriptionPlain") or strip_html(raw.get("descriptionHtml"))
    pay = comp.get("scrapeableCompensationSalarySummary") or comp.get("compensationTierSummary") or ""
    return dict(ext_id=raw["id"], title=raw.get("title", ""), url=raw.get("jobUrl", ""),
                location=raw.get("location", ""), remote=bool(raw.get("isRemote")),
                posted=iso_day(raw.get("publishedAt")), pay=pay or find_pay(desc), desc=desc)


def relevant(board, job):
    t = job["title"]
    if SKIP_TITLE.search(t):
        return False
    if SPEECH_TITLE.search(t):
        return True
    if board["focus"] == "speech":
        return bool(CORE_TITLE.search(t))
    return bool(ML_TITLE.search(t)) and len(SPEECH_DESC.findall(job["desc"])) >= 4


# ---------------------------------------------------------------------------
# Keyword-search boards (Apple, Workday, Amazon)
# ---------------------------------------------------------------------------
BROWSER = {"User-Agent": "Mozilla/5.0 (compatible; speechtechjobs-fetch/1.0; +https://speechtechjobs.com)",
           "Accept": "application/json"}
KNOWN = {}                     # the archive, set in main(): new roles only get a detail call
WORKDAY_LOCK = threading.Lock()
WORKDAY_PAUSE = 4              # seconds between Workday calls; tenants share a rate limit
WORKDAY_BLOCKED = []           # set once Workday answers 429: skip the remaining tenants this run


def http_json(url, data=None, headers=None, opener=None):
    req = urllib.request.Request(
        url, data=json.dumps(data).encode() if data is not None else None,
        headers={**BROWSER, "Content-Type": "application/json", **(headers or {})},
        method="POST" if data is not None else "GET")
    with (opener or urllib.request.build_opener()).open(req, timeout=40) as r:
        return json.load(r), r.headers


def archive_key(board, title):
    return f"{board['ats']}:{board['token']}:{slug(base_title(title))}"


def title_match(board, title):
    """Search hits match the query anywhere in the posting, so filter on the title."""
    if SKIP_TITLE.search(title):
        return False
    extra = board.get("title_extra")
    return bool(SPEECH_TITLE.search(title) or (extra and re.search(extra, title, re.I)))


def from_archive(board, job):
    """Reuse pay/posted from an earlier run instead of another detail call."""
    prev = KNOWN.get(archive_key(board, job["title"]))
    if prev and prev.get("detailed", True):
        job.update(pay=prev.get("pay", ""), posted=prev.get("posted") or job["posted"], detailed=True)
        return True
    return False


def search_apple(board):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    with opener.open(urllib.request.Request("https://jobs.apple.com/api/v1/CSRFToken", headers=BROWSER),
                     timeout=40) as r:  # empty body; the token is a header
        h = {"x-apple-csrf-token": r.headers.get("x-apple-csrf-token", "")}
    hits, n_all = {}, 0
    for q in board["queries"]:
        for page in range(1, board.get("pages", 5) + 1):
            body = {"query": q, "filters": {}, "page": page, "locale": "en-us", "sort": "newest",
                    "format": {"longDate": "MMMM D, YYYY", "mediumDate": "MMM D, YYYY"}}
            d, _ = http_json("https://jobs.apple.com/api/v1/search", body, h, opener)
            res = (d.get("res") or {}).get("searchResults") or []
            if not res:
                break
            n_all += len(res)
            for r in res:
                if title_match(board, r.get("postingTitle", "")):
                    hits[r["positionId"]] = r
    def detail(job):
        try:
            d, _ = http_json(f"https://jobs.apple.com/api/v1/jobDetails/{job['ext_id']}", headers=h, opener=opener)
            det = d.get("res") or {}
            job["desc"] = strip_html(" ".join(det.get(k) or "" for k in
                                     ["jobSummary", "description", "minimumQualifications",
                                      "preferredQualifications"]))
            ranges = re.findall(r"\$(\d{1,3}(?:,\d{3})+)\s+and\s+\$(\d{1,3}(?:,\d{3})+)", json.dumps(det.get("postingFooters") or ""))
            job["pay"] = " / ".join(f"${a}–${b}" for a, b in dict.fromkeys(ranges))
            job["detailed"] = True
        except Exception:
            pass  # keep the role; the note can be written from the posting

    jobs = []
    for pid, r in hits.items():
        locs = [l.get("name", "") for l in r.get("locations") or []]
        jobs.append(dict(ext_id=str(pid), title=r["postingTitle"].strip(),
                         url=f"https://jobs.apple.com/en-us/details/{pid}/{r.get('transformedPostingTitle', '')}",
                         location=", ".join(locs), remote=False, posted=iso_day(r.get("postDateInGMT")),
                         pay="", desc="", detailed=False))
    todo = [j for j in jobs if not from_archive(board, j)]
    with cf.ThreadPoolExecutor(4) as ex:  # only the first run fetches ~100; later runs just the new ones
        list(ex.map(detail, todo))
    return jobs, n_all


WORKDAY_POSTED = re.compile(r"Posted (Today|Yesterday|(\d+) Days? Ago)", re.I)


def workday_posted(text):
    m = WORKDAY_POSTED.search(text or "")
    if not m:
        return None  # "Posted 30+ Days Ago"
    days = 0 if m.group(1).lower() == "today" else 1 if m.group(1).lower() == "yesterday" else int(m.group(2))
    return (date.today() - timedelta(days=days)).isoformat()


def search_workday(board, get=None):
    """get(url, body) -> parsed JSON. Default: live HTTP. --import-workday passes a reader of saved files."""
    host, tenant, site = board["token"].split("/")
    base = f"https://{host}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{tenant}/{site}"
    live = get is None
    get = get or (lambda url, body=None: http_json(url, body)[0])
    pause = WORKDAY_PAUSE if live else 0
    with WORKDAY_LOCK:
        if live and WORKDAY_BLOCKED:
            raise RuntimeError("skipped: Workday rate-limited an earlier tenant this run (try again later)")
        hits, n_all = {}, 0
        for q in board["queries"]:
            try:
                d = get(f"{api}/jobs", {"searchText": q, "limit": 20, "offset": 0, "appliedFacets": {}})
            except urllib.error.HTTPError as e:
                if e.code == 429:  # rate limit / bot challenge: back off for the whole run
                    WORKDAY_BLOCKED.append(board["company"])
                raise
            time.sleep(pause)
            n_all = max(n_all, d.get("total") or 0)
            for r in d.get("jobPostings") or []:
                if title_match(board, r.get("title", "")):
                    hits[r["externalPath"]] = r
        jobs = []
        for path, r in hits.items():
            job = dict(ext_id=path.rsplit("_", 1)[-1], title=r["title"].strip(), url=f"{base}/{site}{path}",
                       location=r.get("locationsText", ""), remote=bool(re.search(r"remote", r.get("locationsText", ""), re.I)),
                       posted=workday_posted(r.get("postedOn")), pay="", desc="", detailed=False)
            if not (live and WORKDAY_BLOCKED) and not from_archive(board, job):
                try:
                    d = get(f"{api}{path}")
                    info = d.get("jobPostingInfo") or {}
                    job["desc"] = strip_html(info.get("jobDescription"))
                    job["pay"] = find_pay(job["desc"])
                    job["posted"] = info.get("startDate") or job["posted"]
                    job["detailed"] = True
                    extra = info.get("additionalLocations") or []
                    if info.get("location"):
                        job["location"] = " / ".join([info["location"], *extra])
                except urllib.error.HTTPError as e:
                    if e.code == 429:  # keep the roles found so far, stop calling Workday
                        WORKDAY_BLOCKED.append(board["company"])
                except Exception:
                    pass
                time.sleep(pause)
            jobs.append(job)
    return jobs, n_all


def search_amazon(board):
    hits, n_all = {}, 0
    for q in board["queries"]:
        url = ("https://www.amazon.jobs/en/search.json?sort=recent&result_limit=50&base_query="
               + urllib.parse.quote(q))
        d, _ = http_json(url)
        n_all += len(d.get("jobs") or [])
        for r in d.get("jobs") or []:
            hits[r["id_icims"]] = r
    jobs = []
    for jid, r in hits.items():
        desc = strip_html(" ".join(r.get(k) or "" for k in
                                   ["description", "basic_qualifications", "preferred_qualifications"]))
        job = dict(ext_id=str(jid), title=r["title"].strip(), url="https://www.amazon.jobs" + r["job_path"],
                   location=r.get("normalized_location", ""), remote=False, detailed=True,
                   posted=iso_day(datetime.strptime(re.sub(r"\s+", " ", r["posted_date"]), "%B %d, %Y").isoformat())
                   if r.get("posted_date") else None,
                   pay="", desc=desc)  # search.json has no pay: it's on the posting page
        if relevant(board, job):
            jobs.append(job)
    return jobs, n_all


SEARCH = {"apple": search_apple, "workday": search_workday, "amazon": search_amazon}


def fetch_board(board):
    if board["ats"] in SEARCH:
        found, n_all = SEARCH[board["ats"]](board)
        return merge_cities(found), n_all
    url = API[board["ats"]].format(urllib.parse.quote(board["token"]))
    d = get_json(url)
    raws = d.get("jobs", []) if isinstance(d, dict) else d
    if board["ats"] == "ashby":
        raws = [r for r in raws if r.get("isListed", True)]
    found = []
    for r in raws:
        j = normalize(board, r)
        if relevant(board, j):
            found.append(j)
    return merge_cities(found), len(raws)


def merge_cities(found):
    merged = {}
    for j in found:
        base = base_title(j["title"])
        city = j["title"][len(base):].strip(" -–—()[]") if base != j["title"] else ""
        k = base.lower()
        if k in merged:  # same role posted once per city: one record, all locations
            m = merged[k]
            loc = city or j["location"]
            if loc and loc not in m["locations"]:
                m["locations"].append(loc)
            m["posted"] = max(filter(None, [m["posted"], j["posted"]]), default=None)
            continue
        j["title"] = base
        j["locations"] = [city or j["location"]] if (city or j["location"]) else []
        merged[k] = j
    for j in merged.values():
        if len(j["locations"]) > 1:
            j["location"] = f"{j['locations'][0]} + {len(j['locations']) - 1} more"
    return list(merged.values())


def featured_index():
    """Every external link and posting id already used in a digest."""
    hrefs = set()
    for p in (REPO / "blog").glob("who-is-hiring-speech-ai-*.html"):
        hrefs |= set(re.findall(r'href="(https?://[^"]+)"', p.read_text(encoding="utf-8")))
    return hrefs, "\n".join(hrefs)


def already_featured(rec, hrefs, blob):
    if rec["url"] in hrefs:
        return True
    ext = rec.get("ext_id") or ""
    return len(ext) >= 6 and ext in blob  # same posting under another URL form


def section_for(title):
    for name, rx in SECTIONS:
        if rx.search(title):
            return name
    return SECTIONS[-1][0]


ROLE_START = re.compile(r"\b(about the role|the role|role overview|what you'll do|what you will do|"
                        r"the opportunity|your role|responsibilities|in this role|position overview)\b", re.I)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def li(job):
    loc = job["location"] or ("Remote" if job["remote"] else "")
    meta = " &middot; ".join(x for x in [html.escape(loc), html.escape(job["pay"])] if x)
    desc = re.sub(r"\s+", " ", job["desc"])
    m = ROLE_START.search(desc)  # skip the company boilerplate when we can
    desc = desc[m.start():] if m else desc
    excerpt = html.escape(desc[:600]) + ("…" if len(desc) > 600 else "")
    return (
        f'                    <li id="{slug(job["company"] + "-" + job["title"])}"><strong>{html.escape(job["title"])} &mdash; {html.escape(job["company"])}</strong>\n'
        f'                        <span class="role-loc">&middot; {meta}</span><br>\n'
        f'                        TODO: one-line note.\n'
        f'                        <a href="{html.escape(job["url"])}">View posting</a></li>\n'
        f'                    <!-- posted {job["posted"]} · first seen {job["first_seen"]} · excerpt: {excerpt.replace("--", "–")} -->\n'
    )


def archive_record(b, j, prev, today):
    return {
        "company": b["company"], "ats": b["ats"], "board": b["token"], "ext_id": j["ext_id"],
        "title": j["title"], "url": j["url"], "location": j["location"],
        "locations": j["locations"], "remote": j["remote"], "pay": j["pay"], "posted": j["posted"],
        "section": section_for(j["title"]), "detailed": j.get("detailed", True),
        "first_seen": prev.get("first_seen", today), "last_seen": today,
        "active": True, "closed_on": None,
    }


def import_workday(folder, today):
    """Merge hand-fetched Workday responses (see the docstring) into the archive."""
    folder = pathlib.Path(folder or CANDIDATES / f"workday-{today}")
    if not folder.is_dir():
        raise SystemExit(f"No folder {folder}. Save the curl responses there first (see fetch_jobs.py docstring).")
    boards = [b for b in json.loads((DATA / "boards.json").read_text(encoding="utf-8"))["boards"]
              if b["ats"] == "workday"]
    archive = json.loads(ARCHIVE.read_text(encoding="utf-8")) if ARCHIVE.exists() else {}
    KNOWN.update(archive)
    hrefs, blob = featured_index()
    new_jobs, curls, done = [], [], 0
    for b in boards:
        host, tenant, site = b["token"].split("/")
        if not list(folder.glob(f"{tenant}__search__*.json")):
            continue
        missing_q = [q for q in b["queries"] if not (folder / f"{tenant}__search__{slug(q)}.json").exists()]
        if missing_q:
            print(f"  SKIPPED {b['company']}: no search file for {', '.join(missing_q)}; nothing changed for it")
            continue

        def get(url, body=None, tenant=tenant):
            if body is not None:
                f = folder / f"{tenant}__search__{slug(body['searchText'])}.json"
            else:
                f = folder / f"{tenant}__job__{url.rsplit('_', 1)[-1]}.json"
                if not f.exists():
                    curls.append(f'curl -s "{url}" -o "{f.as_posix()}"')
            return json.loads(f.read_text(encoding="utf-8"))  # missing detail: role kept without one

        jobs = merge_cities(search_workday(b, get=get)[0])
        prefix = f"workday:{b['token']}:"
        board_known = any(k.startswith(prefix) for k in archive)
        seen = set()
        for j in jobs:
            key = prefix + slug(j["title"])
            seen.add(key)
            prev = archive.get(key, {})
            archive[key] = archive_record(b, j, prev, today)
            j["company"], j["first_seen"] = b["company"], archive[key]["first_seen"]
            if j["first_seen"] == today and not already_featured(j, hrefs, blob):
                new_jobs.append(j)
        closed = 0
        for key, rec in archive.items():
            if key.startswith(prefix) and rec.get("active") and key not in seen:
                rec["active"], rec["closed_on"] = False, today
                closed += 1
        done += 1
        print(f"  {b['company']:22} {len(jobs):3} speech roles, {closed} closed"
              + ("" if board_known else "  (first time in the archive: its roles count as already open)"))

    ARCHIVE.write_text(json.dumps(dict(sorted(archive.items())), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    out = CANDIDATES / f"{today}-workday.html"
    out.write_text(f"<!-- Workday roles imported {today}, first seen this run and never featured: {len(new_jobs)} -->\n"
                   "                <ul>\n" + "".join(li(j) for j in new_jobs) + "                </ul>\n", encoding="utf-8")
    print(f"Imported {done} Workday tenant(s) from {folder}. New roles: {len(new_jobs)} -> {out.as_posix()}")
    if curls:
        print(f"{len(curls)} role(s) have no detail file or stored details (no pay or posting date). Fetch them, then rerun:")
        print("\n".join(curls))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=10, help="'recent' window for candidates")
    ap.add_argument("--import-workday", nargs="?", const="", metavar="DIR",
                    help="merge hand-fetched Workday responses (default DIR data/candidates/workday-DATE)")
    ap.add_argument("--date", help="run date for --import-workday (default today; use the fetch run's date)")
    args = ap.parse_args()
    if args.import_workday is not None:
        return import_workday(args.import_workday or None, args.date or date.today().isoformat())
    today = date.today().isoformat()
    since = (date.today() - timedelta(days=args.days)).isoformat()

    boards = json.loads((DATA / "boards.json").read_text(encoding="utf-8"))["boards"]
    archive = json.loads(ARCHIVE.read_text(encoding="utf-8")) if ARCHIVE.exists() else {}
    KNOWN.update(archive)  # snapshot: search boards skip detail calls for roles already stored
    # A board seen for the first time would otherwise make every one of its roles "new".
    known_boards = {k.rsplit(":", 1)[0] for k in archive}

    seen, failed, totals = set(), [], {}
    with cf.ThreadPoolExecutor(8) as ex:
        futs = {ex.submit(fetch_board, b): b for b in boards}
        for f in cf.as_completed(futs):
            b = futs[f]
            try:
                jobs, n_all = f.result()
            except Exception as e:  # keep going; a dead board shouldn't stop the run
                failed.append(f"{b['company']} ({b['ats']}/{b['token']}): {e}")
                continue
            totals[b["company"]] = (len(jobs), n_all)
            for j in jobs:
                key = f"{b['ats']}:{b['token']}:{slug(j['title'])}"
                seen.add(key)
                prev = archive.get(key, {})
                archive[key] = archive_record(b, j, prev, today)
                j["company"], j["first_seen"] = b["company"], archive[key]["first_seen"]
                board_known = f"{b['ats']}:{b['token']}" in known_boards
                if (j["posted"] and j["posted"] >= since) or (board_known and not prev):
                    archive[key]["_candidate"] = j

    failed_boards = {x.split(" (")[0] for x in failed}
    closed = 0
    for key, rec in archive.items():
        if rec.get("active") and key not in seen and rec["company"] not in failed_boards:
            rec["active"], rec["closed_on"] = False, today
            closed += 1

    hrefs, blob = featured_index()
    cand_keys = {k for k, rec in archive.items() if "_candidate" in rec}
    cands = [rec.pop("_candidate") for rec in archive.values() if "_candidate" in rec]
    n_fresh = len(cands)
    cands = [j for j in cands if not already_featured(j, hrefs, blob)]
    cands.sort(key=lambda j: (j["posted"] or "", j["company"]), reverse=True)
    # Older roles still open that no digest has used yet: the top-up pool.
    backlog = [dict(rec, desc="") for k, rec in archive.items()
               if rec["active"] and k not in cand_keys and not already_featured(rec, hrefs, blob)]
    backlog.sort(key=lambda r: (r["posted"] or "", r["company"]), reverse=True)

    DATA.mkdir(exist_ok=True)
    ARCHIVE.write_text(json.dumps(dict(sorted(archive.items())), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    CANDIDATES.mkdir(exist_ok=True)
    out = [f"<!-- Digest candidates {today}: {len(cands)} roles posted since {since} "
           f"(or new since the last run). Pick 12–20, write each note, paste into the digest. -->\n"]
    for name, _ in SECTIONS:
        group = [j for j in cands if section_for(j["title"]) == name]
        if group:
            out.append(f"                <h2>{html.escape(name)}</h2>\n                <ul>\n")
            out.extend(li(j) for j in group)
            out.append("                </ul>\n\n")
    out.append(f"<!-- ===== Still open, never featured: {len(backlog)} older roles, newest first. "
               f"Use these to top up a thin week; mark each \"Posted in <month> and still open\". ===== -->\n"
               "                <ul>\n")
    out.extend(li(j) for j in backlog)
    out.append("                </ul>\n")
    cand_path = CANDIDATES / f"{today}.html"
    cand_path.write_text("".join(out), encoding="utf-8")

    active = sum(1 for r in archive.values() if r["active"])
    print(f"Boards: {len(totals)} ok, {len(failed)} failed")
    for co, (n, n_all) in sorted(totals.items(), key=lambda x: -x[1][0]):
        if n:
            print(f"  {co:22} {n:3} speech roles of {n_all}")
    for msg in failed:
        print(f"  FAILED {msg}")
    print(f"Archive: {len(archive)} roles ({active} open, {closed} closed this run) -> {ARCHIVE.relative_to(REPO)}")
    print(f"Candidates: {len(cands)} new ({n_fresh - len(cands)} more already featured), "
          f"{len(backlog)} older never featured -> {cand_path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
