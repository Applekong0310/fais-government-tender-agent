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

## Running tests

```powershell
venv\Scripts\python.exe -m pytest -v
```

All tests must pass before any change is considered complete.

## Status

This project is being built phase by phase. Current status:

- [x] Environment setup (Python, Git, virtual environment, folder structure)
- [ ] Company profile & MOF codes module
- [ ] Tender monitoring module
- [ ] Tender document downloader
- [ ] MOF code matching engine
- [ ] Opportunity scoring system
- [ ] Daily report generator
