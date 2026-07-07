# FAIS Government Intelligence Platform

An AI-powered agent that monitors government tender websites, downloads public
tender documents, matches them against our company's MOF codes, scores the
opportunities, and produces a daily morning report.

## What it does

1. **Learns** our company profile and MOF codes (`config/`).
2. **Monitors** government tender website(s) for new postings.
3. **Downloads** public tender documents.
4. **Matches** tenders against our MOF codes.
5. **Scores** each matched opportunity.
6. **Reports** the results every morning.

## Project layout

```
config/                 Editable settings: company profile & MOF codes
src/fais_agent/
  profile/              Loads company profile & MOF codes
  monitor/              Checks tender website(s) for new postings
  downloader/           Downloads public tender documents
  matcher/              Matches tenders against MOF codes
  scorer/               Scores matched opportunities
  reporter/             Generates the daily report
data/
  raw/                  Downloaded tender documents (not committed to Git)
  processed/            Working/derived data (not committed to Git)
reports/                Generated daily reports (not committed to Git)
tests/                  Automated tests, mirroring src/fais_agent/
docs/                   Additional documentation
```

## Setup (Windows / PowerShell)

1. Install Python 3.12 and Git (already done if you're reading this after initial setup).
2. Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and fill in any secret values (e.g. email
   credentials for the daily report) once that phase is set up.

## Editing the company profile

The following files under `config/` are meant to be edited directly as the
business changes - no code changes needed:

- `company_profile.yaml` - company details and MOF certificate validity.
  Some fields are marked `TODO` and should be filled in when available.
- `capabilities.yaml` - list of services the company offers.
- `mof_codes.yaml` - registered MOF codes and their descriptions.
- `tender_keywords.yaml` - starter keywords per MOF code, used later by the
  matching engine. Expand this as you see real tender wording.

After editing any of these, run the test suite (`pytest`) to make sure the
files are still structured correctly.

## Tender monitoring (Phase 3)

`config/tender_sources.yaml` lists the government tender websites being
watched. Each source only uses **public, read-only access** - no login, no
bypassing any website restriction, and both sites' `robots.txt` explicitly
allow this kind of automated reading.

Currently configured:

- **ePerolehan Tender Notice** - reads the public "Advertised" tender table
  directly from the page (no login needed).
- **MyProcurement Tender** - reads the same public JSON data the page's own
  JavaScript loads (also gives a MOF field code per tender, useful later for
  matching).

To add a new source later (PETRONAS, TNB, a university, a GLC, etc.), add an
entry to `config/tender_sources.yaml`. If the new site's structure matches an
existing `parser` value, no code changes are needed; otherwise a new parser
module goes under `src/fais_agent/monitor/parsers/`.

Run a manual check from the project root:

```powershell
venv\Scripts\python.exe -c "from fais_agent.monitor import check_all_sources; [print(r.source_name, 'new:', len(r.new_listings)) for r in check_all_sources()]"
```

The first run treats everything currently listed as "new" (since nothing has
been seen before) and records it in `data/processed/seen_tenders/`. Every run
after that only reports genuinely new postings.

## Document downloading (Phase 4)

For every tender listing, the downloader either saves a document or records
exactly why it couldn't - every outcome gets a metadata record under
`data/processed/downloads/<source_id>.json`, and downloaded files go under
`data/raw/<source_id>/`. Rules followed: public documents only, no login, no
bypassing any restriction.

- **MyProcurement** - downloads the public, auto-generated PDF summary of the
  tender's detail page (`document_type: "generated_summary_pdf"`). Important:
  this is a system-generated summary of the same info shown on the public
  page - the *original* tender specification/RFQ documents require a
  logged-in supplier account, which this project deliberately does not do.
- **ePerolehan** - its download button requires simulating a session-based
  form action (not a plain link), which we are **not** forcing yet per
  instructions. Every listing gets a record with
  `document_download_status: "manual_review_needed"`, the notice board URL,
  and enough detail (title/agency/dates) for a human to find it manually.

Re-running the downloader on the same tender does **not** re-download it -
already-successful downloads are skipped unless `force=True` is passed.
Network failures (timeouts, connection errors) are caught and recorded as
`document_download_status: "failed"` with the error message, instead of
crashing the run.

Run it against whatever the monitor currently finds as new:

```powershell
venv\Scripts\python.exe -c "from fais_agent.monitor import check_all_sources; from fais_agent.downloader import process_monitor_results; process_monitor_results(check_all_sources())"
```

## MOF code matching engine (Phase 5)

Compares every currently listed tender (from all enabled sources, not just
new ones) against our registered MOF codes and scores it 0-100:

1. **Exact MOF code match (score 100)** - if the tender reports its own MOF
   code(s) (MyProcurement's "Kod Bidang" - sometimes several codes at once,
   e.g. `"010302, 010601, 221401"`), we check each one against our registered
   codes. This is authoritative: no keyword fallback is used when a code is
   present, whether it matches or not.
2. **Keyword match (score 40-85)** - if the tender has no MOF code at all
   (e.g. ePerolehan's list view), we search its title/agency for keywords
   tied to our MOF codes (`config/tender_keywords.yaml`, built from our
   capabilities in Phase 2). More matching keywords score higher, but a
   keyword guess never scores as high as an official code match.
3. **No match (score 0)** - neither of the above found anything relevant.

Every result includes a `reason` explaining exactly why it matched (or
didn't). Only tenders scoring above 0 are saved to `data/matched_tenders.json`
(gitignored - it's generated output, regenerated on every run); the function
itself returns every tender evaluated, including the zero-score ones, so
nothing is silently dropped from view.

Run it:

```powershell
venv\Scripts\python.exe -c "from fais_agent.matcher import match_all_current_tenders; match_all_current_tenders()"
```

## Opportunity scoring engine (Phase 6)

Takes Phase 5's matched tenders and produces a full opportunity assessment
for each: a 0-100 score, a star rating, a risk level, a recommended action,
and a plain-English explanation. Seven weighted factors feed the score -
MOF match (35%), capability match (15%), title relevance (10%), category fit
(10%), keyword breadth (10%), agency signal (10%), and closing-date urgency
(10%). See the docstring in `src/fais_agent/scorer/engine.py` for exactly
what each factor measures and why it's weighted that way.

- **Star rating**: ★★★★★ (score ≥ 85) down to ★☆☆☆☆ (score < 25).
- **Risk level**: `low` only for an authoritative exact MOF code match with a
  comfortable closing window; `high` if closing in under 3 days (or already
  closed); otherwise `medium`.
- **recommended_action**: a plain instruction (e.g. "Strongly recommended -
  prepare and submit a bid as soon as possible.") with urgency/risk call-outs
  appended when relevant.
- **Agency signal**: optional - edit `config/agency_preferences.yaml` to mark
  known-good or known-bad agencies as you learn them. Starts neutral for
  everyone since we have no historical data yet.

Results are saved to `data/scored_opportunities.json`, sorted best-first
(gitignored - regenerated on every run).

Run it:

```powershell
venv\Scripts\python.exe -c "from fais_agent.scorer import score_all_current_opportunities; score_all_current_opportunities()"
```

**Note on coverage:** this reuses Phase 5/3's fetch, which only checks
MyProcurement's most recently advertised ~60 tenders per run
(`max_pages: 3` x `items_per_page: 20` in `config/tender_sources.yaml`) -
enough to catch new postings daily, but a currently-open tender that was
advertised further back won't appear until you increase `max_pages`. That's
a request-volume/politeness tradeoff, not a bug - worth revisiting if you
want full-catalog coverage rather than "what's new lately."

## Executive daily report (Phase 7)

Runs the full pipeline fresh every time - fetch (Phase 3), match (Phase 5),
score (Phase 6), attempt document downloads/flag manual review (Phase 4) -
then writes one Markdown report meant for a business owner, not a
programmer: plain language, every number explained, no jargon.

Sections, in order: **Executive Summary** (headline counts), **Top
Opportunities** (full detail on every high-priority tender - agency, title,
closing date, score, star rating, matching MOF code(s), why it matched, risk
level, recommended action), **Medium Opportunities** and **Low
Opportunities** (compact tables), **Closing Soon** (anything closing within
7 days, across all priority levels), **Manual Review Required** (documents
that couldn't be auto-downloaded), and **AI Recommendations** - a plain-
English summary answering: what to focus on today, which tender to submit
first, what can be ignored, and what management should do today. This
section is generated from the actual numbers in the report, not a canned
template.

"High/medium/low priority" reuses Phase 6's own star-rating thresholds (4-5
stars = high, 3 stars = medium, 1-2 stars = low), so the tiers here always
match the star rating shown next to each tender.

Saved to `reports/YYYY-MM-DD-executive-report.md` (gitignored except
`.gitkeep` - each day's report is a fresh, disposable snapshot; commit
specific ones yourself if you want to keep a permanent record).

Run it:

```powershell
venv\Scripts\python.exe -c "from fais_agent.reporter import generate_daily_report; print(generate_daily_report())"
```

## Running tests

```powershell
venv\Scripts\python.exe -m pytest -v
```

All tests must pass before any change is considered complete. A few tests
(`tests/monitor/test_live_sources.py`, `tests/downloader/test_live_downloads.py`)
hit the real websites and are skipped by default - run them manually now and
then with `$env:RUN_LIVE_TESTS = "1"` to confirm the live sites still match
what our code expects (site redesigns can silently break scraping/downloads).

## Status

This project is being built phase by phase. Current status:

- [x] Environment setup (Python, Git, virtual environment, folder structure)
- [x] Company profile & MOF codes module
- [x] Tender monitoring module (ePerolehan + MyProcurement)
- [x] Tender document downloader
- [x] MOF code matching engine
- [x] Opportunity scoring system
- [x] Daily report generator
