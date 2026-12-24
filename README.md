# ReflectSonar

<p align="center">
  <img src="https://raw.githubusercontent.com/ataseren/reflectsonar/refs/heads/main/rs-logo.png" width="400" alt="reflectsonar-logo">
</p>

**PDF Report Generator for SonarQube Analysis**

[![PyPI](https://img.shields.io/pypi/v/reflectsonar)](https://pypi.org/project/reflectsonar/)
[![Python](https://img.shields.io/pypi/pyversions/reflectsonar)](https://pypi.org/project/reflectsonar/)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

ReflectSonar creates a bookmarked PDF from an existing SonarQube analysis. It runs locally and reads the Web API with your project permissions.

[Installation](#installation) · [Usage](#basic-usage) · [CLI options](#command-line-options) · [Configuration](#configuration) · [Data collection](#data-collection-notes) · [Report structure](#report-structure) · [Contributing](#contributing)

## Motivation

A release review or an audit may need a snapshot that readers can open without a SonarQube account. ReflectSonar puts the project metrics, affected files, source context and rule explanations in one document. Treat the PDF as project data. Use `--no-snippets` to omit source excerpts.

ReflectSonar is an independent project unaffiliated with Sonar.

## Quick Start

### Installation

Use Python 3.8+ for the package or source checkout. Standalone binaries include the runtime. Features in the latest source revision may not yet be available in the latest PyPI or binary release; use the matching release or install from source. Check `reflectsonar --help` for the options supported by your installed version.

#### Option 1: Install from PyPI

```bash
# Install ReflectSonar
pip install reflectsonar

# Run directly
reflectsonar -p "your-project-key" -t "your-token" -u "http://your-sonarqube:9000"
```

#### Option 2: Download Pre-built Binary

Download the latest binary release for your platform from the [Releases page](https://github.com/ataseren/reflectsonar/releases):

**Linux:**
```bash
# Download and extract
wget https://github.com/ataseren/reflectsonar/releases/latest/download/reflectsonar-linux-x64.tar.gz
tar -xzf reflectsonar-linux-x64.tar.gz

# Make executable and run
chmod +x reflectsonar
./reflectsonar --help
```

**Windows:**
```powershell
# Download reflectsonar-windows-x64.zip from releases page
# Extract and run reflectsonar.exe
.\reflectsonar.exe --help
```

**macOS** (Intel example, substitute `macos-arm64` on Apple Silicon)
```bash
# Download and extract
curl -fLO https://github.com/ataseren/reflectsonar/releases/latest/download/reflectsonar-macos-x64.tar.gz
tar -xzf reflectsonar-macos-x64.tar.gz

# Make executable and run
chmod +x reflectsonar
./reflectsonar --help
```

#### Option 3: Install from Source

```bash
# Clone the repository
git clone https://github.com/ataseren/reflectsonar.git
cd reflectsonar

# Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
python -m pip install -e .

# Optional: install development dependencies
python -m pip install -e ".[dev]"

# Run local help
PYTHONPATH=src python -m reflectsonar --help
```

### Basic Usage

#### Using an Installed Package or Binary

```bash
# Generate a report for your project
reflectsonar -p "your-project-key" -t "your-sonarqube-token" -u "http://your-sonarqube-server:9000"

# With custom output path
reflectsonar -p "my-app" -t "squ_abc123..." -o "reports/my-app-quality-report.pdf"

# Generate a report for a specific branch
reflectsonar -p "my-app" -t "squ_abc123..." --branch "develop"

# With verbose logging
reflectsonar -p "my-app" -t "squ_abc123..." --verbose

# Using a configuration file
reflectsonar -c config.yaml

# Only issues with specific statuses, without retrieving source code
reflectsonar -p "my-app" -t "$SONAR_TOKEN" --issue-status OPEN,ACCEPTED --no-snippets

# Faster report without code snippets or rules reference
reflectsonar -p "my-app" -t "squ_abc123..." --no-snippets --no-rules

# Keep only BLOCKER or HIGH-severity issues and HIGH-probability hotspots
reflectsonar -p "my-app" -t "squ_abc123..." --high-severity-only
```

If you downloaded a release binary instead of installing from PyPI, replace `reflectsonar` with `./reflectsonar` on Linux/macOS or `.\reflectsonar.exe` on Windows.

#### Using a Local Source Checkout

```bash
# From the repository root
source .venv/bin/activate

# Generate a report for your project
PYTHONPATH=src python -m reflectsonar \
  -p "your-project-key" \
  -t "your-sonarqube-token" \
  -u "http://your-sonarqube-server:9000"

# With custom output path
PYTHONPATH=src python -m reflectsonar \
  -p "my-app" \
  -t "squ_abc123..." \
  -o "reports/my-app-quality-report.pdf"

# With verbose logging
PYTHONPATH=src python -m reflectsonar -p "my-app" -t "squ_abc123..." --verbose

# Using a configuration file
PYTHONPATH=src python -m reflectsonar -c config.yaml
```

You do not need to build the project before running it locally.

## Command Line Options

| Option | Short | Description | Required | Default |
|--------|-------|-------------|----------|---------|
| `--project` | `-p` | SonarQube project key | ✅ Yes | - |
| `--token` | `-t` | SonarQube authentication token | ✅ Yes | - |
| `--branch` | `-b` | SonarQube project branch name | ❌ No | Default/main branch |
| `--url` | `-u` | SonarQube server URL | ❌ No | `http://localhost:9000` |
| `--output` | `-o` | Output PDF file path | ❌ No | Auto-generated |
| `--config` | `-c` | Configuration file path | ❌ No | Not set |
| `--verbose` | `-v` | Enable detailed logging | ❌ No | `False` |
| `--no-snippets` | - | Skip fetching and rendering code snippets | ❌ No | `False` |
| `--high-severity-only` | - | Keep only BLOCKER or HIGH-severity issues and HIGH-probability hotspots | ❌ No | `False` |
| `--no-rules` | - | Skip rule description fetching and omit the Rules Reference section | ❌ No | `False` |
| `--issue-status` | - | Comma-separated, case-insensitive issue statuses to include (`OPEN`, `CONFIRMED`, `FALSE_POSITIVE`, `ACCEPTED`, `FIXED`, `IN_SANDBOX`) | ❌ No | All statuses |

## Configuration

If `--config` is provided, values from the YAML file override command-line arguments when the same keys are present; keys omitted from the file leave the corresponding command-line values unchanged. The `issue_status` key accepts either a comma-separated string or a YAML list of statuses; an empty value includes all statuses.

Example configuration (also available in [config.yaml.example](config.yaml.example)):

```yaml
project: your-project-key
token: squ_your_user_token_here
branch: develop
url: http://localhost:9000
output: reports/quality-report.pdf
verbose: false
no_snippets: false
issue_status: ""
high_severity_only: false
no_rules: false
```

### SonarQube Token Setup

- **Generate Token**: Go to SonarQube → My Account → Security → Generate Tokens (It must be a User Token)
- **Token Format**: `squ_1a2b3c4d5e6f7g8h9i0j...`
- **Permissions**: Ensure token has enough permission on your project

## Runtime Options

- `--no-snippets` skips source-context fetching from `/api/sources/show` and omits code snippet rows, which can noticeably speed up large reports.
- `--issue-status` accepts a comma-separated, case-insensitive list of issue statuses (`OPEN`, `CONFIRMED`, `FALSE_POSITIVE`, `ACCEPTED`, `FIXED`, `IN_SANDBOX`). ReflectSonar sends the `issueStatuses` filter to current SonarQube servers and falls back to client-side status normalization and filtering on older servers. Without it, all issue statuses returned by the server are included. Security hotspots are not affected by this filter. On legacy responses, `OPEN`/`REOPENED` map to `OPEN`, `CLOSED` and resolved fixed/removed issues map to `FIXED`, `FALSE_POSITIVE` maps to itself, and `WONTFIX`/`WONT_FIX`/`ACCEPTED` resolutions map to `ACCEPTED`. Security, reliability and maintainability issue counts on the cover match the issues listed under those sections; Accepted Issues, ratings, coverage and duplications remain project-wide metrics. When issue-status or top-severity filters are active, a prominent `PARTIAL FINDINGS` notice below the metric table and rating legend explains that those metrics come from the full analysis.
- `--high-severity-only` keeps BLOCKER issues or issues that contain a `HIGH` or `BLOCKER` impact, and keeps only `HIGH` vulnerability probability hotspots. For matching MQR issues, lower-severity impacts are dropped from the kept issue.
- `--no-rules` skips `/api/rules/show` requests and removes the Rules Reference section from the PDF. The section is also omitted when no rule descriptions are available.
- When runtime options exclude content, the cover page adds a short note below the metrics and notices describing what was omitted or filtered.

## Data Collection Notes

- ReflectSonar reads `/api/webservices/list` to select project filters and detect support for `issueStatuses`. It uses `components` for issues and `project` for hotspots on current servers, and falls back to legacy parameter names when the catalog advertises them. Keep the catalog accessible on older servers that require the old names. If the catalog is unavailable, ReflectSonar tries current parameter names. If the catalog lists issue search but no hotspot search, the hotspot query is skipped.
- Migrated hotspots appear as Security Issues. A separate Security Hotspots section, cover count and bookmark appear only when the hotspot search returns results. A hotspot request that still runs must succeed; a failed hotspot request stops the export rather than silently dropping results.
- Standard Experience groups issues by type. Multi-Quality Rule (MQR) Mode searches each software quality, merges matching issue keys and displays each applicable impact in its own section using that quality's severity. If the MQR setting is hidden or unavailable, ReflectSonar defaults to Standard Experience and infers MQR when issues are returned with impacts but no Standard type.
- SonarQube limits each search to 10,000 results. ReflectSonar splits oversized issue searches by a complete severity, language or rule facet, then by creation time when facets are capped or unavailable. Each split must reproduce the original count with unique keys. If a single time bucket still exceeds the limit, if a legacy hotspot search exceeds the cap, or if results change during pagination, the export stops. Try `--issue-status` or select a narrower branch with `--branch`.
- With `--verbose`, long-running fetch loops update progress in place, and PDF building reports the current page and layout pass.
- See the [compatibility review](docs/compatibility.md) for server version details, validation and limitations.

## Report Structure

<img src="docs/overview.png" width="45%" alt="Synthetic cover page with rating legend and partial-findings notice"> <img src="docs/security.png" width="45%" alt="Synthetic Security Issues page with header and page footer">

### 1. **Cover Page**
- Project summary with generation timestamp, project name, branch (`main` when unspecified) and instance mode
- Metric dashboard with included issue counts and ratings per category, Accepted Issues, Coverage, Duplications and, when present, Security Hotspots
- Mode-specific SonarQube rating legend
- Prominent `PARTIAL FINDINGS` notice below the metrics and rating legend when issue-status or top-severity filters are active
- Deprecation notice urging migration of legacy hotspots to issues when hotspots are present
- Optional note describing filtered or omitted content when runtime options are used

### 2. **Issues**
- Separate Security, Reliability and Maintainability issue pages
- Each issue category starts on a new page, including categories with no findings, which show `No issues found in this category.`
- Severity, file path and line, rule key, message, and code snippets when enabled
- Severity sub-bookmarks link to the first matching issue in each section

Content pages include a compact logo, a project header (plus branch when `--branch` is set), and a `Page X of Y` footer. The cover page has no page number. The PDF outline contains the main sections plus nested severity and hotspot-category bookmarks.

### 3. **Security Hotspots** (when present)
- Deprecation notice urging migration of existing hotspots to issues
- Risk-probability summary and category sub-bookmarks
- Detailed security hotspot table with file context, category labels, rule messages and code context

### 4. **Rules Reference** (when available)
- Rules referenced by issues and hotspots
- Rule descriptions, sections and resource links returned by SonarQube
- Omitted when `--no-rules` is used or when no rule descriptions are returned

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup. Run `python -m pytest -q` after installing the development dependencies. Use synthetic examples in [bug reports](https://github.com/ataseren/reflectsonar/issues) and remove tokens and private source code.

## Roadmap

The [issue tracker](https://github.com/ataseren/reflectsonar/issues) records feature requests and bugs. Include the server build, analysis mode and ReflectSonar version when proposing compatibility changes.

## License

This project is licensed under the GPL-3.0 License - see the [LICENSE](LICENSE) file for details.
