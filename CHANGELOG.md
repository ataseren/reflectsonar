# Changelog

All notable changes to ReflectSonar are documented in this file.

## Unreleased

- Discover current and legacy SonarQube search parameters and skip missing hotspot searches; omit empty hotspot sections after migration.
- Respect Standard issue types, MQR BLOCKER impacts and the current `issueStatus` field, including legacy status/resolution normalization.
- Add `--issue-status` to filter issues by comma-separated SonarQube issue statuses.
- Clarify cover-page finding counts and project-wide metrics, with a prominent `PARTIAL FINDINGS` notice below the metrics and rating legend when filters are active.
- Add a mode-specific cover rating legend, compact content headers and page-number footers, keep every issue category on its own page, and fix PDF outline destinations.
- Refresh the ReflectSonar logo with a compact horizontal sonar-pulse lockup.
- Partition large issue searches and verify completeness across pages (#17).
- Remove syntax highlighting tags from source snippets while preserving escaped source text (#18).
- Expand installation, reporting and compatibility guidance with synthetic previews (#2).

## 1.2.0 - 2026-10-06

- Added `--branch` (`-b`) CLI and configuration option for generating branch-specific reports.

## 1.1.2 - 2026-08-31

- Added automated tests and repository guidance for maintainers.
- Fixed SonarQube Standard Experience and MQR mode detection.
- Prevented incomplete reports after pagination failures or API limits.
- Improved Windows console compatibility and PDF layout consistency.
- Prevented ReportLab `LayoutError` failures by wrapping and paginating oversized issue and hotspot code snippets.

## 1.1.1 - 2026-03-13

- Created CHANGELOG.md.
- Published the current PyPI and standalone-binary release.
- Forgotten to create a CHANGELOG.md in the previous release, so this is a retroactive entry.
