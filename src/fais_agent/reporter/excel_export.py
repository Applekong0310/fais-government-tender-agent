"""Renders a simple Excel workbook of the day's opportunities and Manual
Review tenders, as a companion to the PDF Executive Report - useful for
filtering/sorting in a spreadsheet, which neither the Markdown report nor
the Telegram digest supports.

Kept deliberately simple (openpyxl, no styling beyond bold headers and
auto-sized columns) - a working, honest spreadsheet export, not a design
deliverable.
"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet

_BOLD = Font(bold=True)

from ..manual_review.models import ManualReviewDossier
from ..scorer.models import OpportunityScore

_OPPORTUNITIES_HEADERS = [
    "Title", "Agency", "Source", "Closing Date", "Estimated Value",
    "Winning Probability", "Tier", "Matching MOF", "Positive Reasons",
    "Negative Risks", "Competitors", "Risk Level", "Recommended Action",
]

_MANUAL_REVIEW_HEADERS = [
    "Title", "Agency", "Source", "Estimated Match %", "Estimated MOF",
    "Estimated Capabilities", "Closing Date", "Recommended Action",
]


def _matching_mof(score: OpportunityScore) -> str:
    if not score.matched_mof_codes:
        return "N/A (keyword relevance only)"
    return ", ".join(score.matched_mof_codes)


def _autosize_columns(sheet: Worksheet) -> None:
    for column_cells in sheet.columns:
        length = max((len(str(cell.value)) for cell in column_cells if cell.value is not None), default=10)
        sheet.column_dimensions[column_cells[0].column_letter].width = min(length + 2, 60)


def render_report_to_excel(
    scores: list[OpportunityScore],
    manual_review_dossiers: list[ManualReviewDossier],
    output_path: Path,
) -> Path:
    workbook = Workbook()

    opportunities_sheet = workbook.active
    opportunities_sheet.title = "Opportunities"
    opportunities_sheet.append(_OPPORTUNITIES_HEADERS)
    for cell in opportunities_sheet[1]:
        cell.font = _BOLD
    for score in scores:
        opportunities_sheet.append([
            score.title,
            score.agency,
            score.source_id,
            score.closing_date or "Not stated",
            score.estimated_value or "Not stated",
            f"{score.opportunity_score}%",
            f"{score.star_rating} {score.tier_label}",
            _matching_mof(score),
            "; ".join(score.positive_reasons),
            "; ".join(score.negative_risks),
            score.competitors_note,
            score.risk_level,
            score.recommended_action,
        ])
    _autosize_columns(opportunities_sheet)

    manual_review_sheet = workbook.create_sheet("Manual Review")
    manual_review_sheet.append(_MANUAL_REVIEW_HEADERS)
    for cell in manual_review_sheet[1]:
        cell.font = _BOLD
    for dossier in manual_review_dossiers:
        codes = ", ".join(f"{p.code} ({p.description})" for p in dossier.predicted_mof_codes) or "None identified"
        capabilities = ", ".join(dossier.predicted_capabilities) or "None identified"
        manual_review_sheet.append([
            dossier.title,
            dossier.agency,
            dossier.source_id,
            dossier.checklist.winning_probability,
            codes,
            capabilities,
            dossier.closing_date or "Not stated",
            dossier.recommended_action or "Not available - review manually.",
        ])
    _autosize_columns(manual_review_sheet)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(str(output_path))
    return output_path
