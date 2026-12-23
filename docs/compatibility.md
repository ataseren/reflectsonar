# ReflectSonar and SonarQube in December 2026

This review compares ReflectSonar 1.2.0 (`4d50b7d`) with [SonarQube Server 2026.6](https://community.sonarsource.com/t/sonarqube-server-2026-6/193212), [2026.5 LTA](https://community.sonarsource.com/t/sonarqube-server-2026-5-lta/189075) and [Community Build 26.12](https://community.sonarsource.com/t/sonarqube-community-build-26-12-0-136340-released/192653). The scope is the report generator and its HTTP dependencies. The linked source files are from the public server tree at commit `bc044f6` on December 21, 2026. Commercial editions and individual installations can expose different capabilities.

## Changes that affect reports

| Server change | Effect on 1.2.0 | Updated behavior |
| --- | --- | --- |
| [Migration to security issues](https://community.sonarsource.com/t/moving-security-hotspots-to-security-issues/180583) | A permanent hotspot count and page imply separate review work even on migrated projects. Requesting the unused hotspot measure also couples reports to its availability. | Report migrated issues in Security. Request no hotspot metric. Keep a separate page, count and bookmark only for remaining hotspot results. |
| [Hotspot search](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/java/org/sonar/server/hotspot/ws/SearchAction.java#L245-L265) was deprecated in 2026.4. The 2026.6 changelog removes `projectKey` after its rename in 10.2. | A request can fail even when the project has zero hotspots. | Read `api/webservices/list`. Use `project` on current servers and the old spelling when advertised. Skip a missing hotspot action when the catalog contains issue search. A failed hotspot request still fails the export. |
| [Issue search](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/java/org/sonar/server/issue/ws/SearchAction.java) renamed `componentKeys` in 10.2 and introduced `issueStatuses` in 10.4. | The client always used an alias and only read legacy status. | Prefer `components` and `issueStatuses` for `--issue-status` requests. Support legacy keys through discovery and filter legacy status fields client-side when `issueStatuses` is unavailable. |
| MQR can return multiple impacts, including BLOCKER, without Standard severity or type. | The high-severity filter could omit a blocker. Standard reports could group findings by impact despite an explicit Standard type. | Keep high and blocker impacts. Use the Standard type in Standard Experience. Infer MQR from impact-only results if settings are hidden. |
| The search window is limited to 10,000 results. | A single oversized quality stopped the report. | Partition oversized searches, verify child totals and unique keys, and reject incomplete results. See [retrieval limits](../README.md#data-collection-notes). |
| Source responses contain HTML highlighting. | Syntax markup leaked into the PDF. | Remove highlighting spans before decoding source entities and escaping PDF text. |

## Other reviewed interfaces

- Configuration still comes from `api/settings/values`. Project metadata comes from `api/components/show`. A branch argument is propagated to project, issue, measure, hotspot and source queries.
- [Measures](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/java/org/sonar/server/measure/ws/ComponentAction.java) can return 404 for insufficient permissions in 2026.6. Check project visibility and token access as well as the project key. ReflectSonar propagates the error.
- [Rule descriptions](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/java/org/sonar/server/rule/ws/ShowAction.java) and [source lines](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/java/org/sonar/server/source/ws/ShowAction.java) retain the read operations used here. Source visibility depends on permissions.
- [Server and scanner changes](https://docs.sonarsource.com/sonarqube-server/server-update-and-maintenance/release-notes) such as Java and database requirements, scanner configuration, language upgrades, MCP, dependency risk and architecture features do not require a Python runtime change. ReflectSonar reads completed analyses. New inventory and compliance reports are outside this SAST export.

## Validation boundary

Tested with Python 3.13.15 on macOS 26.2 arm64 using synthetic Standard and MQR responses, including 10,001 issues, capped facets, branch filters, issue status filters, absent and legacy endpoints, and malformed pagination. Generated synthetic PDFs were rendered with Poppler 26.11. No live authenticated server was used.

For a live acceptance test, compare the same branch and analysis in the UI and PDF with and without `--issue-status`. Check each software quality separately since the same issue can have several impacts. Confirm any remaining hotspot count against the review queue. Avoid running a new analysis during export because the search API does not provide a snapshot.

An offline replay of the [issue example](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/resources/org/sonar/server/issue/ws/search-example.json) and [hotspot example](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/resources/org/sonar/server/hotspot/ws/search-example.json) produced a five-page report with one accepted issue and three hotspots.
