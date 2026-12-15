# SpeechTechJobs — Content Plan

_Last updated: 2026-12-14. Replaces the August 2026 plan._

## What changed, and why

The August plan bet on weekly SEO guides turning organic traffic into newsletter
signups. Three months of data say otherwise:

- **Job listings convert; guides don't.** Through November, all 7 GA4 `sign_up` events
  came from pages that list jobs: /jobs 3, /voice-biometrics-jobs 2,
  /embedded-voice-ai-jobs 1, and one digest. Pages that list jobs convert about 5% of
  users. Guides converted 0 of ~300, and most guide traffic was bots (about 4s average
  engagement).
- **The starter-kit offer on six guides (shipped 11-02) produced 0 signups.**
- **Europe is the audience.** About half of the LinkedIn followers with a known
  location are in the UK or Europe. The Europe carousel (11/26) is still the best post:
  187 impressions and 96 clicks.
- **The weekly digest is the engine.** It is the newsletter, the fresh-content signal
  and the LinkedIn post, and `fetch_jobs.py` now automates most of the sourcing.
- **Guides still matter for search entry.** `speech-tech-conferences-2026` is the best
  entry page (575 impressions, pos 6.5), and the salary and interview guides rank. But
  18 of them are stamped "2026", and from January that stamp works against them.

The list is 12 subscribers (2026-12-14) and a buyer will judge it on size. So the rule
for new content is: **build pages that list live jobs and sit next to a signup form,**
and keep the guides that already rank current.

## Priorities, in order

### 1. Move the 2026 pages to 2027 (December 2026, before searches turn over)

URL policy:

- **Event pages get a new 2027 URL.** A conference year is a different event. Keep the
  2026 page (it still ranks for 2026 queries), add a banner that points to the 2027
  page, and link them both ways.
- **Evergreen guides keep their URL and are updated in place.** Google is slow to index
  new URLs here (15 of 49 not indexed in October), so a new URL would throw away
  indexing the page already has. Change the title, H1, meta description, og tags and
  schema `dateModified` to 2027, and every "this year" reference in the body. Add an
  "Updated December 2026" line. Never change historical facts ("ASRU 2025 was in
  Honolulu", "Whisper was released in 2022").
- **Pay and company figures are refreshed from live postings**
  (`data/jobs-archive.json`, /speech-ai-salaries), not carried over.

| Page | Type | Action |
|---|---|---|
| `speech-tech-conferences-2026` | Event | New `/blog/speech-tech-conferences-2027`; 2026 page gets a banner |
| `speech-recognition-engineer-salary-2026` | Evergreen, data | 2027 title; pay refreshed from live postings |
| `whisper-ai-jobs-salary-guide-2026` | Evergreen, data | 2027 title; pay refreshed from live postings |
| `top-companies-hiring-asr-engineers-2026` | Evergreen, data | 2027 title; company list refreshed from the archive |
| `top-speech-analytics-companies-hiring-2026` | Evergreen, data | 2027 title; check claims against live boards |
| `speech-recognition-interview-questions-2026` | Evergreen | 2027 title and year references |
| `speech-analytics-interview-questions-2026` | Evergreen | 2027 title and year references |
| `how-to-break-into-speech-tech-2026` | Evergreen | 2027 title and year references |
| `remote-speech-recognition-jobs-2026` | Evergreen | 2027 title and year references |
| `how-to-hire-a-whisper-engineer-2026` | Evergreen | 2027 title and year references |
| `is-kaldi-still-used-2026`, `what-is-kaldi-complete-guide-2026`, `kaldi-vs-whisper-vs-wav2vec-2026` | Evergreen | 2027 title and year references |
| `speaker-diarization-guide-career-2026`, `gong-vs-chorus-engineer-comparison-2026` | Evergreen | 2027 title and year references |
| `asr-benchmarks-2026` | Data snapshot | **Leave as 2026** until there are real new benchmark numbers |
| `asru-2026` | Event | Rewritten for the merger: from 2027 ASRU and SLT are replaced by **ASLI** (see priority 3) |
| `interspeech-2026`, `icassp-2027` | Event | Leave. They stay correct for their year; the 2027 tracker links to them |
| Root job and hire pages (`asr-research-jobs`, `whisper-jobs`, `hire-*`, `salary-estimator` and the rest) | Evergreen | 2027 titles and year references; URLs are unchanged |

### 2. New pages that list live jobs

Built by `build_jobs.py` from `data/jobs-archive.json` (open roles only) plus the two
latest digests, rebuilt every week with the digest, each with a signup form beside
the listings.

| Page | Why |
|---|---|
| `/speech-ai-jobs-europe`: speech AI jobs in Europe and the UK | Half the audience; ~30 open roles at any time; the Europe carousel was the best post |
| `/speech-ai-internships`: speech AI internships and entry-level roles | Students follow the page; NVIDIA, Motorola, Apple and Speechmatics post them each autumn and winter |

Once both have been live 4 weeks, compare their `sign_up` events with /jobs. If
they convert, the next candidates are the same pattern for **remote** roles
(retiring the `remote-speech-recognition-jobs` guide into a live page) and for
**TTS / voice generation**.

### 3. Conference pages for 2027

- `/blog/speech-tech-conferences-2027`: the living deadline tracker (see priority 1).
- `/blog/interspeech-2027`: São Paulo, Aug 29 – Sep 2, 2027; paper deadline **Feb 9,
  2027**, earlier than 2026's Feb 25. Searches start in January.
- Later: an **ASLI 2027** page. The IEEE merged ASRU and SLT into ASLI (IEEE
  International Conference on Audio, Speech, and Language Intelligence). The first one
  is in Singapore, Nov 29 – Dec 4, 2027, with papers due Apr 21, 2027. There is no
  ASRU 2027. `asru-2026` ranks pos 3 for "asru 2026" and now explains the merger, so
  it should also pick up "asru 2027" searches. Write the ASLI page once the call for
  papers gives topics and the paper format, likely in February.

Only use dates from the official site or the society's announcement. Write "not
announced" rather than guessing.

### 4. Old guide backlog (only between the above)

Each still needs a reason to exist beyond search impressions, ideally a live-jobs
block that converts. In order:

1. Voice AI / TTS engineer salary, built from /speech-ai-salaries data rather than
   written from scratch.
2. TTS / voice synthesis interview questions.
3. Next-gen Kaldi (k2, icefall, sherpa), Kaldi troubleshooting.
4. Hire-Whisper funnel posts (contractor rates, self-hosted vs API costs). These have
   buyer intent but 0% CTR so far.

## The weekly rhythm

| Day | Work |
|---|---|
| Mon night | Digest: `fetch_jobs.py --days 8`, the Workday curl check, write, build, hand over email and LinkedIn copy |
| Tue | Send (6am PT email, ~12:15am PT LinkedIn) |
| One slot a week | The next item from the priority list above |
| Monthly | Review: Brevo list size, GA4 `sign_up` by page, GSC impressions for the 2027 pages |

The digest runbook (sourcing, selection, splicing, checks) lives in Claude's project
memory. The key commands: `python fetch_jobs.py --days 8`, then `gen_feed.py`,
`build_jobs.py`, `build_salaries.py`, `make_email.py YYYY-MM-DD`, and after deploy
`indexnow.py <url>`.

## Publishing checklist (any new or updated page)

- [ ] Title: the query near the front, under 60 characters, ending `| SpeechTechJobs`
- [ ] Meta description ~150 characters; og:title and og:description match
- [ ] Canonical tag `https://speechtechjobs.com/<path>` without `.html`
- [ ] One `<h1>`; `<h2>`s are the sub-questions people search for
- [ ] Answer the core query in the first ~100 words
- [ ] A live-jobs block (an STJ marker filled by `build_jobs.py`) and a signup form
      near it
- [ ] Links to: its specialty jobs page, the newsletter, and one sibling page
- [ ] `sitemap.xml` entry with an updated `lastmod`
- [ ] New blog posts: a card in `blog/index.html` (CRLF line endings), then `gen_feed.py`
- [ ] After deploy: `python indexnow.py <url>`

## Measurement

- **The number that matters:** Brevo subscribers (12 on 2026-12-14). It unlocks
  sponsorships and drives the sale price.
- GA4 `sign_up` events by page and `placement`, judged on engaged sessions because
  bots inflate the raw totals.
- GSC: impressions and position for the 2027 pages, and how many are indexed.

## Monetization triggers

Act when the metric is hit, not before:

| Trigger | Action |
|---|---|
| ~500 subscribers, steady open rate | Soft-pitch one sponsor slot to a tracked company's devrel or recruiting team (free or a trial) |
| ~1,000 subscribers | Sell one paid sponsor slot per issue, starting at ~$150–250 |
| First unprompted employer form submissions | Formalize the placement-fee terms on `/hire-talent` |
| 3+ guides in the top 10 and traffic rising 3 months running | Add cheap paid job postings ($99) for tracked companies, as proof of revenue for a sale |
