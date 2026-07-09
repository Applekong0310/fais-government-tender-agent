from pypdf import PdfReader

from fais_agent.reporter.pdf_export import render_report_to_pdf


def test_render_report_to_pdf_writes_a_real_readable_pdf(tmp_path):
    report_text = (
        "**FAIS Government Intelligence Platform**\n\n"
        "# Executive Summary\n\n"
        "- **Total tenders scanned:** 80\n"
        "- **Total matched:** 0\n\n"
        "## Manual Review Required\n\n"
        "1. Sample Tender ★★★★☆\n"
        "   Recommended Action: Worth reviewing.\n"
    )
    output_path = tmp_path / "report.pdf"

    result = render_report_to_pdf(report_text, output_path)

    assert result == output_path
    assert output_path.exists()

    reader = PdfReader(str(output_path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Executive Summary" in text
    assert "Total tenders scanned: 80" in text
    assert "Sample Tender" in text
    assert "Recommended Action: Worth reviewing." in text


def test_render_report_to_pdf_handles_star_ratings_and_emoji_without_crashing(tmp_path):
    report_text = "⭐ Top 5 Opportunities\n\n1. Tender ★★★★★ (☆ unused)\n✅ done ✗ not done ⚠ warning\n"
    output_path = tmp_path / "report.pdf"

    render_report_to_pdf(report_text, output_path)

    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_render_report_to_pdf_handles_consecutive_lines_after_a_heading(tmp_path):
    """Regression test: a width-0 multi_cell() call in this fpdf2 version
    leaves the cursor at the right margin instead of resetting to the left
    margin, so two consecutive text lines (very common right after any
    heading) previously made fpdf2's line-breaker spin forever trying to
    fit a character into ~0 available width.
    """
    report_text = "# Executive Summary\n\n- Date: 09 July 2026\n- Total tenders scanned: 80\n"
    output_path = tmp_path / "report.pdf"

    render_report_to_pdf(report_text, output_path)

    assert output_path.exists()


def test_render_report_to_pdf_handles_crlf_line_endings(tmp_path):
    report_text = "# Heading\r\n\r\n- Line one\r\n- Line two\r\n"
    output_path = tmp_path / "report.pdf"

    render_report_to_pdf(report_text, output_path)

    assert output_path.exists()


def test_render_report_to_pdf_handles_long_unbroken_url(tmp_path):
    long_url = "https://example.com/" + ("x" * 300)
    report_text = f"- Link: {long_url}\n"
    output_path = tmp_path / "report.pdf"

    render_report_to_pdf(report_text, output_path)

    assert output_path.exists()


def test_render_report_to_pdf_handles_table_rows(tmp_path):
    report_text = (
        "| Title | Agency | Score |\n"
        "| --- | --- | --- |\n"
        "| Sample Tender | Sample Agency | 90/100 |\n"
    )
    output_path = tmp_path / "report.pdf"

    render_report_to_pdf(report_text, output_path)

    reader = PdfReader(str(output_path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Sample Tender" in text


def test_render_report_to_pdf_creates_parent_directories(tmp_path):
    output_path = tmp_path / "nested" / "dir" / "report.pdf"
    render_report_to_pdf("# Title\n\nbody text\n", output_path)
    assert output_path.exists()
