"""
This module is the main PDF generation module that orchestrates all report components
and outputs the final PDF document.
"""

import os
import re
import time

from reportlab.platypus import SimpleDocTemplate, PageBreak
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.pdfgen.canvas import Canvas
from ..data.models import ReportData

from .utils import (
    draw_logo,
    BookmarkFlowable,
    log,
    safe_print,
)  # pylint: disable=relative-beyond-top-level
from .cover_page import generate_cover_page  # pylint: disable=relative-beyond-top-level
from .issues import (
    generate_security_issues_page,  # pylint: disable=relative-beyond-top-level
    generate_reliability_issues_page,  # pylint: disable=relative-beyond-top-level
    generate_maintainability_issues_page,  # pylint: disable=relative-beyond-top-level
)
from .hotspots import generate_security_hotspots_page  # pylint: disable=relative-beyond-top-level
from .rules import generate_rules_page  # pylint: disable=relative-beyond-top-level

LOGO_ASPECT_RATIO = 1800 / 620


def create_pdf_progress_callback(progress_printer=None):
    """Create a ReportLab progress callback that prints the current PDF page."""
    if progress_printer is None:
        progress_printer = safe_print
    state = {
        "page": 0,
        "pass_number": 1,
    }

    def render(final: bool = False):
        details = []
        if state["page"]:
            details.append(f"page {state['page']}")
        if state["pass_number"] > 1:
            details.append(f"pass {state['pass_number']}")

        suffix = f" ({', '.join(details)})" if details else ""
        progress_printer(
            f"\r🧱 Building final PDF document...{suffix}",
            end="\n" if final else "",
            flush=True,
        )

    def progress_callback(event_type, value):
        if event_type == "STARTED":
            render()
        elif event_type == "PASS":
            state["pass_number"] = max(int(value), 1)
            render()
        elif event_type == "PAGE":
            state["page"] = max(int(value), 1)
            render()
        elif event_type == "FINISHED":
            render(final=True)

    return progress_callback


class NumberedCanvas(Canvas):
    """Canvas that adds page numbers once the total page count is known."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        # Pages are written only in save(), but bookmarks created during layout
        # reference the document's current page name. Reserve a unique page
        # name now so every bookmark points to the page where it was defined.
        self._doc.pageCounter += 1
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        # Register the deferred pages under the page names reserved during layout.
        self._doc.pageCounter = 1
        for state in self._saved_page_states:
            self.__dict__.update(state)
            if self._pageNumber > 1:
                self.saveState()
                self.setFont("Helvetica", 8)
                self.setFillColor(colors.gray)
                self.drawRightString(
                    A4[0] - 1.5 * cm,
                    1.1 * cm,
                    f"Page {self._pageNumber} of {total_pages}",
                )
                self.restoreState()
            Canvas.showPage(self)
        Canvas.save(self)


def add_header_footer(canvas, doc, project_name=None, branch=None):
    """Adds the logo and compact report context to each page."""
    canvas.saveState()

    logo_path = os.path.join(os.path.dirname(__file__), "reflect-sonar.png")

    if doc.page == 1:  # Cover page
        logo_width = 7.5 * cm
        logo_height = logo_width / LOGO_ASPECT_RATIO
        x = 1.5 * cm
        y = A4[1] - 1.55 * cm - logo_height
    else:
        logo_width = 4.8 * cm
        logo_height = logo_width / LOGO_ASPECT_RATIO
        x = 1.5 * cm
        y = A4[1] - 2.2 * cm
        header_parts = [project_name] if project_name else []
        if branch:
            header_parts.append(f"Branch: {branch}")
        if header_parts:
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(colors.gray)
            canvas.drawRightString(
                A4[0] - 1.5 * cm,
                A4[1] - 1.1 * cm,
                " | ".join(header_parts),
            )

    draw_logo(canvas, logo_path, x, y, logo_width, logo_height)

    canvas.restoreState()


# Main function to generate the PDF report
def generate_pdf(
    report: ReportData, output_path: str = None, project_key: str = None, verbose: bool = False
):
    """Main function that generates a PDF report from the provided ReportData object"""

    # Determine SonarQube mode
    mode = "MQR" if report.mode_setting else "STANDARD"

    log(verbose, f"Detected SonarQube mode: {mode}")
    log(verbose, "Report contains:")
    log(verbose, f"   • {len(report.issues)} issues")
    log(verbose, f"   • {len(report.hotspots)} security hotspots")
    log(verbose, f"   • {len(report.measures)} measures")

    # Create the PDF document
    branch = getattr(report, "branch", None)
    if output_path:
        final_path = output_path
    elif branch:
        sanitized_branch = re.sub(r'[\\/*?:"<>|]', "_", branch)
        final_path = (
            f"reflect_sonar_report_{project_key}_{sanitized_branch}_{time.strftime('%Y%m%d')}.pdf"
        )
    else:
        final_path = f"reflect_sonar_report_{project_key}_{time.strftime('%Y%m%d')}.pdf"
    log(verbose, f"Creating PDF document: {final_path}")

    # Set document title for browser/viewer tab
    project_name = (
        report.project.name
        if hasattr(report, "project") and report.project and hasattr(report.project, "name")
        else project_key
    )
    if branch:
        document_title = f"ReflectSonar Report - {project_name} ({branch})"
        report_subject = f"Quality Report for {project_name} ({branch})"
    else:
        document_title = f"ReflectSonar Report - {project_name}"
        report_subject = f"Quality Report for {project_name}"

    doc = SimpleDocTemplate(
        final_path,
        pagesize=A4,
        topMargin=3 * cm,
        bottomMargin=2 * cm,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        title=document_title,
        author="ReflectSonar",
        subject=report_subject,
        creator="ReflectSonar PDF Generator",
        keywords=f"SonarQube,Quality,Report,{project_name}",
    )
    doc.setProgressCallBack(create_pdf_progress_callback())

    # Container for all report elements
    elements = []

    # Add main bookmark for cover page
    elements.append(BookmarkFlowable("Report Overview", 0))

    # Generate cover page
    log(verbose, "Generating cover page...")
    generate_cover_page(report, elements)

    issue_sections = (
        (
            "Security Issues",
            generate_security_issues_page,
        ),
        (
            "Reliability Issues",
            generate_reliability_issues_page,
        ),
        (
            "Maintainability Issues",
            generate_maintainability_issues_page,
        ),
    )

    for title, generator in issue_sections:
        elements.append(PageBreak())
        elements.append(BookmarkFlowable(title, 0))
        log(verbose, f"Generating {title} section...")
        generator(report, elements, mode)

    if report.hotspots:
        elements.append(PageBreak())
        elements.append(BookmarkFlowable("Security Hotspots", 0))
        log(verbose, "Generating Security Hotspots section...")
        generate_security_hotspots_page(report, elements)

    # Add rules reference section if we have rules
    if report.rules:
        elements.append(PageBreak())
        elements.append(BookmarkFlowable("Rules Reference", 0))
        log(verbose, "Generating Rules Reference section...")
        generate_rules_page(report, elements, verbose)

    def draw_header_footer(canvas_obj, doc_obj):
        add_header_footer(canvas_obj, doc_obj, project_name=project_name, branch=branch)

    # Build the PDF
    doc.build(
        elements,
        onFirstPage=draw_header_footer,
        onLaterPages=draw_header_footer,
        canvasmaker=NumberedCanvas,
    )

    log(verbose, f"PDF saved to: {final_path}")

    return final_path
