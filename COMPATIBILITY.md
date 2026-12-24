# ReflectSonar and SonarQube in December 2026

This review compares ReflectSonar 1.2.0 (`4d50b7d`) and the compatibility changes planned for ReflectSonar 1.3.0 against [SonarQube Server 2026.6](https://community.sonarsource.com/t/sonarqube-server-2026-6/193212), [2026.5 LTA](https://community.sonarsource.com/t/sonarqube-server-2026-5-lta/189075) and [Community Build 26.12](https://community.sonarsource.com/t/sonarqube-community-build-26-12-0-136340-released/192653). The scope is the report generator and its HTTP dependencies. The linked source files are from the public server tree at commit `bc044f6` on December 21, 2026. Commercial editions and individual installations can expose different capabilities.

## Changes that affect reports

| Server change | Effect on 1.2.0 | Current behavior |
| --- | --- | --- |
| [Migration to security issues](https://community.sonarsource.com/t/moving-security-hotspots-to-security-issues/180583) | A permanent hotspot count and page imply separate review work even on migrated projects. Requesting the unused hotspot measure also couples reports to its availability. | Report migrated issues in Security. Request no hotspot metric. Keep a separate page, count and bookmark only when the hotspot search returns results. |
| [Hotspot search](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/java/org/sonar/server/hotspot/ws/SearchAction.java#L245-L265) was deprecated in 2026.4. The 2026.6 changelog removes `projectKey` after its rename in 10.2. | A request can fail even when the project has zero hotspots. | Read `api/webservices/list`. Use `project` on current servers and the old spelling when advertised. Skip a missing hotspot action when the catalog contains issue search. If the catalog is unavailable, try current parameters; a failed hotspot request still fails the export. |
| [Issue search](https://github.com/SonarSource/sonarqube/blob/bc044f6db48d72f80fae931cd6d6671f09f71be0/server/sonar-webserver-webapi/src/main/java/org/sonar/server/issue/ws/SearchAction.java) renamed `componentKeys` in 10.2 and introduced `issueStatuses` in 10.4. | The client always used an alias and only read legacy status. | Prefer `components` and `issueStatuses` for `--issue-status` requests. Support legacy keys through discovery and normalize legacy status/resolution fields client-side when `issueStatuses` is unavailable. |

Legacy status normalization maps `OPEN` and `REOPENED` to `OPEN`, `CLOSED` and `RESOLVED` with `FIXED` or `REMOVED` to `FIXED`, `RESOLVED` with `FALSE_POSITIVE` to `FALSE_POSITIVE`, and `RESOLVED` with `WONTFIX`, `WONT_FIX` or `ACCEPTED` to `ACCEPTED`. Hotspots are not affected by `--issue-status`.

