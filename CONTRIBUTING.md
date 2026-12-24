# Contributing to ReflectSonar

Welcome to ReflectSonar! We appreciate your interest in contributing to this PDF report generator for SonarQube analysis. This document provides a comprehensive guide to the codebase architecture, development setup, and contribution guidelines.

## Table of Contents

- [Project Overview](#project-overview)
- [Code Hierarchy](#code-hierarchy)
- [File Definitions and Responsibilities](#file-definitions-and-responsibilities)
- [Development Setup](#development-setup)
- [Code Guidelines](#code-guidelines)
- [Testing](#testing)
- [Release Preparation](#release-preparation)

## Project Overview

ReflectSonar is a Python-based PDF report generator that connects to SonarQube instances via API to extract analysis data and generate comprehensive PDF reports. The tool is designed to provide reporting functionality for SonarQube Community and Developer Editions, which lack built-in report generation features.

## Code Hierarchy

### Repository Layout

```
reflectsonar/
├── .github/workflows/      # CI tests, binary builds, releases and PyPI publishing
├── config.yaml.example     # Example YAML configuration
├── docs/                   # Compatibility review and synthetic report previews
├── packaging/              # Packaging manifest copy
├── scripts/                # Version, package and binary build helpers
├── src/reflectsonar/       # Package source
├── tests/                  # Automated pytest suite
├── AGENTS.md               # Repository-specific contributor guidance
├── CHANGELOG.md            # Release history and unreleased changes
├── CONTRIBUTING.md         # This guide
├── LICENSE                 # GPL-3.0 license
├── MANIFEST.in             # Source distribution file manifest
├── pyproject.toml          # Package metadata, dependencies and tool settings
├── requirements.txt        # Runtime dependencies
├── requirements-dev.txt    # Development and test dependencies
├── rs-logo.png             # Project logo for documentation
├── rs-logo.svg             # Vector logo source
└── VERSION                 # Release version
```

### Package Structure (`src/reflectsonar/`)

```
src/reflectsonar/
├── __init__.py             # Package metadata and public entry point
├── __main__.py             # Module entry point for python -m reflectsonar
├── main.py                 # CLI parsing, configuration loading and orchestration
├── api/
│   ├── __init__.py
│   └── get_data.py         # SonarQube HTTP boundary and data normalization
├── data/
│   ├── __init__.py
│   └── models.py           # Dataclasses for projects, issues, hotspots, rules and reports
└── report/
    ├── __init__.py
    ├── cover_page.py       # Cover dashboard, rating legend and notices
    ├── pdfgen.py           # PDF orchestration, headers/footers and outlines
    ├── issues.py           # Issue categorization, summaries and tables
    ├── hotspots.py         # Legacy security hotspots page
    ├── rules.py            # Rules Reference section
    ├── utils.py            # Shared styles, flowables, escaping and console helpers
    └── reflect-sonar.png   # Report logo asset
```

## File Definitions and Responsibilities

### `src/reflectsonar/main.py`

**Purpose**: Command-line entry point, YAML configuration loading and report orchestration.

**Key Functions**:
- `parse_arguments()`: Parses CLI options, loads the optional YAML config and applies config values over CLI values when the same keys are present. Rejects missing project/token and invalid `issue_status` values.
- `parse_issue_statuses_argument()`: Validates and deduplicates comma-separated CLI `--issue-status` values.
- `load_config(config_path)`: Loads a YAML configuration file and warns if it cannot be read.
- `handle_interrupt()`: Handles Ctrl+C gracefully.
- `main()`: Fetches `ReportData`, calls `generate_pdf()` and maps errors to user-facing messages.

**Dependencies**: `argparse`, `yaml`, `api.get_data`, `report.pdfgen` and `report.utils`.

### `src/reflectsonar/api/get_data.py`

**Purpose**: SonarQube Web API client, compatibility handling and normalization boundary.

**Key Functions**:
- `create_session()` and `build_api_url()`: Build authenticated requests with safely encoded query parameters.
- `get_mode_setting()` and `get_metric_keys()`: Detect Standard Experience versus MQR mode and choose the appropriate metric keys.
- `search_parameters()`: Reads `/api/webservices/list` to choose `components`/`componentKeys`, `project`/`projectKey` and whether `issueStatuses` is available. Skips hotspot search when the catalog lists issue search but no hotspot action.
- `normalize_issue_statuses()`, `get_issue_status()` and `filter_issues_by_status()`: Validate status filters and normalize current `issueStatus` fields as well as legacy `status`/`resolution` fields.
- `fetch_paginated_items()` and `issue_partitions()`: Fetch every page, split oversized issue searches by a complete facet or creation time, and reject incomplete or duplicate results.
- `fetch_all_issues()` and `fetch_all_hotspots()`: Query project/branch data, including per-quality MQR issue searches with impact merging and deduplication.
- `get_rules()`, `get_code_snippet()` and `populate_code_snippets()`: Fetch rule descriptions and concurrent source context; snippet retrieval strips HTML highlighting spans and preserves branch context.
- `filter_findings_by_priority()`, `format_exclusions_note()` and `get_report_data()`: Apply top-severity filtering, produce filter notes and assemble `ReportData`.

**Data Processing**:
- Detects Standard versus MQR mode and infers MQR from impact-only issues when settings are hidden.
- Uses pagination and completeness checks; partial API results are treated as failures.
- Reads current and legacy status fields without depending on one server version.
- Stores normalized dataclasses so report generation does not parse raw API payloads.

### `src/reflectsonar/data/models.py`

**Purpose**: Dataclasses shared between the API and report layers.

**Key Classes**:
- `SonarQubeIssue`: Key, component, project, rule, severity, status (read from `issueStatus` with fallback to legacy `status`), message, type, line, effort, author, tags, creation/update dates, MQR `impacts` and optional code snippet.
- `SonarQubeRule`: Rule key, name and description sections returned by SonarQube.
- `SonarQubeMeasure`: Metric key and value from `/api/measures/component`.
- `SonarQubeProject`: Project key, name, qualifier, visibility, last analysis date and revision.
- `SonarQubeHotspot`: Key, component, project, rule key/name, review status, message, line, author, dates, vulnerability probability, security category and optional code snippet.
- `ReportData`: Project, issues, measures, hotspots, MQR mode flag, rules, exclusions note, branch and finding filters. `quality_gate` and `quality_profiles` are retained as placeholders and are not displayed in the current report.

### `src/reflectsonar/report/pdfgen.py`

**Purpose**: Orchestrates PDF layout, page numbering, headers and bookmarks.

**Key Functions**:
- `generate_pdf()`: Detects mode, resolves the output filename (including sanitized branch names), sets PDF metadata and builds the document.
- `add_header_footer()`: Draws the larger logo on the cover and a compact logo plus project header (and `Branch: ...` when selected) on content pages.
- `NumberedCanvas`: Defers page writing so the total page count is known, adds `Page X of Y` footers to pages after the cover and reserves page names so outline destinations resolve to the right pages.
- `create_pdf_progress_callback()`: Reports PDF page and layout-pass progress.

**Report Structure**:
1. Cover page with project/branch/mode metadata, metric dashboard, mode-specific rating legend, filter notices and hotspot deprecation notice when applicable.
2. Separate Security, Reliability and Maintainability issue pages. Every category starts on a new page, including empty categories with a "No issues found in this category." message.
3. Security Hotspots page only when hotspot results are present.
4. Rules Reference page only when rule descriptions are available and `--no-rules` is not set.

The PDF outline includes main section bookmarks plus nested severity bookmarks in issue sections and category bookmarks in the hotspots section.

### `src/reflectsonar/report/utils.py`

**Purpose**: Shared ReportLab styles, flowables, text safety and console output helpers.

**Key Classes**:
- `BookmarkFlowable`: Adds main outline entries at the current page.
- `SeverityBookmarkFlowable`: Adds nested severity outline entries linked to anchors.
- `ParagraphWithAnchor`: Creates an anchor at the first matching severity row.
- `CircleBadge`: Draws colored severity, rating or risk badges.

**Utility Functions**:
- Severity and rating helpers: `get_severity_order()`, `get_severity_list()`, `get_severity_color()`, `severity_badge()`, `badge()`, `score_to_grade()`.
- Measure and text helpers: `get_measure_value()`, `escape_reportlab_text()`, `plain_text_to_reportlab()`, `split_code_snippet_for_reportlab()`, `format_code_snippet_for_reportlab()`.
- Report helpers: `draw_logo()`, `hotspot_deprecation_notice()` and `handle_exception()`.
- Console helpers: `safe_print()`, `log()`, `log_progress()`, `finish_progress()` and `print_message()`.

Code snippet formatting normalizes entities, escapes ReportLab markup, preserves indentation, wraps long lines (80 characters by default) and splits large snippets into page-safe chunks (30 lines by default) while highlighting the problematic line.

**Style Definitions**:
- Shared paragraph styles for titles, metadata, section titles, code snippets, notices and footers.
- Color and badge mappings for Standard and MQR severity levels, rating grades and hotspot risk.

### `src/reflectsonar/report/cover_page.py`

**Purpose**: Builds cover-page content from report metrics, issues and hotspots.

**Key Functions**:
- `generate_cover_page()`: Adds date, project name, branch (`main` when unspecified), instance mode, metric dashboard, rating legend, notices and footer.
- `rating_legend_text(mode)`: Returns Standard Experience or MQR rating definitions.
- `issue_block()`, `project_data_block()` and `hotspot_block()`: Build dashboard cells with grades or included counts.

**Content Sections**:
1. Report title, timestamp, project name, project branch and instance mode.
2. Dashboard with included issue counts and ratings by category, Accepted Issues, Coverage and Duplications. Security Hotspots appears only when hotspots are present.
3. Mode-specific rating legend.
4. Prominent `PARTIAL FINDINGS` notice when finding filters are active.
5. Hotspot deprecation notice when legacy hotspots remain.
6. Exclusion/status note describing filtered or omitted content and the source disclaimers.

### `src/reflectsonar/report/issues.py`

**Purpose**: Categorizes issues and renders issue pages, tables and severity bookmarks.

**Key Functions**:
- `get_issues_by_impact_category()`: Uses MQR impacts in MQR mode and Standard issue types in Standard Experience (including legacy security tags and impact-only fallback when type is missing).
- `get_issue_display_severity()` and `get_issue_sort_order()`: Select the severity used for MQR category rows (highest matching impact severity) or Standard rows, and sort accordingly.
- `chunk_issues_for_tables()`: Splits large issue tables to avoid oversized ReportLab tables.
- `create_issue_table()`: Renders severity, file path, rule and message, chunked code snippets and the empty-category message. Paths and messages are escaped before being embedded in ReportLab markup.
- `create_issue_section()`: Adds section title, total and severity summary, nested severity bookmarks and table chunks.
- `generate_security_issues_page()`, `generate_reliability_issues_page()` and `generate_maintainability_issues_page()`: Entry points used by `pdfgen.py`.

### `src/reflectsonar/report/hotspots.py`

**Purpose**: Renders the legacy Security Hotspots page when the server still returns hotspots.

**Key Functions**:
- `create_hotspot_table()`: Sorts hotspots by vulnerability probability, formats path/line/category details, renders rule messages and code snippets, and shows an empty message when needed.
- `categorize_hotspots_by_security_category()` and `format_security_category_name()`: Group hotspots and map SonarQube category keys to readable names.
- `create_hotspot_section()` and `generate_security_hotspots_page()`: Add the deprecation notice, risk summary, category subsections with nested bookmarks and an "Other Security Hotspots" group for uncategorized entries.

### `src/reflectsonar/report/rules.py`

**Purpose**: Generates the Rules Reference section from fetched rule descriptions.

**Key Functions**:
- `generate_rules_page()`: Renders each referenced rule's name, key and description sections; converts SonarQube HTML to ReportLab-safe paragraphs with preserved code blocks and clickable links, and falls back to plain text if parsing fails.

## Development Setup

### Prerequisites

- Python 3.8+
- A local virtual environment (recommended)
- Access to a SonarQube instance for manual checks (automated tests use synthetic responses)

### Installation

```bash
# Clone the repository
git clone https://github.com/ataseren/reflectsonar.git
cd reflectsonar

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install the package with development dependencies
python -m pip install -e ".[dev]"

# Check the local CLI entry point
PYTHONPATH=src python -m reflectsonar --help
```

If you prefer `uv`, create the environment with `uv venv .venv` and install with `uv pip install --python .venv/bin/python -e ".[dev]"` on Linux/macOS (or `--python .venv\Scripts\python.exe` on Windows).

### Required Validation

Run these checks for code changes:

```bash
python -m pytest -q
python -m black --check src tests scripts
python -m flake8 src tests scripts
python -m mypy src
python -m build
```

For report-layout changes, generate the synthetic PDF used by the tests, render every page with Poppler and inspect the PNGs for clipping, overflow, missing headers and unreadable text. Update the synthetic previews in `docs/` when the report design changes.

## Code Guidelines

### Style Conventions

- Follow PEP 8 and the configured Black/flake8 settings (100-character lines).
- Preserve Python 3.8 compatibility unless a release explicitly changes the support policy.
- Use type hints for function signatures and docstrings for public functions and classes.
- Keep API parsing and normalization separate from PDF layout.
- Prefer clear, descriptive names and small helpers that can be tested independently.

### Error Handling and API Rules

- Do not turn partial API results into a successful report. Fail on pagination failures, API limits and inconsistent totals unless a user explicitly opts into truncation.
- Encode query parameters with `build_api_url()`, `quote()` or `urlencode()` rather than interpolating raw project, component, branch or rule keys.
- Support both current and legacy SonarQube parameter/status fields when changing API behavior.
- Provide useful user-facing errors for authentication, permissions, 404 responses and unsupported options.
- Avoid logging tokens or private source snippets.

### Testing Expectations

- Add a regression test for every bug fix.
- Test both Standard Experience and MQR responses when changing API behavior.
- Keep report-layout tests focused on observable PDF behavior such as section pages, metadata, headers/footers, outline destinations and notices.
- Never commit SonarQube tokens, generated reports, virtual environments or source snippets from private projects.

### Performance Considerations

- Use pagination and completeness verification for large datasets.
- Fetch code snippets concurrently without overwhelming the server.
- Chunk large ReportLab tables and snippets to avoid layout failures and memory spikes.

## Testing

### Automated Tests

```bash
python -m pytest -q
```

The suite uses synthetic SonarQube responses and synthetic report data. It covers CLI/config parsing, compatibility discovery, status filtering, pagination/partitioning, snippet sanitization, PDF layout, outlines, rating legends and validation helpers.

### Manual Testing Checklist

- [ ] PDF generation completes for a default report and a `--branch` report
- [ ] Configuration-file values override command-line arguments as documented
- [ ] `--issue-status` filters issues and leaves hotspots unchanged
- [ ] `--high-severity-only`, `--no-snippets` and `--no-rules` omit the right content
- [ ] Both Standard Experience and MQR modes render correctly
- [ ] Every issue category has its own page, including empty categories
- [ ] Legacy hotspots show the deprecation notice and category bookmarks; migrated projects omit the hotspot page
- [ ] The Rules Reference section appears only when rule descriptions are available
- [ ] PDF outline/bookmarks navigate to the correct pages
- [ ] Content pages show the compact logo, project/branch header and `Page X of Y` footer; the cover page has no page number
- [ ] Cover rating legend matches the active mode, and active finding filters show the `PARTIAL FINDINGS` notice
- [ ] Code snippets wrap cleanly, preserve indentation and do not show syntax-highlighting markup

### Test Data

- Use synthetic examples or public demo projects when reporting bugs or sharing results.
- Test small and large projects, including searches above the 10,000-result limit when possible.
- Verify compatibility with current and legacy SonarQube versions.
- Check both public and private projects with appropriately scoped tokens.

Thank you for contributing to ReflectSonar! Please open an issue or pull request if you have questions or ideas.
