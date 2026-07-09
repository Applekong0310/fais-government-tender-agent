"""Renders the Markdown executive report to a real PDF file.

Exists so the report can be sent to Telegram as a document attachment
instead of a local file path (e.g. "C:\\Users\\...") as plain text - a
local path is meaningless, and reveals local machine details, to anyone
reading it in Telegram.

Uses fpdf2 (pure Python, no system-level dependencies like a browser engine
or GTK, unlike most other Markdown-to-PDF converters) with its built-in
Helvetica/Courier core fonts. Those core fonts only support Latin-1, so
report-only symbols (★, ✓, emoji section headers, curly quotes) are
transliterated to plain ASCII first - see _sanitize_for_pdf(). This is a
plain, readable rendering (headings sized by level, table rows shown in a
monospace font so columns roughly line up) rather than a polished layout -
good enough to read the same information Telegram can't safely carry as a
local path, not a design deliverable.
"""

from pathlib import Path

from fpdf import FPDF

_UNICODE_REPLACEMENTS = {
    "★": "*",
    "☆": "-",
    "✅": "[x]",
    "✓": "[x]",
    "✗": "[ ]",
    "⚠": "[!]",
    "✔": "[x]",
    "📅": "",
    "📊": "",
    "⭐": "",
    "🏆": "",
    "📋": "",
    "🧠": "",
    "🎯": "",
    "–": "-",
    "—": "-",
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "…": "...",
}


def _sanitize_for_pdf(text: str) -> str:
    for old, new in _UNICODE_REPLACEMENTS.items():
        text = text.replace(old, new)
    # fpdf2's core fonts only support Latin-1 - anything still unmappable
    # (e.g. a stray CJK character) becomes "?" rather than crashing the run.
    return text.encode("latin-1", "replace").decode("latin-1")


def _heading_level(line: str) -> int:
    stripped = line.lstrip("#")
    level = len(line) - len(stripped)
    return level if 1 <= level <= 3 and stripped.startswith(" ") else 0


def render_report_to_pdf(report_text: str, output_path: Path) -> Path:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)

    heading_sizes = {1: 16, 2: 13, 3: 11}

    # .splitlines() (not .split("\n")) so a CRLF report file never leaves a
    # stray trailing "\r" on each line - fpdf2's word-wrapper spun forever
    # trying to lay out that zero-width control character before this fix.
    for raw_line in report_text.splitlines():
        line = _sanitize_for_pdf(raw_line).rstrip()
        level = _heading_level(line)

        # A width-0 multi_cell() leaves the cursor sitting at the right
        # margin in this fpdf2 version rather than resetting to the left
        # margin - the next width-0 call then has ~0 width available and
        # fpdf2's line-breaker spins forever trying to fit a character in
        # it. Reset x before every multi_cell() call to avoid that.
        pdf.set_x(pdf.l_margin)

        if level:
            pdf.ln(2)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", heading_sizes[level])
            pdf.multi_cell(0, 7, line.lstrip("#").strip(), wrapmode="CHAR")
            pdf.set_font("Helvetica", size=10)
        elif line.strip().startswith("|"):
            pdf.set_font("Courier", size=8)
            pdf.multi_cell(0, 5, line, wrapmode="CHAR")
            pdf.set_font("Helvetica", size=10)
        elif not line.strip():
            pdf.ln(3)
        else:
            pdf.multi_cell(0, 5, line.replace("**", ""), wrapmode="CHAR")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output_path))
    return output_path
