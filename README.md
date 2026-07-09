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
config/                 Editable settings: company profile, MOF codes, notifications
knowledge/              Company knowledge base: real supporting documents
  past_projects/        (CIDB/ISO certs, financials, staff CVs, client refs -
  company_profile/       not committed to Git; only each README.md is)
  portfolio/
  certificates/iso/
  certificates/cidb/
  financial/
  staff/
  equipment/
  clients/
src/fais_agent/
  profile/              Loads company profile & MOF codes
  monitor/              Checks tender website(s) for new postings
  downloader/           Downloads public tender documents
  matcher/              Matches tenders against MOF codes
  scorer/               Scores matched opportunities
  reporter/             Generates the daily report
  manual_review/        Manual Review AI assistant (dossiers + PDF analysis)
  knowledge/            Scans knowledge/ to check what documents we have on file
  notifier/             Telegram Notification Assistant
  awards/               Award result data (read-only stub - see "Award Intelligence" below)
data/
  raw/                  Downloaded tender documents (not committed to Git)
  processed/            Working/derived data (not committed to Git)
  awards/awards.json    Award results, IF the Award Result Agent has populated it (not committed to Git)
reports/                Generated daily reports (not committed to Git)
logs/                   Daily run logs, e.g. daily_run.log (not committed to Git)
uploads/                Drop manually downloaded tender documents here, sorted
  <Agency Name>/          by agency - auto-processed on the next daily run
scripts/                setup_scheduled_task.ps1 - registers the 9am scheduled task
run_daily.py            One-command entry point: runs the full daily pipeline + logs it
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
   credentials for the daily report, or Telegram bot credentials - see
   "Telegram notifications" below) once that phase is set up. `.env` is
   gitignored, so secrets never get committed.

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

**Negative-keyword veto** (`src/fais_agent/matcher/relevance.py`) - added after a
real production false positive: the generic keyword "tent" matched as a
naive substring inside the Malay word "ketenteraman" (public order/
security), pulling a completely unrelated tender into the report. The
keyword-match path (step 2 above) now rejects a tender outright - `score`
forced to 0, `reason` explains why - if its title/agency contains a
negative keyword (pakaian, uniform, jahit, keselamatan, pembersihan,
mencuci, rumput, sampah, longkang, makanan mentah, bekalan makanan,
penyelenggaraan bangunan, repair, maintenance, construction, medical
supply, security service), regardless of any positive keyword hit. An
exact MOF code match (step 1) is never affected - it's authoritative.
Matching is word-boundary-aware (`\bkeyword\b`, not a bare substring
check) specifically so this can't repeat the "tent"/"ketenteraman" mistake
with any keyword, positive or negative.

## Relevance tiering for Manual Review (stricter matching)

A separate, coarser classification layered on top of the MOF-code matcher
above, built to fix a real problem: Manual Review previously included
*every* tender needing manual document review regardless of relevance
(Phase 8's original design), which meant uniform, cleaning, and security
tenders with an unrelated Kod Bidang were flooding the Telegram digest.
`matcher.relevance.assess_relevance()` now classifies every such tender
into one of four tiers, and only Tier A or Tier B qualify for a Manual
Review dossier / the Telegram digest at all:

- **Tier A** - exact MOF code match. Authoritative, always included, never
  rejected by a negative keyword (though one is still recorded in the
  reason for transparency).
- **Tier B** - no MOF code, but a strong event-service keyword signal
  (`event_score >= 60`) with no negative keyword. "Strong" deliberately
  requires **more than one** keyword hit - a single generic word (e.g. a
  bare "souvenir" tender with no other event context) only reaches 40, not
  enough on its own to recommend a tender.
- **Tier C** - some event signal, but below the Tier B bar - recorded for
  transparency but does **not** automatically qualify for Manual Review.
- **Tier D** - ignored: a negative keyword was detected, or there's no
  event-service signal at all.

Positive keywords (English + Malay variants of the same concepts): event
management/pengurusan acara, majlis, penganjuran, exhibition/pameran,
booth/reruai, roadshow, carnival/karnival, conference/persidangan,
seminar, audio visual/sistem bunyi, PA system, LED screen, stage/pentas,
backdrop, photography/fotografi, videography/rakaman video,
souvenir/cenderamata, decoration/hiasan, tourism promotion/promosi
pelancongan, launching/pelancaran.

Each dossier's `relevance` field records the tier, `event_score`, which
keywords matched/were detected, and a human-readable `reason` - shown in
both the Telegram Manual Review items ("Why Included: ...") and the
Markdown report's Manual Review section ("**Relevance:**"). Exclusions
aren't shown in the report (that would reintroduce the noise problem this
fixes) but are logged at INFO level with a breakdown of how many were
negative-keyword matches vs. below-threshold.

The same `>= 60 unless exact MOF match` bar also applies to the Telegram
digest's Top 5 Opportunities (matched tenders, not just Manual Review) -
`reporter/service.py`'s `TELEGRAM_MIN_OPPORTUNITY_SCORE`. A weak match
still gets scored and saved to `data/scored_opportunities.json`/the
Markdown report/Excel export as always; it just doesn't get pushed to
Telegram.

## Opportunity scoring engine (Phase 6)

Takes Phase 5's matched tenders and scores each one the way a Government
Tender Consultant / Procurement Director / Senior Event Planner would - not a
keyword search engine. The goal is never "find every tender," it's "identify
only tenders FAIS has a realistic chance of winning and making profit from."
Quality over quantity.

Seven weighted factors feed the 0-100 score:

| Factor | Weight | What it measures |
|---|---|---|
| Exact MOF Match | 30% | Is this an authoritative match against `config/mof_codes.yaml`? MOF codes are the highest-priority signal. |
| Business Capability Match | 25% | Does the tender scope line up with FAIS's actual services in `config/capabilities.yaml`? |
| Tender Scope Understanding | 20% | Procurement-intent reading of the title/agency (reuses Phase 5's relevance engine) - e.g. recognising "Majlis" as an official government event, not just a literal keyword. |
| Agency History | 10% | Known-good/known-bad agency from `config/agency_preferences.yaml`. Neutral (50) until you've recorded a preference. |
| Tender Size | 5% | Estimated value extracted from the title/description text, when stated. |
| Competition Level | 5% | Always neutral (50) today - honestly labelled "not available" since there's no competitor intelligence data source yet. |
| Submission Urgency | 5% | Comfortable closing window scores higher than "closing tomorrow" or "unknown." |

See the docstring in `src/fais_agent/scorer/engine.py` for exactly what each
factor measures. **Exact MOF code matches are floored at 70** even if every
other factor is weak - an authoritative government-confirmed MOF match must
never be scored as low priority just because the tender title is in Malay
and doesn't literally contain an English capability keyword.

- **Tier / star rating**: ★★★★★ Must Bid (>85%) · ★★★★☆ Highly Recommended
  (70-84%) · ★★★☆☆ Worth Reviewing (50-69%) · ★★☆☆☆ Low Priority (30-49%) ·
  ★☆☆☆☆ Ignore (<30%). Every tender gets exactly one tier.
- **Risk level**: `low` only for an authoritative exact MOF code match with a
  comfortable closing window; `high` if closing in under 3 days (or already
  closed); otherwise `medium`.
- **Positive Reasons / Negative Risks**: plain-English bullet lists generated
  per tender (e.g. "Exact MOF code match (221305) - officially confirmed
  scope fit" / "No historical agency win-rate or competitor intelligence
  data available yet").
- **Competitors likely to bid**: honestly reported as not available yet -
  this depends on a Competitor Intelligence Agent that hasn't been built.
- **Agency History**: optional - edit `config/agency_preferences.yaml` to
  mark known-good or known-bad agencies as you learn them. Starts neutral
  for everyone since we have no historical win-rate data yet.
- **Executive Verdict**: every report ends with a decisive "Would I bid?
  YES/NO", why, expected profit opportunity, expected difficulty, and a
  strategic recommendation - framed as what the Business Development
  Director would actually decide, not just a tactical checklist.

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
7 days, across all priority levels), **Manual Review Required** (a full
Manual Review AI dossier - see Phase 8 below - for *every* tender that
couldn't be auto-downloaded, including ones with a weak or zero keyword
match: why it's still worth a human look, predicted MOF code(s) and
capabilities, an estimated confidence %, and exactly what to manually
download, plus the command to run once you've uploaded the real PDF), and
**AI Recommendations** - a plain-English summary answering: what to focus on
today, which tender to submit first, what can be ignored, what management
should do today, and today's single biggest opportunity. This section is
generated from the actual numbers in the report, not a canned template.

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

## Company knowledge base & Proposal Readiness Checker

`knowledge/` holds FAIS's real supporting documents - the evidence a
tender's Requirements Checklist gets checked against to answer "are we
actually ready to bid on this?". It's gitignored except each folder's
`README.md`, since these are often sensitive company documents:

```
knowledge/
  past_projects/          Records/evidence of past project experience
  company_profile/        The formal company profile document (a
                           formatted brochure/PDF - not
                           config/company_profile.yaml's structured data,
                           which is separate and unaffected)
  portfolio/               Marketing/portfolio materials (not currently
                            cross-checked by the readiness checker)
  certificates/
    iso/                    ISO certificate(s)
    cidb/                   CIDB registration certificate(s)
  financial/               Financial statements, bank guarantee capacity docs
  staff/                   Staff CVs/resumes (not currently cross-checked)
  equipment/                Equipment ownership/lists (not currently cross-checked)
  clients/                  Client reference letters (not currently cross-checked)
```

Every folder has its own `README.md` explaining exactly what to put there.
Drop real files in alongside it - filenames don't matter,
`src/fais_agent/knowledge/` just checks whether each folder has *any* real
file in it (ignoring `.gitkeep` and `README.md`).

**The Proposal Readiness Checker** (`manual_review.assess_readiness()`)
cross-references each tender's Requirements Checklist against this
knowledge base, one category at a time:

| Tender requires...   | Checked against              |
| --------------------- | ----------------------------- |
| CIDB                   | `knowledge/certificates/cidb/` |
| ISO                    | `knowledge/certificates/iso/`  |
| Past experience         | `knowledge/past_projects/`     |
| Company profile          | `knowledge/company_profile/`   |
| Bank guarantee/financial  | `knowledge/financial/`        |

For each, a document present → **Ready**; required but nothing on file →
**Missing** (listed as a concrete gap). Presentation and technical
proposal aren't backed by a document category, so a requirement there
becomes a reminder to prepare something fresh, not a "Missing" gap. Also
reports a **readiness percentage** - the share of what *this specific
tender* needs that we're actually ready for (100% if it needs none of the
above, not just because the knowledge base happens to be full).

Nothing here is required for the rest of the pipeline to run - empty
folders just mean the checker honestly reports "Missing" with 0% instead
of crashing or silently guessing.

```powershell
venv\Scripts\python.exe -c "from fais_agent.knowledge import load_knowledge_base; kb = load_knowledge_base(); print(kb.cidb_certificates.files)"
```

## Manual Review AI assistant (Phase 8)

For every tender that needs manual document review, this gives you a
dossier - built from the tender's title/agency text alone, since we don't
have its document yet - and then a much more confident analysis once you've
manually downloaded that document and handed it back to the tool.

**Before you have the document** (`generate_manual_review_dossiers()`), each
dossier includes:

- **Why it needs manual review** (e.g. ePerolehan's download button needs a
  session-based form action we don't automate; MyProcurement listings
  missing a usable link/id).
- **Predicted matching probability** (0-100%) - a rough estimate from
  keyword hits in the title/agency text. Deliberately capped below the
  confidence of a real document match (max 80%) since it's only a guess.
- **Estimated MOF code(s)** that might apply, with which keywords triggered
  the guess.
- **Predicted capabilities** of ours the tender's wording suggests.
- **Exact download instructions** - tailored per source, telling you exactly
  where to go and what to click.
- **Requirements checklist** - keyword-detected against title/agency text
  (refined against the real document once uploaded): estimated **Budget**
  (an "RM ..." amount, if one appears in the text), and Yes/No flags for
  **CIDB registration, ISO certification, Presentation, Company profile,
  Bank guarantee, Past experience,** and **Technical proposal**. A "No"
  means "not detected yet" in the text searched so far, not a confirmed
  absence - titles rarely mention these, so expect mostly "No" until a real
  document is analyzed. Also includes **Winning Probability** - reuses
  Phase 6's own `opportunity_score` (MOF match, capability fit, category
  fit, closing-date urgency, etc.) rather than a second, separate estimate.
- **Readiness (the Proposal Readiness Checker)** - cross-references the
  checklist above against the real documents on file in `knowledge/` (see
  "Company knowledge base & Proposal Readiness Checker" below): for each of
  CIDB, ISO, bank guarantee, past experience, and company profile, turns
  "does the tender need this?" into "are we actually ready for it?" -
  `Ready` if either the tender doesn't need it or we have a matching
  document on file, `Missing` (with a specific gap listed) if it's needed
  and nothing is on file. Also reports a **readiness percentage** - the
  share of what this specific tender needs that we're ready for.
  Presentation and technical proposal aren't backed by a document
  category, so a need there becomes a **reminder** to prepare something
  fresh rather than a "Missing" gap.

Unlike Phase 7's report (which only shows tenders that already scored a
confident match), this covers **every** tender needing manual review, even
ones with a weak or zero keyword match - that's exactly when a human
reviewing ePerolehan by hand benefits most from a probability estimate
instead of silence.

**Once you've manually downloaded a tender's PDF** and saved it anywhere on
your computer, hand it back to the tool and it reads the real text and
re-assesses:

```powershell
venv\Scripts\python.exe -c "from fais_agent.manual_review import analyze_uploaded_pdf; a = analyze_uploaded_pdf(r'C:\path\to\downloaded_tender.pdf', tender_ref='myprocurement:QT123'); print(a.summary)"
```

Finding one of our own registered MOF codes literally printed in the real
document (e.g. "Kod Bidang: 221305") is treated as a near-certain match
(97%) - far more trustworthy than any title-based guess. `tender_ref` is
optional; pass it when you have it (from a dossier) to also attach the
tender's title for readability. If the PDF turns out to be a scanned image
with no real text layer, the tool tells you that plainly instead of
guessing.

Dossiers are saved to `data/processed/manual_review_dossiers.json`; document
analyses are saved individually under `data/processed/document_analyses/`
(both gitignored - generated output).

Run the dossier generator:

```powershell
venv\Scripts\python.exe -c "from fais_agent.manual_review import generate_manual_review_dossiers; generate_manual_review_dossiers()"
```

## Per-tender Manual Review alerts + uploads/ auto-ingestion

The daily digest's Top-5 Manual Review summary is great for a morning
overview, but a strong opportunity shouldn't have to wait for tomorrow's
digest. Every daily run now also sends an **immediate, separate Telegram
alert** for each Manual Review tender scoring 70% or higher (the same
"high priority" threshold used everywhere else in the system) - one message
per tender, e.g.:

```
🎯 FAIS Tender Intelligence

Agency:
Tourism Malaysia

Website:
ePerolehan

Tender:
International Roadshow 2026

AI Match:
93%

Status:
⚠ Manual Download Required

Public Documents:
✓ Notice
✗ RFQ (Login Required)
✗ BOQ (Login Required)

AI Recommendation:
Please log in and download:
1. RFQ
2. BOQ
3. Specification

After downloading, place the files into:
uploads/Tourism Malaysia/

AI will automatically:
✔ Read all documents
✔ Extract requirements
✔ Check MOF
✔ Check CIDB / ISO
✔ Generate proposal checklist
✔ Estimate winning probability
```

The **Public Documents** checklist reflects real, already-established facts
about both portals (from Phase 4's investigation), not a per-tender guess:
the tender's own listing/notice is always public (that's how we found it in
the first place), while neither ePerolehan nor MyProcurement expose the
original RFQ/BOQ/specification documents without a supplier login.

A tender only gets alerted once - once its documents have actually been
analyzed (via `uploads/` below or `analyze_uploaded_pdf()`), it's considered
handled and won't be re-alerted on later runs even if it's still open.

**Drop files into `uploads/<Agency Name>/` and they're processed
automatically** on the next daily run (`generate_daily_report()` /
`run_daily.py`) - no manual command needed:

1. Create a folder under `uploads/` named exactly after the agency (matching
   what the alert message tells you, e.g. `uploads/Tourism Malaysia/`).
2. Drop any number of PDF files into it (RFQ, BQ/BOQ, Specification, T&C,
   etc.) - their text is combined and analyzed together as one document, the
   same MOF/CIDB/ISO check and requirements checklist `analyze_uploaded_pdf()`
   already does for a single file.
3. On the next run, the tender's `DocumentAnalysis` is saved to
   `data/processed/document_analyses/` (same location either workflow uses),
   and the files are moved into `uploads/<Agency Name>/_processed/` so
   they're never reprocessed and you have a record of what was already
   handled.

**If an agency name doesn't clearly match exactly one open Manual Review
tender, nothing is guessed** - the files are left in place and the run's log
explains why:

- No open tender found for that agency (already closed, or misspelled
  folder name) → skipped, files untouched.
- More than one open tender for that agency at once → skipped as ambiguous
  (files untouched); use `analyze_uploaded_pdf(path, tender_ref=...)`
  manually to specify exactly which one.

Run it directly without waiting for the daily schedule:

```powershell
venv\Scripts\python.exe -c "from fais_agent.manual_review.uploads import process_uploads_folder; [print(r.folder_name, r.status, r.detail) for r in process_uploads_folder()]"
```

## Telegram notifications (Phase 8)

After each daily report is generated, `generate_daily_report()` sends a full
daily digest to Telegram (not just counts) - followed by uploads/ processing
and any per-tender Manual Review alerts (see "Per-tender Manual Review
alerts + uploads/ auto-ingestion" above). A failed or unconfigured Telegram
send **never** crashes the report run - it's always a best-effort side
effect, and "always send the latest report after every successful run" is
enforced by generate_daily_report() calling it unconditionally on every run,
not just when something noteworthy happened.

**The digest, section by section:**

- **📅 Date**
- **📊 Summary** - total tenders scanned, total exact MOF matches, total AI
  estimated (keyword) matches, total manual review, total ignored (no MOF
  or keyword relevance at all).
- **⭐ Top 5 Opportunities** - Agency, Tender Title, Source Website, Closing
  Date, Opportunity Score, Matching MOF, AI Recommendation, for the best 5
  matched tenders.
- **⭐ Manual Review** - Agency, Tender Title, Source Website, Estimated
  Match %, Estimated MOF, Estimated Capabilities, Closing Date, Documents
  Likely Required, Recommended Action, ranked by the same AI scoring engine
  as everything else (Phase 6's `opportunity_score`, carried onto each
  dossier). **Every Manual Review tender is included - never capped or
  summarized away.** Once there are more than 5, they split across
  additional Telegram messages instead of being truncated: message 1
  carries Summary + Top 5 Opportunities + Manual Review 1-5, then each
  subsequent message carries the next batch (6-10, 11-15), with anything
  beyond 15 folded into one final "Remaining" message. A day with 5 or
  fewer Manual Review tenders still fits in a single message.
- **🏆 Recent Award Intelligence** - Winner, Award Value, Agency, if any
  award data is on file. **Always empty today** - the Award Result Agent
  (Module 1: searching public sources for award result pages) has not been
  built yet, so `data/awards/awards.json` never exists yet. The report
  section is wired up and ready - it starts working automatically the day
  that module ships, no further report/notifier changes needed.
- **📋 Proposal Readiness** - Ready / Missing / Readiness Percentage for
  each high-priority tender (score ≥ 70%) among the Top 5 Opportunities.
  Estimated from title/agency text the same way a Manual Review dossier's
  readiness is (`manual_review.engine.build_requirements_checklist` +
  `assess_readiness`), computed fresh for every top opportunity even if it
  never needed a Manual Review dossier (e.g. its document already
  auto-downloaded successfully).
- **🧠 AI Executive Advice** - the same "Would I bid?" verdict as the
  Executive Report's Executive Verdict section: **YES/NO**, why, expected
  profit opportunity (from the top opportunity's extracted estimated value,
  honestly "not stated" when the tender text doesn't mention one), expected
  difficulty, and a strategic recommendation. Falls back to the best Manual
  Review lead (with a reminder that its document hasn't been reviewed yet)
  when there's no scored opportunity today, and to a plain "no relevant
  opportunities" when there's nothing at all. Also notes how many tenders
  were already excluded as irrelevant, without listing them.

**Never a local file path.** No message ever contains something like
`C:\Users\...` - that's meaningless (and reveals local machine details) to
anyone reading it in Telegram. Instead, `generate_daily_report()` renders
the full Executive Report to a real **PDF** (`reporter/pdf_export.py`,
using `fpdf2` - pure Python, no system dependencies) and a companion
**Excel workbook** (`reporter/excel_export.py`, using `openpyxl` -
"Opportunities" and "Manual Review" sheets, useful for filtering/sorting
that neither Markdown nor Telegram supports), both saved alongside the
`.md` report as `reports/YYYY-MM-DD-executive-report.pdf`/`.xlsx`, and
sends both as real Telegram document attachments after the digest
messages. A PDF/Excel render failure never blocks the report (or the
other file) - it's logged and that one attachment is just skipped.

**Any individual message that's still too long is split automatically.**
Even one Manual Review batch of 5 can occasionally exceed Telegram's hard
4096-character limit on its own (very long tender titles) - rather than
the send silently failing, `notifier/service.py` splits that specific
message into multiple sequential parts (numbered `(Part X/Y)`) at section
boundaries. This is a length-based safety net layered under the
message-count batching described above, not a replacement for it.

**Setup:**

1. Create a bot by messaging [@BotFather](https://t.me/BotFather) on
   Telegram and running `/newbot`. It gives you a bot token.
2. Send your new bot any message, then open
   `https://api.telegram.org/bot<your-token>/getUpdates` in a browser to find
   your numeric chat ID in the JSON response (`message.chat.id`).
3. Copy `.env.example` to `.env` (if you haven't already) and fill in:
   ```
   TELEGRAM_BOT_TOKEN=<your bot token>
   TELEGRAM_CHAT_ID=<your chat id>
   ```
4. **Verify it actually works before relying on it** - run the setup wizard:
   ```powershell
   venv\Scripts\python.exe run_test_telegram.py
   ```
   It checks, in order: the bot token is present in `.env`, the chat ID is
   present, Telegram accepts the bot token (`getMe`), Telegram accepts the
   chat ID (`getChat`), then sends a real test message so you can see it
   land in your Telegram chat. It stops at the first failure and explains
   exactly why (e.g. "Unauthorized" = wrong bot token; "chat not found" =
   you haven't messaged the bot yet, or the chat ID is wrong) - see the
   troubleshooting reasons it can report in `src/fais_agent/notifier/wizard.py`.
   Exits with code `0` only once every step passes.
5. Once the wizard passes, edit `config/notifications.yaml` and set
   `telegram.enabled: true`. Both this flag AND the two `.env` values must
   be set - otherwise nothing sends (this is deliberate: a fresh checkout
   should never message anyone by accident). This project does not yet
   schedule the daily report automatically (no 9am cron/task) - that's a
   separate future step, run manually until then.

**How it behaves:**

- Disabled in config, or missing `.env` values → silently skipped, reported
  internally as "not sent" (see `NotificationResult.reason`), no error raised.
- Telegram API unreachable, rate-limited, or rejects the request → the error
  is caught and reported the same way; the daily report itself still gets
  written successfully.
- No secrets are ever hardcoded - `config/notifications.yaml` only holds the
  on/off switch; the bot token and chat ID only ever come from `.env`
  (gitignored) or a real environment variable, which takes priority over
  `.env` if both are set.

Send a one-off test notification without running the whole pipeline:

```powershell
venv\Scripts\python.exe -c "
from datetime import date
from fais_agent.notifier import send_daily_report_notification
results = send_daily_report_notification(
    report_date=date.today(), total_scanned=10, matched_count=2,
    exact_match_count=1, ai_estimated_match_count=1, ignored_count=7,
    high_priority_count=1, manual_review_dossiers=[], top_scores=[],
    top_readiness=[], recent_awards=[],
)
for r in results: print(r.sent, r.reason)
"
```

This is sent automatically as part of `generate_daily_report()` - see
"Automating the daily run" below for how the whole pipeline (including this
notification) is scheduled to run every morning without you starting it by
hand.

## Automating the daily run (Phase 9: Scheduling)

Everything above (monitor tenders, download/record documents, match MOF
codes, score opportunities, generate the executive report, send the
Telegram notification) already happens inside one function call:
`generate_daily_report()`. This phase wraps that in one command you can run
by hand or schedule to run automatically every day at 9:00 AM, reliably
enough that a real production task can depend on it:

1. **Runs daily at 9:00 AM.**
2. **Runs whether you're logged in or not** - no session, no unlocked
   screen, needed.
3. **Wakes the computer if it's asleep** - a sleeping laptop still gets its
   9am run.
4. **Retries automatically 5 minutes after a failed run**, up to 3 times.
5. **Keeps execution logs** - every run, manual or scheduled, is appended
   to `logs\daily_run.log`.
6. **Sends a Telegram notice if today's scheduled task failed.**
7. **Sends a Telegram notice when today's scheduled task completed
   successfully.**

### Run it manually

From the project root:

```powershell
venv\Scripts\python.exe run_daily.py
```

This runs the full pipeline once and prints progress to the console. It
exits with code `0` on success, `1` if something in the pipeline failed
unexpectedly (a Telegram problem never counts as a pipeline failure - see
"If Telegram fails" below). Either way, it ends by sending its own short
Telegram SUCCESS/FAILED notice (see "Task status notifications" below) -
this happens on a manual run too, not just a scheduled one.

### Schedule it for 9:00 AM every day (Windows Task Scheduler)

**Option A - the setup script (recommended):**

```powershell
.\scripts\setup_scheduled_task.ps1
```

This registers a Windows Task Scheduler task named **"FAIS Daily Tender
Report"** that runs `venv\Scripts\python.exe run_daily.py` every day at
9:00 AM, using this project's own folder and virtual environment, with all
of the reliability requirements above baked into the task's settings:

- **Run whether logged in or not**: registered with `LogonType S4U` - this
  runs the task under your own Windows account without ever storing your
  password (S4U/"Service for User" is Task Scheduler's built-in way to do
  this - it's the same mechanism the "Do not store password" checkbox uses
  in the Task Scheduler app). It only works for tasks that don't need
  network credentials of their own, which `run_daily.py` doesn't (Telegram
  auth comes from `.env`, not the Windows login).
- **Wake to run**: `-WakeToRun`, so a sleeping machine wakes up for the
  9am trigger.
- **Retry on failure**: `-RestartInterval 5 minutes -RestartCount 3` - if
  `run_daily.py` exits with a non-zero code (any unhandled pipeline
  error), Task Scheduler automatically retries the whole run 5 minutes
  later, up to 3 times, before giving up for the day.
- **Start when available**: if the machine was off or asleep past 9am,
  the task still runs as soon as it can, rather than skipping the day.

It's safe to re-run any time (e.g. after moving the project folder, or to
pick up a settings change made to the script) - it just re-registers the
task with the current paths and settings.

Useful follow-up commands (also printed by the script):

```powershell
Get-ScheduledTask -TaskName "FAIS Daily Tender Report"        # confirm it exists
Start-ScheduledTask -TaskName "FAIS Daily Tender Report"      # run it right now, as a test
Get-ScheduledTaskInfo -TaskName "FAIS Daily Tender Report"    # see last run time/result
.\scripts\setup_scheduled_task.ps1 -Time "08:30"               # use a different time
.\scripts\setup_scheduled_task.ps1 -Uninstall                  # remove the scheduled task
```

**Option B - step by step, using the Task Scheduler app (if you'd rather
click through it yourself):**

1. Press the Windows key, type **Task Scheduler**, and open it.
2. In the right-hand panel, click **Create Task...** (not "Create Basic
   Task" this time - the basic wizard doesn't expose the "run whether
   logged on or not" or retry options below).
3. **General tab**: name it `FAIS Daily Tender Report`. Select **Run
   whether user is logged on or not**, and tick **Do not store password**
   (this is the no-password S4U logon the setup script also uses).
4. **Triggers tab**: click **New...**, choose **Daily**, set the start
   time to **9:00:00 AM**, click **OK**.
5. **Actions tab**: click **New...**, choose **Start a program**.
   - **Program/script**: browse to and select
     `<project folder>\venv\Scripts\python.exe`
     (for example `C:\Users\Huawei\FAIS-Government-Agent\venv\Scripts\python.exe`)
   - **Add arguments**: `run_daily.py`
   - **Start in**: your project folder, for example
     `C:\Users\Huawei\FAIS-Government-Agent`
     (this step matters - without it, the script won't find its files)
   - Click **OK**.
6. **Conditions tab**: tick **Wake the computer to run this task**.
7. **Settings tab**: tick **If the task fails, restart every:** and set it
   to **5 minutes**, with **Attempt to restart up to:** **3 times**. Also
   tick **Run task as soon as possible after a scheduled start is
   missed**.
8. Click **OK**, then **Finish**.
9. To test it immediately: find the task in the Task Scheduler Library,
   right-click it, and choose **Run**. Then check `logs\daily_run.log`
   (see below) and your Telegram chat (see "Task status notifications"
   below) to confirm it worked.

### Checking the logs

Every run - manual or scheduled - appends to `logs\daily_run.log`, so you
always have a record of what happened even if nobody was watching the
screen at 9am (this file is not committed to Git; it grows locally as the
project runs).

```powershell
Get-Content logs\daily_run.log -Tail 40
```

Each line is timestamped and shows the stage the pipeline was in
(monitoring, matching, scoring, downloading, writing the report, sending
the Telegram notification) so you can see exactly how far a run got and
whether it succeeded.

### Task status notifications (Telegram)

Separately from the daily digest's tender content (Top Opportunities,
Manual Review, etc. - see "Telegram notifications" above), `run_daily.py`
always sends one short Telegram message about the **scheduled task's own
outcome**:

- ✅ **FAIS Daily Task - SUCCESS** - the pipeline ran end-to-end and
  today's report/digest were sent.
- ❌ **FAIS Daily Task - FAILED** - the pipeline hit an unhandled error,
  with the error message and a reminder that Task Scheduler will retry in
  5 minutes.

This exists to cover a gap the content digest can't: if the pipeline
crashes early (e.g. a tender site is unreachable, before any report or
digest is ever built), the digest is never sent at all - without this
separate notice, a totally failed 9am run would be silent. It's sent by
`src/fais_agent/notifier/service.py`'s `send_pipeline_status_notification()`,
gated by the same `config/notifications.yaml` / `.env` Telegram setup as
everything else, and - like every other Telegram send in this project -
a failure to deliver it is caught and logged, never crashes the run.

### If Telegram fails

Sending the Telegram digest/notifications is never allowed to break the
pipeline. A failure (wrong credentials, Telegram unreachable,
rate-limited, etc.) is caught and logged as a warning - it can **never**
stop the executive report from being generated and saved. Check the log
for a line like `Telegram notification not sent: ...` to see why, without
losing that day's report. Note this is different from the task status
notification above: if Telegram itself is down, you won't get a "FAILED"
message either (there's nothing to deliver it with) - `logs\daily_run.log`
is always the ultimate source of truth for what happened.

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
- [x] Manual Review AI assistant
- [x] Telegram notification assistant
- [x] Telegram setup wizard (`run_test_telegram.py`) - verify before scheduling
- [x] Tender Requirements Checklist (Manual Review AI dossier)
- [x] Company knowledge base + Proposal Readiness Checker (knowledge/, with readiness %)
- [x] Scheduling/automation (`run_daily.py`, `scripts/setup_scheduled_task.ps1`, `logs/daily_run.log`) - runs the full pipeline automatically every day at 9:00 AM
- [x] Per-tender Manual Review Telegram alerts (ranked by AI score, top 5 in the digest + immediate alerts for scores ≥ 70%)
- [x] uploads/&lt;Agency&gt;/ auto-ingestion pipeline - drop downloaded tender documents in, processed automatically on the next run
- [x] Full Telegram daily digest (Date, Summary counts, Top 5 Opportunities, ALL Manual Review tenders batched across multiple messages, Award Intelligence, Proposal Readiness, AI Executive Advice) - never a local file path; PDF + Excel sent as real document attachments instead
- [x] Expanded event/exhibition/AV/branding keyword library (`config/tender_keywords.yaml`, 71 keywords across 11 MOF codes)
- [x] Stricter relevance tiering for Manual Review (`matcher/relevance.py`) - negative-keyword veto (word-boundary-aware), Tier A-D classification, only Tier A/B reach Manual Review or the Telegram digest, `reason` field on every dossier
- [x] Government Business Development scoring redesign - 7-factor formula (Exact MOF Match 30%, Business Capability Match 25%, Tender Scope Understanding 20%, Agency History 10%, Tender Size 5%, Competition Level 5%, Submission Urgency 5%), exact-MOF-match score floor, Must Bid/Highly Recommended/Worth Reviewing/Low Priority/Ignore tiers, per-tender Positive Reasons/Negative Risks/Competitors note, and a decisive "Would I bid? YES/NO" Executive Verdict on every report
- [x] Production-grade scheduled task (`scripts/setup_scheduled_task.ps1`) - runs whether logged in or not (S4U logon, no stored password), wakes the computer if asleep, retries automatically 5 minutes after a failed run (up to 3 times), and `run_daily.py` sends a dedicated Telegram SUCCESS/FAILED notice every run (separate from the daily digest's tender content) so a total pipeline crash is never silent
- [ ] Award Result Agent (Module 1) - NOT built yet. `src/fais_agent/awards/` currently only reads `data/awards/awards.json` (empty until this module ships); searching public sources for award result pages, capturing winner/amount/date, and linking back to prior tenders is still to do.
- [ ] Competitor Intelligence Agent (Module 2) - NOT built yet, depends on Module 1's award data.
- [ ] Proposal Draft Agent (Module 3) - NOT built yet.
