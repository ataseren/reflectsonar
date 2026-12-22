# ReflectSonar

<p align="center">
  <img src="https://raw.githubusercontent.com/ataseren/reflectsonar/refs/heads/main/rs-logo.png" width="400" alt="reflectsonar-logo">
</p>

**PDF Report Generator for SonarQube Analysis**

[![PyPI](https://img.shields.io/pypi/v/reflectsonar)](https://pypi.org/project/reflectsonar/)
[![Python](https://img.shields.io/pypi/pyversions/reflectsonar)](https://pypi.org/project/reflectsonar/)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

ReflectSonar creates a bookmarked PDF from an existing SonarQube analysis. It runs locally and reads the Web API with your project permissions.

[Installation](#installation) · [Usage](#basic-usage) · [CLI options](#command-line-options) · [Configuration](#configuration) · [Compatibility](#data-collection-notes) · [Report preview](#report-structure) · [Contributing](#contributing)

## Motivation

A release review or an audit may need a snapshot that readers can open without a SonarQube account. ReflectSonar puts the project metrics, affected files, source context and rule explanations in one document. Treat the PDF as project data. Use `--no-snippets` to omit source excerpts.

ReflectSonar is an independent project unaffiliated with Sonar.

## Quick Start

### Installation

Use Python 3.8+ for the package or source checkout. Standalone binaries include the runtime. For unreleased features such as `--active-only`, install the source revision containing the change. Check `reflectsonar --help` for your installed options.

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

# Only active findings, without retrieving source code
reflectsonar -p "my-app" -t "$SONAR_TOKEN" --active-only --no-snippets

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
| `--active-only` | - | Show unresolved issues and hotspots awaiting review | ❌ No | `False` |
| `--no-rules` | - | Skip rule description fetching and omit the Rules Reference section | ❌ No | `False` |

## Configuration

If `--config` is provided, values from the YAML file override command-line arguments when the same keys are present.

Example configuration:

```yaml
project: your-project-key
token: squ_your_user_token_here
branch: develop
url: http://localhost:9000
output: reports/quality-report.pdf
verbose: false
no_snippets: false
active_only: false
high_severity_only: false
no_rules: false
```

### SonarQube Token Setup

- **Generate Token**: Go to SonarQube → My Account → Security → Generate Tokens (It must be a User Token)
- **Token Format**: `squ_1a2b3c4d5e6f7g8h9i0j...` 
- **Permissions**: Ensure token has enough permission on your project

## Runtime Options

- `--no-snippets` skips code-context fetching from `/api/sources/show`, which can noticeably speed up large reports.
- `--active-only` requests unresolved issues and keeps OPEN, CONFIRMED and legacy REOPENED findings. It includes only TO_REVIEW hotspots. Without it, report all statuses returned by the server. Ratings, coverage, duplication and accepted issue counts remain project metrics.
- `--high-severity-only` keeps BLOCKER issues or issues that contain a `HIGH` or `BLOCKER` impact. For hotspots, it keeps only `HIGH` vulnerability probability entries.
- `--no-rules` skips `/api/rules/show` requests and removes the Rules Reference section from the PDF.
- When any of these options exclude content, the cover page adds a short sentence below the summary table describing what was omitted.

## Data Collection Notes

- ReflectSonar reads the Web API catalog to select the project filters. It uses `components` for issues and `project` for hotspots on current servers. Allow access to the catalog on older installations that require the old parameter names.
- Converted hotspots appear as Security Issues. A separate section appears only when the server returns matching legacy hotspots.
- Standard Experience groups issues by type. Multi-Quality Rule (MQR) Mode searches each software quality, merges matching issue keys and displays each relevant impact in its own section.
- SonarQube limits each search to 10,000 results. ReflectSonar splits larger issue searches by severity, language or rule when the buckets cover all findings. Otherwise it splits by creation time. Each split must reproduce the original count with unique keys. If a group still exceeds the limit at a single timestamp, or if results change during pagination, the export stops. Try `--active-only` or select a smaller branch with `--branch`. Legacy hotspot searches above the cap also stop.
- See the [compatibility review](docs/compatibility.md) for version details, validation and limitations.

## Report Structure

<img src="docs/overview.png" width="45%" alt="Synthetic project overview with active findings"> <img src="docs/security.png" width="45%" alt="Security issue with source context">

### 1. **Cover Page**
- Project overview and summary statistics
- Quality metrics and ratings
- Generation timestamp and SonarQube mode
- Optional note describing excluded content when runtime filters are used

### 2. **Issues**
- Security, reliability and maintainability issues
- Affected code snippets and triggered rules

### 3. **Security Hotspots** (when present)
- Detailed security hotspot analysis
- Risk categories and remediation guidance
- Code context and security implications

### 4. Rules
- Rules triggered by the issues in a project
- Mitigation and detailed description for the issue
- Extra resources
- This section is omitted when `--no-rules` is used

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup. Run `python -m pytest -q` after installing the development dependencies. Use synthetic examples in [bug reports](https://github.com/ataseren/reflectsonar/issues) and remove tokens and private source code.

## Roadmap

The [issue tracker](https://github.com/ataseren/reflectsonar/issues) records feature requests and bugs. Include the server build, analysis mode and ReflectSonar version when proposing compatibility changes.

## License

This project is licensed under the GPL-3.0 License - see the [LICENSE](LICENSE) file for details.
