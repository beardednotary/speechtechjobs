#!/usr/bin/env python3
"""
Build the monthly Speech AI Hiring Index from the role archive.

    python fetch_jobs.py                       # refresh data/jobs-archive.json first
    python build_hiring_index.py               # edition for the current month (last month if today is the 1st-10th)
    python build_hiring_index.py --month 2026-12

Everything comes from data/jobs-archive.json, which records when each role was
first seen, last seen and closed on every fetch_jobs.py run. The script
replays those runs, so it can rebuild any past month the archive covers.

Writes:
  blog/speech-ai-hiring-index-YYYY-MM.html     the edition page (shell copied from jobs.html)
  data/hiring-index/YYYY-MM.json               the edition's numbers, kept as a record
  data/email/YYYY-MM-hiring-index-carousel.md  Claude Design prompt + LinkedIn caption
  data/email/YYYY-MM-hiring-index-email.html   paste-ready Brevo block with UTM'd links
and adds or refreshes the edition's card in blog/index.html and its line in sitemap.xml.
Safe to rerun: each rerun replaces the files and the card.

How the numbers are counted:
  - A "role" is one company + title. The same role posted in several cities counts once.
  - Open on a date = first seen on or before that run and not yet closed.
  - New = open at a run but not at the run before. Closed = the reverse.
  - Boards added during the month (e.g. Apple, Amazon and Workday on 2026-12-01) bring their
    already-open roles into the totals, but those roles don't count as "new".
  - The month-on-month change uses only the boards tracked in both months.
"""
import argparse
import html
import json
import pathlib
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta

from build_jobs import EARLY_CAREER, eu_countries
from build_salaries import GROUPS, group_of, k, parse_pay

REPO = pathlib.Path(__file__).parent
ARCHIVE = REPO / "data" / "jobs-archive.json"
SITE = "https://speechtechjobs.com"
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

US = re.compile(
    r"United States|\bUSA?\b|U\.S\.|North America|California|\bCA\b|New York|\bNYC\b|Seattle|Washington"
    r"|Boston|Austin|Cupertino|San Francisco|Bay Area|Sunnyvale|Santa Clara|Palo Alto|Mountain View"
    r"|Menlo Park|San Jose|San Diego|Los Angeles|Boulder|Richardson|Plantation|\bTX\b|\bFL\b"
    r"|Cambridge(?!, (?:England|UK|United Kingdom))|Canada|Montreal|Toronto|Vancouver", re.I)
APAC = re.compile(
    r"India|Bengaluru|Bangalore|Hyderabad|Singapore|China|Shanghai|Suzhou|Beijing|Shenzhen|Japan|Tokyo"
    r"|Minato|Korea|Seoul|Australia|Sydney|Vietnam|Ho Chi Minh|Taiwan|Taipei", re.I)
LATAM = re.compile(r"Mexico|Colombia|Argentina|Brazil|Chile", re.I)
REGIONS = ["US & Canada", "Europe & UK", "Asia-Pacific", "Latin America", "Other or unspecified"]
LEVELS = [
    ("Internship & early career", EARLY_CAREER),
    ("Manager, director & head of", re.compile(r"\b(manager|director|head of|vp|vice president|chief)\b", re.I)),
    ("Senior, staff, principal & lead", re.compile(r"\b(senior|sr\.?|staff|principal|lead|distinguished)\b", re.I)),
]


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def day(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def nice(d):
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def role_key(r):
    return (r["company"], re.sub(r"\s+", " ", r["title"].lower()).strip())


def is_open(r, d):
    first, closed = day(r["first_seen"]), day(r.get("closed_on"))
    return first <= d and (closed is None or closed > d)


def regions_of(r):
    text = " ; ".join(r.get("locations") or [r.get("location") or ""])
    found = []
    if US.search(text):
        found.append("US & Canada")
    if eu_countries(text):
        found.append("Europe & UK")
    if APAC.search(text):
        found.append("Asia-Pacific")
    if LATAM.search(text):
        found.append("Latin America")
    return found or ["Other or unspecified"]


def level_of(title):
    for name, rx in LEVELS:
        if rx.search(title):
            return name
    return "Other or unlevelled"


class Archive:
    def __init__(self, records):
        self.records = records
        dates = set()
        for r in records:
            dates.update(d for d in (day(r["first_seen"]), day(r["last_seen"]), day(r.get("closed_on"))) if d)
        self.runs = sorted(dates)
        self.board_start = {}
        for r in records:
            b, f = r["board"], day(r["first_seen"])
            self.board_start[b] = min(self.board_start.get(b, f), f)
        self.by_key = defaultdict(list)
        for r in records:
            self.by_key[role_key(r)].append(r)
        self.key_board = {key: rs[0]["board"] for key, rs in self.by_key.items()}

    def open_at(self, d):
        """{key: representative record} for roles open at run date d."""
        out = {}
        for key, rs in self.by_key.items():
            live = [r for r in rs if is_open(r, d)]
            if live:
                out[key] = max(live, key=lambda r: r["first_seen"])
        return out

    def rep(self, key):
        return max(self.by_key[key], key=lambda r: r["last_seen"])


def month_bounds(ym):
    y, m = map(int, ym.split("-"))
    start = date(y, m, 1)
    end = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return start, end


def edition(arc, ym):
    """Every number for one month. None if the archive has no run in that month."""
    start, last_day = month_bounds(ym)
    runs = [r for r in arc.runs if start <= r <= last_day]
    if not runs:
        return None
    end = runs[-1]
    before = [r for r in arc.runs if r < start]
    prev_end = before[-1] if before else None

    opened, closed, baseline = {}, {}, set()
    for run in runs:
        i = arc.runs.index(run)
        if i == 0:
            baseline.update(arc.open_at(run))
            continue
        was, now = arc.open_at(arc.runs[i - 1]), arc.open_at(run)
        for key, r in now.items():
            if key in was:
                continue
            if arc.board_start[arc.key_board[key]] >= run:
                baseline.add(key)
            else:
                opened[key] = (r, run)
        for key in was.keys() - now.keys():
            closed[key] = (was[key], run)

    open_end = arc.open_at(end)
    added_boards = sorted({b for b, s in arc.board_start.items() if start <= s <= end and s != arc.runs[0]})
    added_cos = sorted({r["company"] for r in arc.records if r["board"] in added_boards})

    panel = None
    if prev_end:
        open_prev = arc.open_at(prev_end)
        in_panel = {key: r for key, r in open_end.items() if arc.board_start[arc.key_board[key]] <= prev_end}
        panel = {"prev_date": prev_end, "prev": open_prev, "now": in_panel,
                 "companies": len({r["company"] for r in open_prev.values()} | {r["company"] for r in in_panel.values()})}

    def pays(rs):
        return [p for p in (parse_pay(r.get("pay")) for r in rs) if p]

    open_rs = list(open_end.values())
    us_pay = pays(open_rs)
    eu_rs = [r for r in open_rs if "Europe & UK" in regions_of(r)]
    us_rs = [r for r in open_rs if "US & Canada" in regions_of(r)]
    ages = [(end - day(r["posted"])).days for r in open_rs if day(r.get("posted")) and day(r["posted"]) <= end]
    lifetimes = [(c - day(r["posted"])).days for r, c in closed.values()
                 if day(r.get("posted")) and day(r["posted"]) <= c]

    return {
        "month": ym, "start": start, "end": end, "runs": runs, "prev_end": prev_end,
        "first_run": arc.runs[0],
        "open": open_end, "opened": opened, "closed": closed, "baseline": baseline,
        "added_boards": added_boards, "added_companies": added_cos, "panel": panel,
        "companies": sorted({r["company"] for r in open_rs}),
        "remote": sum(1 for r in open_rs if r.get("remote")),
        "pay": us_pay,
        "pay_listed_eu": (sum(1 for r in eu_rs if (r.get("pay") or "").strip()), len(eu_rs)),
        "pay_listed_us": (sum(1 for r in us_rs if (r.get("pay") or "").strip()), len(us_rs)),
        "median_age": statistics.median(ages) if ages else None,
        "median_lifetime": statistics.median(lifetimes) if lifetimes else None,
        "has_flow": bool(prev_end) or len(runs) > 1,
        "searched": sorted({r["company"] for r in arc.records if r["ats"] in ("apple", "amazon", "workday")}),
        "lifetime_n": len(lifetimes),
    }


def mid(p):
    return (p[0] + p[1]) / 2


def pct(a, b):
    return f"{round(100 * a / b)}%" if b else "n/a"


def change(a, b):
    if not a:
        return "new"
    d = round(100 * (b - a) / a)
    return f"{'+' if d > 0 else ''}{d}%"


def summary(e):
    """The edition's numbers as plain JSON (no records)."""
    p = e["panel"]
    return {
        "month": e["month"], "data_through": e["end"].isoformat(),
        "fetch_runs": [r.isoformat() for r in e["runs"]],
        "open_roles": len(e["open"]), "companies": len(e["companies"]),
        "new_roles": len(e["opened"]), "closed_roles": len(e["closed"]),
        "roles_from_newly_tracked_boards": len(e["baseline"]),
        "newly_tracked_companies": e["added_companies"],
        "same_company_change": None if not p else {
            "since": p["prev_date"].isoformat(), "companies": p["companies"],
            "open_before": len(p["prev"]), "open_now": len(p["now"])},
        "remote_share": round(e["remote"] / len(e["open"]), 3) if e["open"] else None,
        "roles_with_usd_pay": len(e["pay"]),
        "median_usd_midpoint": round(statistics.median(mid(x) for x in e["pay"])) if e["pay"] else None,
        "pay_listed_europe": list(e["pay_listed_eu"]), "pay_listed_us_canada": list(e["pay_listed_us"]),
        "median_days_open_for_open_roles": e["median_age"],
        "median_days_open_for_closed_roles": e["median_lifetime"],
        "by_section": dict(Counter(r["section"] for r in e["open"].values()).most_common()),
        "by_company": dict(Counter(r["company"] for r in e["open"].values()).most_common()),
        "by_region": dict(Counter(g for r in e["open"].values() for g in regions_of(r)).most_common()),
        "by_level": dict(Counter(level_of(r["title"]) for r in e["open"].values()).most_common()),
    }


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

def esc(s):
    return html.escape(str(s))


def _and(names):
    names = [esc(n) for n in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def bar_table(rows, total, prev=None, label="Group"):
    """rows: [(name, count)]. prev: {name: count} for the same-company panel, or None."""
    top = max((c for _, c in rows), default=1) or 1
    head = f"<th>{esc(label)}</th><th>Open roles</th><th>Share</th>"
    if prev is not None:
        head += "<th>Change, same companies</th>"
    body = []
    for name, c in rows:
        cells = (f'<td>{esc(name)}</td><td><div class="hi-bar"><span style="width:{max(4, round(100 * c / top))}%"></span>'
                 f"<b>{c}</b></div></td><td>{pct(c, total)}</td>")
        if prev is not None:
            a, b = prev.get(name, (0, 0))
            cells += f"<td>{a} &rarr; {b} ({change(a, b)})</td>"
        body.append(f"<tr>{cells}</tr>")
    return (f'<div class="hi-wrap"><table class="hi"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def panel_counts(e, fn):
    p = e["panel"]
    if not p:
        return None
    a = Counter(x for r in p["prev"].values() for x in fn(r))
    b = Counter(x for r in p["now"].values() for x in fn(r))
    return {name: (a.get(name, 0), b.get(name, 0)) for name in set(a) | set(b)}


def role_rows(items, with_closed=False):
    out = []
    for r, when in sorted(items, key=lambda t: (t[0]["company"].lower(), t[0]["title"].lower())):
        loc = "; ".join(r.get("locations") or [r.get("location") or ""]).strip() or "&ndash;"
        pay = parse_pay(r.get("pay"))
        pay_s = f"{k(pay[0])} &ndash; {k(pay[1])}" if pay else ("Listed" if (r.get("pay") or "").strip() else "&ndash;")
        extra = ""
        if with_closed:
            posted = day(r.get("posted"))
            extra = f"<td>{(when - posted).days if posted and posted <= when else '&ndash;'}</td>"
        link = ("" if with_closed else
                f'<td><a class="inline" href="{esc(r["url"])}" rel="nofollow noopener" target="_blank">Posting</a></td>')
        out.append(f"<tr><td>{esc(r['title'])}</td><td>{esc(r['company'])}</td><td>{esc(loc) if loc != '&ndash;' else loc}</td>"
                   f"<td>{pay_s}</td>{extra}{link}</tr>")
    return "\n".join(out)


def page_content(e, history, url):
    label = f"{MONTHS[e['start'].month - 1]} {e['start'].year}"
    n_open, n_co = len(e["open"]), len(e["companies"])
    p = e["panel"]
    partial = e["end"] < month_bounds(e["month"])[1] and e["end"] >= date.today() - timedelta(days=31)
    open_rs = list(e["open"].values())

    lead = [f"On {nice(e['end'])} we counted <strong>{n_open} open speech and voice AI roles at {n_co} companies</strong>."]
    if e["has_flow"]:
        lead.append(f"In {MONTHS[e['start'].month - 1]}, <strong>{len(e['opened'])} new roles opened</strong> and "
                    f"<strong>{len(e['closed'])} closed</strong>.")
    if p:
        lead.append(f"At the {p['companies']} companies we tracked in both months, open roles went from "
                    f"{len(p['prev'])} on {nice(p['prev_date'])} to {len(p['now'])} ({change(len(p['prev']), len(p['now']))}).")
    if e["pay"]:
        lead.append(f"The median posted US base midpoint is <strong>{k(statistics.median(mid(x) for x in e['pay']))}</strong>.")
    if e["added_companies"]:
        lead.append(f"This month we started tracking {_and(e['added_companies'])}. Their "
                    f"{len(e['baseline'])} already-open roles are in the totals but not counted as new.")
    if e["first_run"] >= e["start"]:
        lead.append(f"Tracking started on {nice(e['first_run'])}, so this first edition covers part of the month, "
                    f"and roles already open that day aren't counted as new.")

    sec = Counter(r["section"] for r in open_rs).most_common()
    typ = Counter(group_of(r["title"]) or "Other" for r in open_rs).most_common()
    lvl = Counter(level_of(r["title"]) for r in open_rs).most_common()
    reg = Counter(g for r in open_rs for g in regions_of(r))
    reg = [(g, reg[g]) for g in REGIONS if reg.get(g)]
    cos = Counter(r["company"] for r in open_rs).most_common(12)
    new_cos = Counter(r["company"] for r, _ in e["opened"].values()).most_common(8)

    pay_rows = []
    for name, _ in GROUPS:
        g = [x for r in open_rs if group_of(r["title"]) == name for x in [parse_pay(r.get("pay"))] if x]
        if g:
            pay_rows.append(f"<tr><td>{esc(name)}</td><td>{len(g)}</td><td><strong>{k(statistics.median(x[0] for x in g))} &ndash; "
                            f"{k(statistics.median(x[1] for x in g))}</strong></td></tr>")
    eu_l, eu_n = e["pay_listed_eu"]
    us_l, us_n = e["pay_listed_us"]

    def edition_cell(h):
        name = f"{MONTHS[int(h['month'][5:]) - 1]} {h['month'][:4]}"
        page = REPO / "blog" / f"speech-ai-hiring-index-{h['month']}.html"
        if h["month"] != e["month"] and page.exists():
            return f'<a class="inline" href="/blog/speech-ai-hiring-index-{h["month"]}">{name}</a>'
        return name

    hist_rows = "\n".join(
        f"<tr><td>{edition_cell(h)}</td>"
        f"<td>{h['data_through']}</td><td>{h['open_roles']}</td><td>{h['companies']}</td>"
        f"<td>{h['new_roles'] if len(h['fetch_runs']) > 1 or h is not history[0] else '&ndash;'}</td>"
        f"<td>{h['closed_roles'] if len(h['fetch_runs']) > 1 or h is not history[0] else '&ndash;'}</td>"
        f"<td>{pct(h['remote_share'] * 100, 100) if h['remote_share'] is not None else '&ndash;'}</td>"
        f"<td>{k(h['median_usd_midpoint']) if h['median_usd_midpoint'] else '&ndash;'}</td></tr>"
        for h in history)

    blocks = [f"""
            <div class="article-category">Hiring Index</div>
            <h1>Speech AI Hiring Index: {label}</h1>
            <p class="hi-updated">Data through {nice(e['end'])}{' (month in progress)' if partial else ''}, from
            {len(e['runs'])} weekly snapshots of the career pages of the speech and voice AI companies we track.</p>
            <p class="lead">{' '.join(lead)}</p>

            <div class="hi-stats">
                <div><b>{n_open}</b><span>open roles</span></div>
                <div><b>{n_co}</b><span>companies hiring</span></div>
                <div><b>{len(e['opened']) if e['has_flow'] else '&ndash;'}</b><span>new this month</span></div>
                <div><b>{len(e['closed']) if e['has_flow'] else '&ndash;'}</b><span>closed this month</span></div>
                <div><b>{pct(e['remote'], n_open)}</b><span>open to remote</span></div>
                <div><b>{k(statistics.median(mid(x) for x in e['pay'])) if e['pay'] else '&ndash;'}</b><span>median US base midpoint</span></div>
            </div>

            <h2>Who's hiring the most</h2>
            <p>Open roles on {nice(e['end'])}. {_and(e['searched'])} are searched by keyword, so only their
            speech, voice and audio roles are counted; speech-native companies count every technical role.</p>
            {bar_table(cos, n_open, label="Company")}"""]
    if new_cos:
        blocks.append(f"""
            <h3>Most new roles in {MONTHS[e['start'].month - 1]}</h3>
            <p>{'; '.join(f'{esc(c)} {n}' for c, n in new_cos)}.</p>""")
    blocks.append(f"""
            <h2>Hiring by specialty</h2>
            {bar_table(sec, n_open, panel_counts(e, lambda r: [r['section']]), label="Specialty")}

            <h2>Hiring by role type</h2>
            {bar_table(typ, n_open, panel_counts(e, lambda r: [group_of(r['title']) or 'Other']), label="Role type")}

            <h2>Hiring by seniority</h2>
            <p>From job titles. "Other" is mostly titles with no level in them, such as "Machine Learning Engineer".</p>
            {bar_table(lvl, n_open, panel_counts(e, lambda r: [level_of(r['title'])]), label="Level")}

            <h2>Where the roles are</h2>
            <p>A role posted in several regions counts in each, so shares add up to more than 100%.
            <strong>{pct(e['remote'], n_open)}</strong> of open roles say they can be done remotely.</p>
            {bar_table(reg, n_open, panel_counts(e, regions_of), label="Region")}

            <h2>What the roles pay</h2>
            <p>{len(e['pay'])} of {n_open} open roles post an annual US-dollar base range. In the US and Canada,
            {us_l} of {us_n} roles ({pct(us_l, us_n)}) list pay; in Europe and the UK, {eu_l} of {eu_n} ({pct(eu_l, eu_n)}).
            Full tables are on the <a class="inline" href="/speech-ai-salaries">speech AI salaries</a> page.</p>
            <div class="hi-wrap"><table class="hi"><thead><tr><th>Role type</th><th>Roles with pay</th><th>Median posted range</th></tr></thead>
            <tbody>{''.join(pay_rows)}</tbody></table></div>""")
    if e["median_age"] is not None or e["median_lifetime"] is not None:
        bits = []
        if e["median_age"] is not None:
            bits.append(f"The median open role was posted <strong>{round(e['median_age'])} days</strong> before {nice(e['end'])}.")
        if e["median_lifetime"] is not None:
            bits.append(f"The {e['lifetime_n']} roles that closed this month had been up for a median of "
                        f"<strong>{round(e['median_lifetime'])} days</strong>.")
        blocks.append(f"""
            <h2>How long roles stay open</h2>
            <p>{' '.join(bits)} We check every week, so a role can close up to seven days before we see it go.
            The weekly <a class="inline" href="/#newsletter">SpeechTechJobs digest</a> sends new roles the week they appear.</p>""")
    if e["opened"]:
        blocks.append(f"""
            <h2>Every new role in {MONTHS[e['start'].month - 1]}</h2>
            <div class="hi-wrap"><table class="hi"><thead><tr><th>Role</th><th>Company</th><th>Location</th><th>Posted pay</th><th></th></tr></thead>
            <tbody>
{role_rows(e['opened'].values())}
            </tbody></table></div>""")
    if e["closed"]:
        blocks.append(f"""
            <h2>Roles that closed in {MONTHS[e['start'].month - 1]}</h2>
            <div class="hi-wrap"><table class="hi"><thead><tr><th>Role</th><th>Company</th><th>Location</th><th>Posted pay</th><th>Days up</th></tr></thead>
            <tbody>
{role_rows(e['closed'].values(), with_closed=True)}
            </tbody></table></div>""")
    blocks.append(f"""
            <h2>Index history</h2>
            <div class="hi-wrap"><table class="hi"><thead><tr><th>Edition</th><th>Data through</th><th>Open roles</th><th>Companies</th>
            <th>New</th><th>Closed</th><th>Remote</th><th>Median US midpoint</th></tr></thead>
            <tbody>
{hist_rows}
            </tbody></table></div>
            <p class="hi-note">Totals rise when we add companies to the tracker, so compare months with the
            "same companies" changes above rather than the raw totals.</p>

            <h2>How the index is built</h2>
            <p>Every week we pull open roles from the career pages of the companies we track: the Greenhouse, Ashby
            and Lever boards of speech-native companies, and keyword searches of {_and(e['searched'])}.
            We record when each role first appears and when it
            disappears. A role is one company and job title; the same role posted in several cities counts once.
            A role counts as new when it appears on a board we were already tracking, and as closed when it is no
            longer on the board. If a board can't be reached that week, its roles are left open rather than counted
            as closed. Pay is the range written in the posting, not an estimate. Microsoft and Qualcomm block
            automated access and aren't included. Companies in this edition: {esc(', '.join(e['companies']))}.</p>
            <p>You can quote these figures with a link to this page. For each week's roles, see the
            <a class="inline" href="/jobs">speech AI jobs board</a> or get the weekly digest below.</p>""")
    return "".join(blocks)


CSS = """
        .article-category { font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: .6px; color: var(--accent); margin-bottom: 6px; }
        .hi-updated, .hi-note { color: var(--muted); font-size: 14px; }
        .hi-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin: 20px 0 8px; }
        .hi-stats div { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 14px; }
        .hi-stats b { display: block; font-size: 26px; }
        .hi-stats span { font-size: 13px; color: var(--muted); }
        .hi-wrap { overflow-x: auto; margin: 12px 0 8px; }
        table.hi { border-collapse: collapse; width: 100%; font-size: 14px; background: #fff; }
        table.hi th, table.hi td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
        table.hi th { font-size: 12px; text-transform: uppercase; letter-spacing: .5px; color: var(--muted); }
        .hi-bar { display: flex; align-items: center; gap: 8px; min-width: 140px; }
        .hi-bar span { display: block; height: 10px; border-radius: 5px; background: var(--accent); }
        h3 { margin-top: 24px; }
    </style>"""


def build_page(e, history, url, published):
    label = f"{MONTHS[e['start'].month - 1]} {e['start'].year}"
    n_open, n_co = len(e["open"]), len(e["companies"])
    title = f"Speech AI Hiring Index {MONTHS[e['start'].month - 1][:3]} {e['start'].year}: {n_open} Open Roles"
    desc = (f"{n_open} open speech and voice AI roles at {n_co} companies on {nice(e['end'])}"
            + (f": {len(e['opened'])} opened and {len(e['closed'])} closed in {MONTHS[e['start'].month - 1]}" if e["has_flow"] else "")
            + ". Hiring by company, specialty, seniority, region and pay.")
    shell = (REPO / "jobs.html").read_text(encoding="utf-8")
    s = re.sub(r"<title>.*?</title>", f"<title>{html.escape(title)}</title>", shell, count=1, flags=re.S)
    for pat, val in ((r'(<meta name="description" content=")[^"]*', desc),
                     (r'(<meta property="og:title" content=")[^"]*', title),
                     (r'(<meta property="og:description" content=")[^"]*', desc),
                     (r'(<meta property="og:url" content=")[^"]*', url),
                     (r'(<link rel="canonical" href=")[^"]*', url)):
        s = re.sub(pat, lambda m, v=val: m.group(1) + html.escape(v), s, count=1)
    s = re.sub(r'\s*<script type="application/ld\+json">.*?</script>', "", s, flags=re.S)
    ld = [{
        "@context": "https://schema.org", "@type": "Article", "headline": f"Speech AI Hiring Index: {label}",
        "description": desc, "datePublished": published, "dateModified": date.today().isoformat(),
        "mainEntityOfPage": url, "author": {"@type": "Organization", "name": "SpeechTechJobs", "url": SITE},
        "publisher": {"@type": "Organization", "name": "SpeechTechJobs", "url": SITE},
    }, {
        "@context": "https://schema.org", "@type": "Dataset", "name": f"Speech AI Hiring Index, {label}",
        "description": ("Monthly counts of open, new and closed speech and voice AI job postings at the companies "
                        "SpeechTechJobs tracks, broken down by company, specialty, role type, seniority, region and "
                        "posted pay. Built from weekly snapshots of company career pages."),
        "url": url, "temporalCoverage": f"{e['runs'][0].isoformat()}/{e['end'].isoformat()}",
        "creator": {"@type": "Organization", "name": "SpeechTechJobs", "url": SITE},
        "isAccessibleForFree": True,
        "variableMeasured": ["open roles", "new roles", "closed roles", "remote share", "posted base pay"],
    }]
    s = s.replace("</head>", "".join(f'    <script type="application/ld+json">{json.dumps(x)}</script>\n' for x in ld)
                  + "</head>", 1)
    s = s.replace("</style>", CSS, 1)
    head_end = s.index("</header>") + len("</header>")
    foot = s.index("<footer>")
    signup = re.search(r'<div class="signup" id="newsletter">.*?</form>\s*</div>', s, re.S).group(0)
    content = (f'\n    <section class="section">\n        <div class="container">{page_content(e, history, url)}\n'
               f'        </div>\n    </section>\n\n    <section class="section">\n        <div class="container">\n'
               f'            {signup}\n        </div>\n    </section>\n\n    ')
    return s[:head_end] + "\n" + content + s[foot:], title, desc


# ---------------------------------------------------------------------------
# Carousel + email
# ---------------------------------------------------------------------------

def carousel(e, url):
    mname = MONTHS[e["start"].month - 1]
    n_open, n_co = len(e["open"]), len(e["companies"])
    utm = f"{url}?utm_source=linkedin&utm_medium=social&utm_campaign=hiring-index-{e['month']}"
    open_rs = list(e["open"].values())
    cos = Counter(r["company"] for r in open_rs).most_common(6)
    reg = Counter(g for r in open_rs for g in regions_of(r))
    p = e["panel"]
    eu_l, eu_n = e["pay_listed_eu"]
    us_l, us_n = e["pay_listed_us"]
    slides = [
        ("SLIDE 1 (cover)", [f"Headline: Speech AI Hiring Index, {mname} {e['start'].year}",
                             f"Sub: {n_open} open roles at {n_co} companies. Here's what changed.",
                             f"Small: Weekly snapshots of company career pages, through {nice(e['end'])}"]),
    ]
    if e["has_flow"]:
        slides.append(("SLIDE 2", [f"Big number: {len(e['opened'])} opened · {len(e['closed'])} closed",
                                   f"Text: New and closed speech AI roles in {mname}."]
                       + ([f"Small: At the {p['companies']} companies we tracked in both months: "
                           f"{len(p['prev'])} → {len(p['now'])} open roles ({change(len(p['prev']), len(p['now']))})."] if p else [])))
    slides.append(("SLIDE 3 (horizontal bar chart)", ["Headline: Who has the most open roles"]
                   + [f"{c}: {n}" for c, n in cos]
                   + [f"Small: {_and(e['searched'])}: speech, voice and audio roles only."]))
    slides.append(("SLIDE 4", ["Headline: Where the roles are"]
                   + [f"{g}: {reg[g]}" for g in REGIONS if reg.get(g) and g != "Other or unspecified"]
                   + [f"Text: {pct(e['remote'], n_open)} say they can be done remotely."]))
    if e["pay"]:
        slides.append(("SLIDE 5", [f"Big number: {k(statistics.median(mid(x) for x in e['pay']))}",
                                   "Text: Median posted US base midpoint.",
                                   f"Text: Pay listed in {pct(us_l, us_n)} of US and Canada roles, "
                                   f"but only {pct(eu_l, eu_n)} in Europe and the UK."]))
    if e["median_lifetime"] is not None:
        slides.append(("SLIDE 6", [f"Big number: {round(e['median_lifetime'])} days",
                                   f"Text: How long the {e['lifetime_n']} roles that closed in {mname} had been up.",
                                   "Text: The good ones don't wait for you to find them."]))
    slides.append(("LAST SLIDE (CTA)", ["Headline: Get the next index, and every week's new roles",
                                        "Text: Free weekly digest at speechtechjobs.com",
                                        "Small: Full index, every role and the method: link in the post"]))
    slide_txt = "\n\n".join(h + "\n" + "\n".join(lines) for h, lines in slides)
    caption = (f"Speech AI Hiring Index, {mname} {e['start'].year}.\n\n"
               f"We snapshot the career pages of {n_co} speech and voice AI companies every week. On {nice(e['end'])} "
               f"they had {n_open} open roles.")
    if e["has_flow"]:
        caption += f" {len(e['opened'])} opened in {mname} and {len(e['closed'])} closed."
    if cos:
        caption += f"\n\nMost open roles: {', '.join(f'{c} ({n})' for c, n in cos[:4])}."
    caption += (f"\n\nFull breakdown by specialty, seniority, region and pay, plus every new role:\n{utm}"
                f"\n\nWant the new roles every week? The free digest is at speechtechjobs.com"
                f"\n\n#SpeechAI #VoiceAI #ASR #TTS #MLjobs")
    return f"""# LinkedIn carousel: Speech AI Hiring Index, {mname} {e['start'].year}

Source: build_hiring_index.py, data/jobs-archive.json through {nice(e['end'])}. Page: {url}

---------------------------------------------------------------------------
PROMPT FOR CLAUDE DESIGN (paste as is)
---------------------------------------------------------------------------

Make a {len(slides)}-slide LinkedIn carousel, portrait 1080×1350, in the same style as my
previous SpeechTechJobs carousels. Put one idea on each slide, with a big number or a
short headline first. Show "speechtechjobs.com" small in the footer of every slide and
"SpeechTechJobs" on the cover. Use the text below word for word.

{slide_txt}

---------------------------------------------------------------------------
LINKEDIN CAPTION
---------------------------------------------------------------------------

{caption}
"""


def email_block(e, url):
    mname = MONTHS[e["start"].month - 1]
    u = f"{url}?utm_source=newsletter&utm_medium=email&utm_campaign=hiring-index-{e['month']}"
    n_open, n_co = len(e["open"]), len(e["companies"])
    open_rs = list(e["open"].values())
    cos = Counter(r["company"] for r in open_rs).most_common(3)
    eu_l, eu_n = e["pay_listed_eu"]
    items = [f"<strong>{n_open} open roles</strong> at {n_co} companies on {nice(e['end'])}."]
    if e["has_flow"]:
        items.append(f"<strong>{len(e['opened'])} opened</strong> and <strong>{len(e['closed'])} closed</strong> in {mname}.")
    if e["panel"]:
        p = e["panel"]
        items.append(f"Same companies as last month: {len(p['prev'])} &rarr; {len(p['now'])} open roles "
                     f"({change(len(p['prev']), len(p['now']))}).")
    items.append(f"Most open roles: {', '.join(f'{esc(c)} ({n})' for c, n in cos)}.")
    if e["pay"]:
        items.append(f"Median posted US base midpoint: <strong>{k(statistics.median(mid(x) for x in e['pay']))}</strong>. "
                     f"In Europe and the UK only {eu_l} of {eu_n} roles list pay.")
    if e["median_lifetime"] is not None:
        items.append(f"Roles that closed had been up a median of {round(e['median_lifetime'])} days.")
    lis = "".join(f'<li style="margin:0 0 6px;">{x}</li>' for x in items)
    return (f'<h2 style="font-size:20px;margin:28px 0 8px;">Speech AI Hiring Index: {mname} {e["start"].year}</h2>\n'
            f'<p style="font-size:15px;color:#555;line-height:1.5;margin:0 0 10px;">Our monthly count of who is hiring '
            f'in speech and voice AI, from weekly snapshots of company career pages.</p>\n'
            f'<ul style="font-size:15px;line-height:1.55;margin:0 0 14px;padding-left:20px;">{lis}</ul>\n'
            f'<p style="font-size:15px;margin:0 0 20px;"><a href="{u}" style="color:#0066ff;font-weight:600;'
            f'text-decoration:none;">See the full index &rarr;</a></p>\n')


# ---------------------------------------------------------------------------
# Site chores
# ---------------------------------------------------------------------------

def update_blog_index(slug, title, excerpt, e):
    path = REPO / "blog" / "index.html"
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    label = f"{MONTHS[e['start'].month - 1]} {e['start'].year}"
    card = nl.join([
        f'                <a href="/blog/{slug}" class="article-card">',
        '                    <div class="article-category">Hiring Index</div>',
        f'                    <h2 class="article-title">{html.escape(title)}</h2>',
        '                    <p class="article-excerpt">',
        f'                        {html.escape(excerpt)}',
        '                    </p>',
        '                    <div class="article-meta">',
        f'                        <span>{label}</span>',
        '                        <span>•</span>',
        f'                        <span>{len(e["open"])} open roles</span>',
        '                    </div>',
        '                </a>'])
    existing = re.compile(rf'[ \t]*<a href="/blog/{re.escape(slug)}" class="article-card">.*?</a>', re.S)
    if existing.search(raw):
        raw = existing.sub(lambda m: card, raw, count=1)
    else:
        grid = '<div class="articles-grid">'
        i = raw.index(grid) + len(grid)
        raw = raw[:i] + nl + card + raw[i:]
    path.write_bytes(raw.encode("utf-8"))


def update_sitemap(url):
    path = REPO / "sitemap.xml"
    s = path.read_text(encoding="utf-8")
    today = date.today().isoformat()
    line = f"  <url><loc>{url}</loc><lastmod>{today}</lastmod><changefreq>monthly</changefreq><priority>0.7</priority></url>"
    rx = re.compile(rf"  <url><loc>{re.escape(url)}</loc>.*?</url>")
    s = rx.sub(line, s) if rx.search(s) else s.replace("</urlset>", line + "\n</urlset>", 1)
    path.write_text(s, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--month", help="YYYY-MM (default: this month, or last month on the 1st-10th)")
    ap.add_argument("--no-site", action="store_true", help="don't touch blog/index.html or sitemap.xml")
    a = ap.parse_args()
    today = date.today()
    if a.month:
        ym = a.month
    elif today.day <= 10:
        prev = today.replace(day=1) - timedelta(days=1)
        ym = f"{prev.year}-{prev.month:02d}"
    else:
        ym = f"{today.year}-{today.month:02d}"
    if not re.fullmatch(r"\d{4}-\d{2}", ym):
        raise SystemExit("--month must look like 2026-12")

    arc = Archive(list(json.loads(ARCHIVE.read_text(encoding="utf-8")).values()))
    e = edition(arc, ym)
    if not e:
        raise SystemExit(f"No fetch runs in {ym}. Archive runs: {', '.join(r.isoformat() for r in arc.runs)}")

    history = []
    for m in sorted({f"{r.year}-{r.month:02d}" for r in arc.runs}):
        if m > ym:
            break
        history.append(summary(edition(arc, m)))

    slug = f"speech-ai-hiring-index-{ym}"
    url = f"{SITE}/blog/{slug}"
    rec_path = REPO / "data" / "hiring-index" / f"{ym}.json"
    published = today.isoformat()
    if rec_path.exists():
        published = json.loads(rec_path.read_text(encoding="utf-8")).get("published", published)

    page, title, desc = build_page(e, history, url, published)
    (REPO / "blog" / f"{slug}.html").write_text(page, encoding="utf-8")
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    rec = dict(summary(e), published=published, built=today.isoformat(), url=url)
    rec_path.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (REPO / "data" / "email" / f"{ym}-hiring-index-carousel.md").write_text(carousel(e, url), encoding="utf-8")
    (REPO / "data" / "email" / f"{ym}-hiring-index-email.html").write_text(email_block(e, url), encoding="utf-8")
    if not a.no_site:
        update_blog_index(slug, f"Speech AI Hiring Index: {MONTHS[e['start'].month - 1]} {e['start'].year}", desc, e)
        update_sitemap(url)

    print(f"{slug}: {len(e['open'])} open roles, {len(e['companies'])} companies, "
          f"{len(e['opened'])} new, {len(e['closed'])} closed, data through {e['end']}")
    if e["panel"]:
        p = e["panel"]
        print(f"  same {p['companies']} companies: {len(p['prev'])} -> {len(p['now'])} since {p['prev_date']}")
    if e["added_companies"]:
        print(f"  newly tracked this month (not counted as new): {', '.join(e['added_companies'])} ({len(e['baseline'])} roles)")
    print("Next: python gen_feed.py, then commit, push, and python indexnow.py " + url)


if __name__ == "__main__":
    main()
