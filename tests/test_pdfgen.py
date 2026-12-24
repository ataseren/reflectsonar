"""End-to-end smoke test for the current PDF generator."""

from reportlab.lib.units import cm
from pypdf import PdfReader

from reflectsonar.data.models import (
    ReportData,
    SonarQubeHotspot,
    SonarQubeIssue,
    SonarQubeMeasure,
    SonarQubeProject,
    SonarQubeRule,
)
from reflectsonar.report.pdfgen import generate_pdf


def build_report():
    issues = [
        SonarQubeIssue(
            key="security",
            component="demo:src/security.py",
            project="demo",
            rule="python:S1",
            severity="CRITICAL",
            status="OPEN",
            message="Security message",
            type="VULNERABILITY",
            line=8,
            impacts=[{"softwareQuality": "SECURITY", "severity": "HIGH"}],
            code_snippet='>>>   8: token = "example"',
        ),
        SonarQubeIssue(
            key="reliability",
            component="demo:src/service.py",
            project="demo",
            rule="python:S2",
            severity="MAJOR",
            status="OPEN",
            message="Reliability message",
            type="BUG",
            line=4,
            impacts=[{"softwareQuality": "RELIABILITY", "severity": "MEDIUM"}],
        ),
        SonarQubeIssue(
            key="maintainability",
            component="demo:src/model.py",
            project="demo",
            rule="python:S3",
            severity="MINOR",
            status="OPEN",
            message="Maintainability message",
            type="CODE_SMELL",
            line=12,
            impacts=[{"softwareQuality": "MAINTAINABILITY", "severity": "LOW"}],
        ),
    ]
    hotspots = [
        SonarQubeHotspot(
            key="hotspot",
            component="demo:src/auth.py",
            project="demo",
            rule="python:S4",
            rule_key="python:S4",
            status="TO_REVIEW",
            message="Review secret handling",
            line=10,
            vulnerability_probability="HIGH",
            security_category="auth",
            code_snippet='>>>  10: token = "example"',
        )
    ]
    values = {
        "software_quality_security_rating": "2",
        "software_quality_reliability_rating": "3",
        "software_quality_maintainability_rating": "1",
        "coverage": "82.5",
        "lines_to_cover": "100",
        "duplicated_lines_density": "1.2",
        "lines": "250",
        "accepted_issues": "4",
    }
    measures = {key: SonarQubeMeasure(key, value) for key, value in values.items()}
    rules = {
        "python:S1": SonarQubeRule(
            "python:S1",
            "Synthetic rule",
            [{"key": "root_cause", "content": "Use <strong>safe</strong> input."}],
        )
    }
    return ReportData(
        project=SonarQubeProject("demo", "Demo Project", "TRK", "private"),
        issues=issues,
        measures=measures,
        hotspots=hotspots,
        quality_gate={},
        quality_profiles=[],
        mode_setting=True,
        rules=rules,
    )


def find_text_y(page, target):
    positions = []

    def visit(text, cm, tm, _font_dict, _font_size):
        if target in text:
            absolute_y = (tm[4] * cm[1]) + (tm[5] * cm[3]) + cm[5]
            positions.append(absolute_y)

    page.extract_text(visitor_text=visit)
    return positions


def test_generate_pdf_has_complete_sections_metadata_and_layout(tmp_path):
    output = tmp_path / "smoke.pdf"

    generate_pdf(build_report(), str(output), "demo")

    assert output.read_bytes().startswith(b"%PDF-")
    reader = PdfReader(output)
    assert len(reader.pages) == 6
    assert reader.metadata.title == "ReflectSonar Report - Demo Project"

    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    for heading in (
        "Security Issues",
        "Reliability Issues",
        "Maintainability Issues",
        "Security Hotspots",
        "Rules Reference",
        "Accepted Issues",
        "Included Issues",
        "Included Hotspots",
        "Rating legend.",
        "A = no issues or Info only",
        "B = at least one Low issue",
        "A = up to 5%",
        "4",
    ):
        assert heading in text
    assert "Open Issues" not in text
    assert "PARTIAL FINDINGS" not in text
    assert "Rating: project-wide metric" not in text
    assert "Project-wide metric" not in text

    cover_text = " ".join((reader.pages[0].extract_text() or "").split())
    assert "Rating legend." in cover_text
    assert "Page 1 of 6" not in cover_text

    for page_index, heading in enumerate(
        (
            "Security Issues",
            "Reliability Issues",
            "Maintainability Issues",
            "Security Hotspots",
            "Rules Reference",
        ),
        start=1,
    ):
        page_text = reader.pages[page_index].extract_text() or ""
        assert heading in page_text
        y_positions = find_text_y(reader.pages[page_index], heading)
        assert y_positions, f"Missing heading position for {heading}"
        assert max(y_positions) > 2 * cm
        for other_heading in (
            "Security Issues",
            "Reliability Issues",
            "Maintainability Issues",
            "Security Hotspots",
            "Rules Reference",
        ):
            if other_heading != heading:
                assert other_heading not in page_text

    for page_number, page in enumerate(reader.pages[1:], start=2):
        page_text = " ".join((page.extract_text() or "").split())
        assert "Demo Project" in page_text
        assert f"Page {page_number} of 6" in page_text
        xobjects = page.get("/Resources", {}).get("/XObject", {})
        assert xobjects, f"Missing logo image on page {page_number}"

    outline_pages = {}

    def collect_outline(items):
        for item in items:
            if isinstance(item, list):
                collect_outline(item)
            else:
                outline_pages[item.title] = reader.get_destination_page_number(item)

    collect_outline(reader.outline)
    assert outline_pages["Report Overview"] == 0
    for heading, page_index in (
        ("Security Issues", 1),
        ("High (1)", 1),
        ("Reliability Issues", 2),
        ("Medium (1)", 2),
        ("Maintainability Issues", 3),
        ("Low (1)", 3),
        ("Security Hotspots", 4),
        ("Authentication", 4),
        ("Rules Reference", 5),
    ):
        assert outline_pages[heading] == page_index


def test_generate_pdf_includes_hotspot_deprecation_notice(tmp_path):
    output = tmp_path / "hotspot-notice.pdf"

    generate_pdf(build_report(), str(output), "demo")

    reader = PdfReader(output)
    disclaimer = (
        "Security Hotspots are deprecated in SonarQube. " "Migrate existing hotspots to issues"
    )

    cover_text = " ".join((reader.pages[0].extract_text() or "").split())
    assert disclaimer in cover_text

    hotspot_page = next(
        page for page in reader.pages if "Review secret handling" in (page.extract_text() or "")
    )
    hotspot_text = " ".join((hotspot_page.extract_text() or "").split())
    assert disclaimer in hotspot_text
    assert "Total: 1 hotspots" in hotspot_text


def test_generate_pdf_splits_oversized_issue_and_hotspot_snippets(tmp_path):
    output = tmp_path / "long-snippets.pdf"
    report = build_report()
    long_snippet = (
        ">>>   1: " + ("<p style=color:red>content</p>" * 300) + "\n      2: END_OF_LONG_SNIPPET"
    )
    report.issues[0].code_snippet = long_snippet
    report.hotspots[0].code_snippet = long_snippet

    generate_pdf(report, str(output), "long-snippets")

    reader = PdfReader(output)
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert len(reader.pages) > 6
    assert text.count("END_OF_LONG_SNIPPET") == 2
    assert "Problematic Code (continued):" in text
    assert "Security Hotspot Code (continued):" in text


def test_generate_pdf_renders_branch_metadata_and_title(tmp_path):
    output = tmp_path / "branch-report.pdf"
    report = build_report()
    report.branch = "feature/login"

    final_path = generate_pdf(report, str(output), "demo")

    assert final_path == str(output)
    reader = PdfReader(output)
    assert reader.metadata.title == "ReflectSonar Report - Demo Project (feature/login)"

    cover_text = reader.pages[0].extract_text() or ""
    assert "Project Branch:" in cover_text
    assert "feature/login" in cover_text
    content_text = " ".join((reader.pages[1].extract_text() or "").split())
    assert "Demo Project | Branch: feature/login" in content_text
    assert "Page 2 of" in content_text


def test_generate_pdf_renders_default_branch_when_unspecified(tmp_path):
    output = tmp_path / "default-branch-report.pdf"
    report = build_report()

    final_path = generate_pdf(report, str(output), "demo")

    assert final_path == str(output)
    reader = PdfReader(output)
    cover_text = reader.pages[0].extract_text() or ""
    assert "Project Branch:" in cover_text
    assert "main" in cover_text


def test_generate_pdf_default_filename_includes_sanitized_branch(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    report = build_report()
    report.branch = "feature/auth-v2"

    final_path = generate_pdf(report, None, "demo")

    assert "demo_feature_auth-v2" in final_path
    assert (tmp_path / final_path).exists()


def test_generate_pdf_highlights_partial_findings_on_cover(tmp_path):
    output = tmp_path / "partial-report.pdf"
    report = build_report()
    report.finding_filters = [
        "Issue status: OPEN, ACCEPTED",
        "Top severity only (BLOCKER/HIGH issues and HIGH-probability hotspots)",
    ]

    generate_pdf(report, str(output), "demo")

    reader = PdfReader(output)
    assert len(reader.pages) == 6
    cover_page = reader.pages[0]
    cover_text = " ".join((cover_page.extract_text() or "").split())
    assert "PARTIAL FINDINGS:" in cover_text
    assert "Issue status: OPEN, ACCEPTED" in cover_text
    assert "Top severity only (BLOCKER/HIGH issues and HIGH-probability hotspots)" in cover_text
    assert "not all findings in the project" in cover_text
    assert "project-wide metrics covering the full analysis" in cover_text
    disclaimer_y = max(find_text_y(cover_page, "PARTIAL FINDINGS"))
    table_y = max(find_text_y(cover_page, "Included Hotspots"))
    legend_y = max(find_text_y(cover_page, "Rating legend."))
    assert disclaimer_y < legend_y < table_y


def test_migrated_project_has_no_empty_hotspot_page(tmp_path):
    report = build_report()
    report.hotspots = []
    report.exclusions_note = "Active findings only. Project metrics cover the full analysis."
    output = tmp_path / "migrated.pdf"
    generate_pdf(report, str(output), "demo")
    reader = PdfReader(output)
    assert len(reader.pages) == 5
    assert "Active findings only" in reader.pages[0].extract_text()
    assert "Security Hotspots" not in "".join(p.extract_text() for p in reader.pages)
    assert "Security Hotspots" not in str(reader.outline)
    assert "Security message" in reader.pages[1].extract_text()
    assert "Reliability Issues" in reader.pages[2].extract_text()
    assert "Maintainability Issues" in reader.pages[3].extract_text()
    assert "Rules Reference" in reader.pages[4].extract_text()


def test_generate_pdf_keeps_empty_categories_on_separate_pages(tmp_path):
    report = build_report()
    report.issues = [report.issues[0]]
    report.hotspots = []
    report.rules = {}
    output = tmp_path / "empty-categories.pdf"

    generate_pdf(report, str(output), "demo")

    reader = PdfReader(output)
    assert len(reader.pages) == 4
    assert "Security message" in reader.pages[1].extract_text()
    assert "Page 2 of 4" in reader.pages[1].extract_text()
    for page_index, heading in ((2, "Reliability Issues"), (3, "Maintainability Issues")):
        page_text = " ".join((reader.pages[page_index].extract_text() or "").split())
        assert heading in page_text
        assert "No issues found in this category." in page_text
        assert f"Page {page_index + 1} of 4" in page_text

    outline_pages = {}

    def collect_outline(items):
        for item in items:
            if isinstance(item, list):
                collect_outline(item)
            else:
                outline_pages[item.title] = reader.get_destination_page_number(item)

    collect_outline(reader.outline)
    assert outline_pages["Security Issues"] == 1
    assert outline_pages["Reliability Issues"] == 2
    assert outline_pages["Maintainability Issues"] == 3
    assert "Security Hotspots" not in outline_pages
    assert "Rules Reference" not in outline_pages


def test_generate_pdf_rating_legend_matches_experience_mode(tmp_path):
    standard_report = build_report()
    standard_report.mode_setting = False
    standard_output = tmp_path / "standard-rating-legend.pdf"
    generate_pdf(standard_report, str(standard_output), "demo")
    standard_text = " ".join((PdfReader(standard_output).pages[0].extract_text() or "").split())
    assert "A = 0 vulnerabilities" in standard_text
    assert "A = 0 bugs" in standard_text
    assert "C = 10% to <20%" in standard_text
    assert "A = no issues or Info only" not in standard_text

    mqr_report = build_report()
    mqr_output = tmp_path / "mqr-rating-legend.pdf"
    generate_pdf(mqr_report, str(mqr_output), "demo")
    mqr_text = " ".join((PdfReader(mqr_output).pages[0].extract_text() or "").split())
    assert "A = no issues or Info only" in mqr_text
    assert "E = at least one Blocker issue" in mqr_text
    assert "A = 0 vulnerabilities" not in mqr_text


def test_generate_pdf_with_no_findings_keeps_empty_issue_sections(tmp_path):
    report = build_report()
    report.issues = []
    report.hotspots = []
    report.rules = {}
    output = tmp_path / "no-findings.pdf"

    generate_pdf(report, str(output), "demo")

    reader = PdfReader(output)
    assert len(reader.pages) == 4
    assert "Accepted Issues" in (reader.pages[0].extract_text() or "")
    for page_index, heading in (
        (1, "Security Issues"),
        (2, "Reliability Issues"),
        (3, "Maintainability Issues"),
    ):
        page_text = " ".join((reader.pages[page_index].extract_text() or "").split())
        assert heading in page_text
        assert "No issues found in this category." in page_text
