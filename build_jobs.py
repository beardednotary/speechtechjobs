#!/usr/bin/env python3
"""
Regenerate job-listing sections from the weekly digests.

Run this every time a new digest is published (blog/who-is-hiring-speech-ai-YYYY-MM-DD.html):

    python build_jobs.py

It parses the two most recent digest posts, classifies each role into the
specialty page(s) it matches, and rewrites the content between STJ:* marker
comments in:
  - jobs.html            (latest-digest blurb + full open-roles list)
  - index.html           (homepage "Open roles this week")
  - the 7 specialty pages (voice-biometrics-jobs.html, etc.)
  - the blog guides in BLOG_JOB_TARGETS (an "open roles" mini-list each)
  - every digest's STJ:DIGEST_NAV block (previous/next week links)
  - every older digest's STJ:DIGEST_LATEST banner (points to the newest issue)
  - speech-ai-jobs-europe.html (open roles in Europe and the UK: data/jobs-archive.json
    active roles plus the last two digests)
  - speech-ai-internships.html (internships and early-career roles from the last
    INTERN_DIGEST_WEEKS of digests plus the archive)

data/jobs-archive.json is written by fetch_jobs.py and is gitignored, so run
fetch_jobs.py first on a fresh checkout. Without it the Europe page falls back to
the last two digests only.

Nothing here touches the digest posts themselves — those are still written
by hand from templates/digest-template.html.
"""
import html
import json
import re
import pathlib
from datetime import datetime, timedelta

REPO = pathlib.Path(__file__).parent
BLOG = REPO / "blog"
ARCHIVE = REPO / "data" / "jobs-archive.json"
INTERN_DIGEST_WEEKS = 8     # internships stay open for months; look back this far in the digests

DIGEST_RE = re.compile(r"^who-is-hiring-speech-ai-(\d{4})-(\d{2})-(\d{2})\.html$")
DIGESTS_TO_USE = 2          # how many recent weekly digests to pull roles from
JOBS_PAGE_MAX = 20          # cap on /jobs
HOME_MAX = 6                # cap on homepage
SPECIALTY_MAX = 4           # cap per specialty page
BLOG_MINI_MAX = 3           # cap on blog "open roles" mini-lists

# Blog guide -> specialty its STJ:BLOG_JOBS:<slug> mini-list draws from ("general" = newest roles).
# Guides are where most organic traffic lands, so each high-traffic guide gets a block near the top.
BLOG_JOB_TARGETS = {
    "speech-recognition-engineer-salary-2026": "general",
    "what-is-kaldi-complete-guide-2026": "open-source-asr-jobs",
    "speech-tech-conferences-2026": "asr-research-jobs",
    "speech-tech-conferences-2027": "asr-research-jobs",
    "interspeech-2027": "asr-research-jobs",
    "asr-benchmarks-2026": "general",
    "icassp-2027": "asr-research-jobs",
    "is-kaldi-still-used-2026": "open-source-asr-jobs",
    "speech-recognition-interview-questions-2026": "general",
    "asru-2026": "asr-research-jobs",
}

SPECIALTY_LABELS = {
    "whisper-jobs": "Whisper",
    "open-source-asr-jobs": "Open Source ASR",
    "asr-research-jobs": "ASR Research",
    "embedded-voice-ai-jobs": "Embedded Voice AI",
    "speech-analytics-jobs": "Speech Analytics",
    "spoken-nlp-jobs": "Spoken NLP",
    "voice-biometrics-jobs": "Voice Biometrics",
}

SPECIALTY_KEYWORDS = {
    "whisper-jobs": ["whisper"],
    "open-source-asr-jobs": [
        "kaldi", "espnet", "vosk", "open source", "open-source", "self-host",
        "data & platform", "ml data", "platform engineer",
    ],
    "asr-research-jobs": [
        "research scientist", "self-supervised", "wav2vec", "hubert", "conformer",
        "rnn-t", "phd", "foundation model", "spatial audio", "research",
    ],
    "embedded-voice-ai-jobs": [
        "on-device", "edge device", "edge devices", "embedded", "firmware",
        "tflite", "quantization", "dsp", "non-nvidia", "hardware",
    ],
    "speech-analytics-jobs": [
        "speech analytics", "conversation intelligence", "contact center",
        "call center", "revenue intelligence", "communications capture",
    ],
    "spoken-nlp-jobs": [
        "conversational ai", "nlu", "intent", "dialogue", "voice agent",
        "voice interface", "forward deployed", "voice-ai",
    ],
    "voice-biometrics-jobs": [
        "speaker verification", "voice biometric", "anti-spoof", "antispoof",
        "deepfake", "liveness",
    ],
}


def find_digests():
    files = []
    for f in BLOG.glob("who-is-hiring-speech-ai-*.html"):
        m = DIGEST_RE.match(f.name)
        if m:
            y, mo, d = map(int, m.groups())
            files.append((datetime(y, mo, d), f))
    files.sort(key=lambda x: x[0], reverse=True)
    return files


def parse_digest(ddate, path):
    s = path.read_text(encoding="utf-8")
    label = f"Who's Hiring in Speech AI — {ddate.strftime('%B')} {ddate.day}, {ddate.year}"
    digest_url = f"/blog/{path.stem}"
    roles = []
    # A section may open with a one-line <p class="section-lead"> takeaway before its list.
    for h2 in re.finditer(r"<h2>(.*?)</h2>\s*(?:<p[^>]*>.*?</p>\s*)?<ul>(.*?)</ul>", s, re.S):
        category = html.unescape(h2.group(1)).strip()
        ul = h2.group(2)
        for li in re.finditer(r"<li[^>]*>(.*?)</li>", ul, re.S):
            block = li.group(1)
            ms = re.search(r"<strong>(.*?)</strong>", block, re.S)
            if not ms:
                continue
            strong = re.sub(r"\s+", " ", ms.group(1)).strip()
            if "&mdash;" in strong:
                title_raw, company_raw = strong.rsplit("&mdash;", 1)
            elif "—" in strong:
                title_raw, company_raw = strong.rsplit("—", 1)
            else:
                title_raw, company_raw = strong, ""
            title_raw = title_raw.strip()
            company_raw = company_raw.strip()

            mloc = re.search(r'<span class="role-loc">(.*?)</span>', block, re.S)
            meta_html = re.sub(r"\s+", " ", mloc.group(1)).strip() if mloc else ""

            ma = re.search(r'<a href="([^"]+)"[^>]*>', block)
            role_url = ma.group(1) if ma else "#"

            note = ""
            if mloc:
                after = block[mloc.end():]
                after = re.sub(r"^\s*<br\s*/?>", "", after, count=1).strip()
                idx = after.find("<a ")
                note = after[:idx].strip() if idx != -1 else after.strip()
                note = re.sub(r"\s+", " ", note)

            roles.append({
                "title": title_raw,
                "company": company_raw,
                "meta": meta_html,
                "note": note,
                "url": role_url,
                "category": category,
                "ddate": ddate,
                "digest_label": label,
                "digest_url": digest_url,
            })
    return label, digest_url, roles


def classify(role):
    text = f"{role['title']} {role['note']} {role['category']}".lower()
    hits = []
    for slug, kws in SPECIALTY_KEYWORDS.items():
        score = sum(1 for k in kws if k in text)
        if score:
            hits.append((slug, score))
    hits.sort(key=lambda x: -x[1])
    return [s for s, _ in hits]


def truncate(text, n):
    if len(text) <= n:
        return text
    cut = text[:n]
    amp = cut.rfind("&")
    if amp != -1 and ";" not in cut[amp:]:
        cut = cut[:amp]
    sp = cut.rfind(" ")
    if sp > n * 0.6:
        cut = cut[:sp]
    return cut.rstrip() + "…"


def render_card(role, note_chars=None):
    posted = f"{role['ddate'].strftime('%b')} {role['ddate'].day}"
    note = role["note"]
    if note_chars:
        note = truncate(note, note_chars)
    note_html = f'<div style="font-size:13px;color:var(--fg);margin-top:8px;">{note}</div>' if note else ""
    meta = f" {role['meta']}" if role["meta"] else ""
    return (
        f'<a href="{role["url"]}" target="_blank" rel="noopener" '
        f'style="display:block;background:#fff;border:1px solid var(--border);border-radius:8px;'
        f'padding:18px 22px;margin-bottom:12px;text-decoration:none;color:var(--fg);">'
        f'<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:baseline;">'
        f'<span style="font-size:16px;font-weight:600;">{role["title"]}</span>'
        f'<span style="font-size:12px;color:var(--muted);white-space:nowrap;">Posted {posted}</span>'
        f'</div>'
        f'<div style="font-size:14px;color:var(--muted);margin-top:2px;">{role["company"]}{meta}</div>'
        f'{note_html}'
        f'<div style="font-size:12px;color:var(--accent);font-weight:600;margin-top:10px;">View posting &rarr;</div>'
        f'</a>'
    )


def mini_list(primary, pool, n):
    """Up to n roles, one per company: specialty matches first, topped up with the newest roles."""
    picked, companies = [], set()
    for role in list(primary) + list(pool):
        company = re.sub(r"\s*\(.*?\)", "", role["company"])
        if len(picked) == n:
            break
        if company in companies:
            continue
        picked.append(role)
        companies.add(company)
    return picked


def render_list(roles, note_chars=None, empty_html=""):
    if not roles:
        return empty_html
    return "\n".join(render_card(r, note_chars) for r in roles)


def replace_marker(text, name, new_inner, path_for_error, allow_missing=False):
    pattern = re.compile(
        r"(<!--\s*STJ:" + re.escape(name) + r"(?::[a-z0-9-]+)?\s*-->)(.*?)(<!--\s*/STJ:" + re.escape(name) + r"\s*-->)",
        re.S,
    )
    new_text, count = pattern.subn(lambda m: m.group(1) + new_inner + m.group(3), text)
    if count == 0 and not allow_missing:
        raise RuntimeError(f"marker STJ:{name} not found in {path_for_error}")
    return new_text


def replace_marker_by_slug(text, name, slug, new_inner, path_for_error):
    pattern = re.compile(
        r"(<!--\s*STJ:" + re.escape(name) + r":" + re.escape(slug) + r"\s*-->)(.*?)(<!--\s*/STJ:" + re.escape(name) + r"\s*-->)",
        re.S,
    )
    new_text, count = pattern.subn(lambda m: m.group(1) + new_inner + m.group(3), text)
    if count == 0:
        raise RuntimeError(f"marker STJ:{name}:{slug} not found in {path_for_error}")
    return new_text


# ---------------------------------------------------------------------------
# Europe and internships pages
# ---------------------------------------------------------------------------

# (country, pattern). Order matters only for the order countries are listed in
# when a role names several. Bare "Cambridge" is left out on purpose: Apple's
# "Cambridge" roles are in Massachusetts.
EU_COUNTRIES = [
    ("United Kingdom", r"United Kingdom|\bUK\b|England|Scotland|\bGBR\b|London|Edinburgh|Manchester|Bristol|Cambridge, (?:England|UK)"),
    ("Germany", r"Germany|Berlin|Munich|München|Aachen|Hamburg|Frankfurt|Cologne"),
    ("France", r"France|Paris|Grenoble|Lyon"),
    ("Spain", r"Spain|Barcelona|Madrid"),
    ("Switzerland", r"Switzerland|Zurich|Zürich|Geneva|Lausanne"),
    ("Netherlands", r"Netherlands|Amsterdam|Eindhoven"),
    ("Poland", r"Poland|Warsaw|Krak[oó]w|Gda[nń]sk|Wroc[lł]aw"),
    ("Ireland", r"Ireland|Dublin"),
    ("Sweden", r"Sweden|Stockholm"),
    ("Denmark", r"Denmark|Copenhagen"),
    ("Norway", r"Norway|Oslo"),
    ("Finland", r"Finland|Helsinki"),
    ("Italy", r"Italy|Milan|Rome|Turin"),
    ("Portugal", r"Portugal|Lisbon|Porto"),
    ("Belgium", r"Belgium|Brussels"),
    ("Austria", r"Austria|Vienna"),
    ("Czech Republic", r"Czech|Prague|Brno"),
    ("Bulgaria", r"Bulgaria|Sofia"),
    ("Romania", r"Romania|Bucharest|Cluj"),
    ("Greece", r"Greece|Athens"),
    ("Estonia", r"Estonia|Tallinn"),
]
EU_REMOTE = re.compile(r"\bEMEA\b|\bEurope\b|\bEU\b", re.I)
EARLY_CAREER = re.compile(
    r"\bintern(?:ship)?s?\b|\bgraduate\b|new grad|\bstudents?\b|apprentice|early[- ]career"
    r"|\bjunior\b|\bjr\.?\s|entry[- ]level|working student|residency",
    re.I,
)


def plain(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def load_archive_active():
    if not ARCHIVE.exists():
        return []
    data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    return [r for r in data.values() if r.get("active")]


def eu_countries(text):
    found = []
    for country, pat in EU_COUNTRIES:
        if re.search(pat, text) and country not in found:
            found.append(country)
    if not found and EU_REMOTE.search(text):
        found.append("Remote in Europe")
    return found


def parse_day(s):
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def archive_role(r):
    locs = r.get("locations") or [r.get("location", "")]
    loc = "; ".join(l for l in locs if l) or r.get("location", "")
    pay = r.get("pay") or "compensation not listed"
    return {
        "title": html.escape(r["title"]),
        "company": html.escape(r["company"]),
        "meta": f"&middot; {html.escape(loc)} &middot; {html.escape(pay)}",
        "note": "",
        "url": r["url"],
        "posted": parse_day(r.get("posted")),
        "digest": None,
        "loc_text": " ".join(locs),
        "has_pay": bool(r.get("pay")),
        "archive_title": html.escape(r["title"]),
    }


def digest_role(r):
    meta_text = plain(r["meta"])
    return {
        "title": r["title"],
        "company": r["company"],
        "meta": r["meta"],
        "note": r["note"],
        "url": r["url"],
        "posted": None,
        "digest": r,
        "loc_text": meta_text,
        "has_pay": "not listed" not in meta_text and any(c in meta_text for c in "$£€₹"),
    }


def merge_sources(archive_roles, digest_roles):
    """One entry per posting URL. Digest entries carry the hand-written note; the
    archive supplies the real posting date and confirms the role is still open."""
    by_url = {}
    for r in archive_roles:
        by_url[r["url"]] = r
    for r in digest_roles:
        if r["url"] in by_url:
            a = by_url[r["url"]]
            r = dict(r, posted=a["posted"], loc_text=r["loc_text"] + " " + a["loc_text"],
                     archive_title=a["title"])
        by_url[r["url"]] = r
    return list(by_url.values())


def group_variants(roles):
    """Collapse one company's near-identical postings that differ only by a
    parenthetical, e.g. Apple's 'Language Engineer (Danish), Global Siri'."""
    groups, order = {}, []
    for r in roles:
        key = (r["company"], re.sub(r"\s*\([^)]*\)", "", r["title"]).strip())
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)
    out = []
    for key in order:
        members = groups[key]
        if len(members) == 1:
            out.append(members[0])
            continue
        first = dict(members[0])
        first["title"] = f"{key[1]} ({len(members)} postings)"
        first["variants"] = []
        for m in members:
            mm = re.search(r"\(([^)]*)\)", m.get("archive_title") or m["title"])
            first["variants"].append((mm.group(1) if mm else m["title"], m["url"]))
        first["note"] = ""
        out.append(first)
    return out


def posted_label(role, today):
    p = role.get("posted")
    if not p:
        if role.get("digest"):
            d = role["digest"]["ddate"]
            return f'In the {d.strftime("%b")} {d.day} digest'
        return ""
    if p.year != today.year:
        return f'Posted {p.strftime("%b")} {p.day}, {p.year}'
    return f'Posted {p.strftime("%b")} {p.day}'


CARD_STYLE = ("display:block;background:#fff;border:1px solid var(--border);border-radius:8px;"
              "padding:18px 22px;margin-bottom:12px;text-decoration:none;color:var(--fg);")


def render_page_card(role, today):
    label = posted_label(role, today)
    label_html = f'<span style="font-size:12px;color:var(--muted);white-space:nowrap;">{label}</span>' if label else ""
    head = (
        f'<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:baseline;">'
        f'<span style="font-size:16px;font-weight:600;">{role["title"]}</span>{label_html}</div>'
        f'<div style="font-size:14px;color:var(--muted);margin-top:2px;">{role["company"]} {role["meta"]}</div>'
    )
    note = truncate(role["note"], 320) if role.get("note") else ""
    note_html = f'<div style="font-size:13px;color:var(--fg);margin-top:8px;">{note}</div>' if note else ""
    if role.get("variants"):
        links = " &middot; ".join(
            f'<a href="{u}" target="_blank" rel="noopener" style="color:var(--accent);">{html.escape(html.unescape(v))}</a>'
            for v, u in role["variants"]
        )
        return (f'<div style="{CARD_STYLE}">{head}'
                f'<div style="font-size:13px;margin-top:10px;">One posting per variant: {links}</div></div>')
    return (
        f'<a href="{role["url"]}" target="_blank" rel="noopener" style="{CARD_STYLE}">{head}{note_html}'
        f'<div style="font-size:12px;color:var(--accent);font-weight:600;margin-top:10px;">View posting &rarr;</div></a>'
    )


def sort_key(role):
    d = role.get("posted") or (role["digest"]["ddate"] if role.get("digest") else datetime(2000, 1, 1))
    return d


def build_europe(pool, today):
    archive = [archive_role(r) for r in load_archive_active()]
    roles = merge_sources(archive, [digest_role(r) for r in pool])
    by_country = {}
    for r in roles:
        countries = eu_countries(r["loc_text"])
        if not countries:
            continue
        r["countries"] = countries
        bucket = countries[0] if len(countries) == 1 else "Several countries or remote"
        by_country.setdefault(bucket, []).append(r)

    total = sum(len(v) for v in by_country.values())
    companies = {}
    for v in by_country.values():
        for r in v:
            c = plain(r["company"])
            companies[c] = companies.get(c, 0) + 1
    with_pay = sum(1 for v in by_country.values() for r in v if r["has_pay"])

    def country_order(item):
        name, rs = item
        return (name == "Several countries or remote", -len(rs), name)

    parts = []
    for name, rs in sorted(by_country.items(), key=country_order):
        rs = group_variants(sorted(rs, key=sort_key, reverse=True))
        n = sum(len(r.get("variants") or [1]) for r in rs)
        parts.append(f'<h3 style="font-size:19px;font-weight:600;margin:28px 0 12px;">{html.escape(name)} '
                     f'<span style="color:var(--muted);font-weight:400;font-size:15px;">({n})</span></h3>')
        parts.extend(render_page_card(r, today) for r in rs)

    top = sorted(companies.items(), key=lambda kv: (-kv[1], kv[0]))
    top_txt = ", ".join(f"{html.escape(c)} ({n})" for c, n in top[:6])
    biggest = sorted(by_country.items(), key=lambda kv: -len(kv[1]))
    country_txt = ", ".join(f"{html.escape(c)} {len(v)}" for c, v in biggest[:4])
    summary = (
        f'<strong>{total} open speech AI roles in Europe and the UK</strong> at {len(companies)} companies, '
        f'updated {today.strftime("%B")} {today.day}, {today.year}. Most are in: {country_txt}. '
        f'Hiring the most: {top_txt}. Only {with_pay} of the {total} list pay in the posting.'
    )
    return summary, "\n".join(parts), total


def build_internships(digests, today):
    cutoff = today - timedelta(weeks=INTERN_DIGEST_WEEKS)
    digest_roles = []
    for ddate, path in digests:
        if ddate < cutoff:
            break
        _, _, roles = parse_digest(ddate, path)
        digest_roles.extend(r for r in roles if EARLY_CAREER.search(plain(r["title"])))
    # Newest digest wins when a role was featured twice.
    seen, unique = set(), []
    for r in digest_roles:
        if r["url"] not in seen:
            seen.add(r["url"])
            unique.append(digest_role(r))
    archive = [archive_role(r) for r in load_archive_active() if EARLY_CAREER.search(r["title"])]
    archive = [a for a in archive if a["url"] not in seen]
    roles = sorted(unique, key=sort_key, reverse=True) + sorted(archive, key=sort_key, reverse=True)
    companies = sorted({plain(r["company"]) for r in roles})
    body = "\n".join(render_page_card(r, today) for r in roles)
    if roles:
        summary = (
            f'<strong>{len(roles)} internship and early-career role{"s" if len(roles) != 1 else ""}</strong> '
            f'from our digests in the last {INTERN_DIGEST_WEEKS} weeks, at {html.escape(", ".join(companies))}. '
            f'Updated {today.strftime("%B")} {today.day}, {today.year}. Roles from older digests may have '
            f'closed, so check the posting before you apply.'
        )
    else:
        summary = ('<strong>No internships in the last few digests.</strong> They come in waves, '
                   'mostly from October to January. Subscribe below to get the next ones.')
    return summary, body, len(roles)


def main():
    digests = find_digests()
    if not digests:
        print("No digest posts found under blog/. Nothing to do.")
        return

    latest_date, latest_path = digests[0]
    latest_label, latest_url, latest_roles = parse_digest(latest_date, latest_path)

    pool = []
    used = digests[:DIGESTS_TO_USE]
    for ddate, path in used:
        _, _, roles = parse_digest(ddate, path)
        pool.extend(roles)
    pool.sort(key=lambda r: r["ddate"], reverse=True)

    by_specialty = {slug: [] for slug in SPECIALTY_LABELS}
    for role in pool:
        for slug in classify(role):
            if len(by_specialty[slug]) < 50:
                by_specialty[slug].append(role)

    # ---- jobs.html ----
    jobs_path = REPO / "jobs.html"
    s = jobs_path.read_text(encoding="utf-8")
    digest_block = (
        f'\n                <div>\n'
        f'                    <strong>Latest digest</strong><br>\n'
        f'                    <span>{latest_label} &middot; {len(latest_roles)} roles</span>\n'
        f'                </div>\n'
        f'                <a href="{latest_url}">Read it</a>\n                '
    )
    s = replace_marker(s, "LATEST_DIGEST", digest_block, jobs_path)
    listings = render_list(pool[:JOBS_PAGE_MAX])
    s = replace_marker(s, "JOB_LISTINGS", "\n" + listings + "\n", jobs_path)
    jobs_path.write_text(s, encoding="utf-8")
    print(f"jobs.html: {len(pool[:JOBS_PAGE_MAX])} roles listed")

    # ---- index.html ----
    idx_path = REPO / "index.html"
    s = idx_path.read_text(encoding="utf-8")
    listings = render_list(pool[:HOME_MAX])
    s = replace_marker(s, "JOB_LISTINGS", "\n" + listings + "\n", idx_path)
    idx_path.write_text(s, encoding="utf-8")
    print(f"index.html: {len(pool[:HOME_MAX])} roles listed")

    # ---- specialty pages ----
    for slug, label in SPECIALTY_LABELS.items():
        page_path = REPO / f"{slug}.html"
        if not page_path.exists():
            continue
        s = page_path.read_text(encoding="utf-8")
        roles = by_specialty[slug][:SPECIALTY_MAX]
        empty = (
            f'<p><strong>Live openings:</strong> no {label} roles in this week’s digest &mdash; '
            f'<a href="/jobs">see all open roles</a> or <a href="#newsletter">get the next digest</a>.</p>'
        )
        if roles:
            intro = (
                f'<p style="margin-bottom:16px;"><strong>Live openings:</strong> '
                f'{len(roles)} {label} role{"s" if len(roles) != 1 else ""} from the last '
                f'{DIGESTS_TO_USE} digests &mdash; <a href="/jobs">see all open roles</a>.</p>'
            )
            inner = intro + "\n" + render_list(roles)
        else:
            inner = empty
        s = replace_marker_by_slug(s, "SPECIALTY_JOBS", slug, inner, page_path)
        page_path.write_text(s, encoding="utf-8")
        print(f"{slug}.html: {len(roles)} roles listed")

    # ---- blog mini-lists ----
    for stem, slug in BLOG_JOB_TARGETS.items():
        path = BLOG / f"{stem}.html"
        if not path.exists():
            continue
        primary = pool if slug == "general" else by_specialty[slug]
        roles = mini_list(primary, pool, BLOG_MINI_MAX)
        s = path.read_text(encoding="utf-8")
        if roles:
            inner = render_list(roles, note_chars=140)
        else:
            inner = '<p style="font-size:14px;">No matching roles in this week’s digest &mdash; <a href="/jobs">see all open roles</a>.</p>'
        s = replace_marker_by_slug(s, "BLOG_JOBS", slug, "\n" + inner + "\n", path)
        path.write_text(s, encoding="utf-8")
        print(f"{path.name}: {len(roles)} roles listed")

    # ---- Europe and internships pages ----
    for page, builder, prefix in (
        ("speech-ai-jobs-europe.html", lambda: build_europe(pool, latest_date), "EUROPE"),
        ("speech-ai-internships.html", lambda: build_internships(digests, latest_date), "INTERN"),
    ):
        path = REPO / page
        if not path.exists():
            continue
        summary, body, n = builder()
        s = path.read_text(encoding="utf-8")
        s = replace_marker(s, f"{prefix}_SUMMARY", summary, path)
        s = replace_marker(s, f"{prefix}_JOBS", "\n" + body + "\n", path)
        path.write_text(s, encoding="utf-8")
        print(f"{page}: {n} roles listed")

    # ---- digest prev/next nav ----
    chrono = list(reversed(digests))
    for i, (ddate, path) in enumerate(chrono):
        s = path.read_text(encoding="utf-8")
        if "STJ:DIGEST_NAV" not in s:
            continue
        links = []
        if i > 0:
            pd, pp = chrono[i - 1]
            links.append(f'<a href="/blog/{pp.stem}">&larr; Previous week: {pd.strftime("%B")} {pd.day} digest</a>')
        if i < len(chrono) - 1:
            nd, np_ = chrono[i + 1]
            links.append(f'<a href="/blog/{np_.stem}">Next week: {nd.strftime("%B")} {nd.day} digest &rarr;</a>')
        inner = '<p style="margin-top:16px;">' + " &middot; ".join(links) + "</p>" if links else ""
        s = replace_marker(s, "DIGEST_NAV", inner, path)
        # Older issues point readers (and crawlers / AI assistants, which keep citing
        # old issues) at the current one. Empty on the newest issue.
        if path == latest_path:
            banner = ""
        else:
            banner = (
                '<div style="background:#fff8e6;border:1px solid #f5d98b;border-radius:8px;'
                'padding:14px 18px;margin:0 0 24px;font-size:15px;line-height:1.5;">'
                f'This is the {ddate.strftime("%B")} {ddate.day}, {ddate.year} issue, so some of these '
                'roles may have closed. <strong>Latest:</strong> '
                f'<a href="{latest_url}" style="color:var(--accent);font-weight:600;">{latest_label}</a> '
                f'({len(latest_roles)} roles) &rarr;</div>'
            )
        s = replace_marker(s, "DIGEST_LATEST", banner, path, allow_missing=True)
        path.write_text(s, encoding="utf-8")
    print(f"digest nav: linked {len(chrono)} digests")

    print(f"\nDone. Latest digest: {latest_label} ({len(latest_roles)} roles). Pool: {len(pool)} roles from {len(used)} digests.")


if __name__ == "__main__":
    main()
