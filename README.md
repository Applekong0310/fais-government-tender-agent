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

## Running tests

```powershell
venv\Scripts\python.exe -m pytest -v
```

All tests must pass before any change is considered complete. A couple of
tests under `tests/monitor/test_live_sources.py` hit the real websites and
are skipped by default - run them manually now and then with
`$env:RUN_LIVE_TESTS = "1"` to confirm the live sites still match what our
parsers expect (site redesigns can silently break scraping).

## Status

This project is being built phase by phase. Current status:

- [x] Environment setup (Python, Git, virtual environment, folder structure)
- [x] Company profile & MOF codes module
- [x] Tender monitoring module (ePerolehan + MyProcurement)
- [ ] Tender document downloader
- [ ] MOF code matching engine
- [ ] Opportunity scoring system
- [ ] Daily report generator
