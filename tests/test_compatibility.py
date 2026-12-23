"""Compatibility checks with synthetic SonarQube responses."""

from urllib.parse import parse_qs, urlsplit
import pytest
import requests

from reflectsonar.api import get_data
from reflectsonar.report.issues import get_issues_by_impact_category


def catalog(components="components", project="project", issue_statuses="issueStatuses"):
    issue_params = [{"key": components}]
    if issue_statuses:
        issue_params.append({"key": issue_statuses})
    web_services = []
    if components:
        web_services.append(
            {
                "path": "api/issues",
                "actions": [{"key": "search", "params": issue_params}],
            }
        )
    if project:
        web_services.append(
            {
                "path": "api/hotspots",
                "actions": [{"key": "search", "params": [{"key": project}]}],
            }
        )
    return {"webServices": web_services}


@pytest.mark.parametrize("mqr", [True, False])
@pytest.mark.parametrize("project", ["project", "projectKey", None])
@pytest.mark.parametrize("supports_issue_statuses", [True, False])
def test_security_migration_and_issue_status_filter(
    monkeypatch, mqr, project, supports_issue_statuses
):
    components = "componentKeys" if project == "projectKey" else "components"
    calls = []

    def fetch(name, url, *args, **kwargs):
        path = urlsplit(url).path
        params = parse_qs(urlsplit(url).query)
        calls.append(path)
        if path == "/api/webservices/list":
            return catalog(
                components,
                project,
                "issueStatuses" if supports_issue_statuses else "",
            )
        if path == "/api/settings/values":
            return {"settings": [{"key": "sonar.multi-quality-mode.enabled", "value": mqr}]}
        assert params["branch"] == ["dev/one"]
        if path == "/api/components/show":
            return {"component": {"key": "demo"}}
        if path == "/api/measures/component":
            assert "security_hotspots" not in params["metricKeys"][0]
            return {"component": {"measures": []}}
        if path == "/api/hotspots/search":
            assert params[project] == ["demo"]
            assert "status" not in params
            return {
                "hotspots": [
                    {"key": "old", "status": "TO_REVIEW", "vulnerabilityProbability": "HIGH"},
                    {"key": "reviewed", "status": "REVIEWED", "vulnerabilityProbability": "HIGH"},
                ],
                "paging": {"total": 2},
            }
        assert path == "/api/issues/search"
        assert params[components] == ["demo"]
        assert "resolved" not in params
        if supports_issue_statuses:
            assert params["issueStatuses"] == ["OPEN,CONFIRMED,ACCEPTED"]
        else:
            assert "issueStatuses" not in params
        if mqr and params["impactSoftwareQualities"] != ["SECURITY"]:
            return {"issues": [], "paging": {"total": 0}}
        fields = (
            {"impacts": [{"softwareQuality": "SECURITY", "severity": "BLOCKER"}]}
            if mqr
            else {"type": "VULNERABILITY", "severity": "BLOCKER"}
        )
        return {
            "issues": [
                dict(fields, key="new", issueStatus="OPEN", tags=["former-hotspot"]),
                dict(fields, key="old-confirmed", status="CONFIRMED"),
                dict(fields, key="closed", issueStatus="FIXED", status="OPEN"),
                dict(fields, key="accepted", issueStatus="ACCEPTED"),
            ],
            "paging": {"total": 4},
        }

    monkeypatch.setattr(get_data, "fetch", fetch)
    report = get_data.get_report_data(
        "https://example.org",
        "token",
        "demo",
        branch="dev/one",
        issue_status="open,confirmed,accepted",
        high_severity_only=True,
        include_rules=False,
        include_snippets=False,
    )
    assert [i.key for i in report.issues] == ["new", "old-confirmed", "accepted"]
    assert len(report.hotspots) == (2 if project else 0)
    assert ("/api/hotspots/search" in calls) == bool(project)
    assert (
        "Only issues with status OPEN, CONFIRMED, ACCEPTED are included." in report.exclusions_note
    )
    assert report.finding_filters == [
        "Issue status: OPEN, CONFIRMED, ACCEPTED",
        "Top severity only (BLOCKER/HIGH issues and HIGH-probability hotspots)",
    ]
    assert (
        len(get_issues_by_impact_category(report.issues, "SECURITY", "MQR" if mqr else "STANDARD"))
        == 3
    )


@pytest.mark.parametrize("mqr", [False, True])
@pytest.mark.parametrize("by_date", [False, True])
def test_large_project_partitions(monkeypatch, mqr, by_date):
    def fetch(name, url, *args, **kwargs):
        assert urlsplit(url).path == "/api/issues/search"
        params = parse_qs(urlsplit(url).query)
        assert params["components"] == ["demo&1"]
        assert params["branch"] == ["release/a"]
        assert params["issueStatuses"] == ["OPEN"]
        assert "resolved" not in params
        if mqr and params["impactSoftwareQualities"] != ["RELIABILITY"]:
            return {"paging": {"total": 0}, "issues": []}
        size, page = int(params["ps"][0]), int(params["p"][0])
        assert size * page <= 10000
        if "facets" in params:
            return {
                "facets": [
                    {
                        "property": "rules",
                        "values": [
                            {"val": "py:A&B", "count": 6000},
                            {"val": "py:B", "count": 1 if by_date else 4001},
                        ],
                    }
                ]
            }
        if "asc" in params:
            day = "01" if params["asc"] == ["true"] else "03"
            return {"issues": [{"creationDate": f"2026-01-{day}T00:00:00+0000"}]}
        if "createdBefore" in params or params.get("rules") == ["py:A&B"]:
            offset, total = 0, 6000
        elif "createdAfter" in params or params.get("rules") == ["py:B"]:
            offset, total = 6000, 4001
        else:
            offset, total = 0, 10001
        return {
            "paging": {"total": total},
            "issues": [
                {"key": str(i + offset), "issueStatus": "OPEN"}
                for i in range((page - 1) * size, min(total, page * size))
            ],
        }

    monkeypatch.setattr(get_data, "fetch", fetch)
    result = get_data.fetch_all_issues(
        "https://example.org",
        "token",
        "demo&1",
        branch="release/a",
        issue_statuses=["OPEN"],
        mqr_mode=mqr,
    )
    assert {i["key"] for i in result["issues"]} == {str(i) for i in range(10001)}


@pytest.mark.parametrize("second", [[], [{"key": "one"}]])
def test_short_or_duplicate_page_fails(monkeypatch, second):
    pages = iter([[{"key": "one"}], second])
    monkeypatch.setattr(
        get_data, "fetch", lambda *a, **k: {"paging": {"total": 2}, "issues": next(pages)}
    )
    with pytest.raises(RuntimeError, match="incomplete"):
        get_data.fetch_all_issues("https://example.org", "token", "demo")


def test_highlighting_removed_before_decoding(monkeypatch):
    code = '<span class="k">func</span> f() { print("&lt;span&gt;") }'
    monkeypatch.setattr(get_data, "fetch", lambda *a, **k: {"sources": [[4, code]]})
    snippet = get_data.get_code_snippet("https://example.org", "token", "demo:x.go", 4)
    assert snippet == '>>>   4: func f() { print("&lt;span&gt;") }'


def test_permission_error_is_not_absence(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.HTTPError("403 Forbidden")

    monkeypatch.setattr(get_data, "fetch", fail)
    with pytest.raises(RuntimeError, match="403"):
        get_data.fetch_all_hotspots("https://example.org", "token", "demo")


def test_hidden_settings_infers_mqr_from_impact_only_issues(monkeypatch):
    def fetch(name, url, *args, **kwargs):
        if "/api/settings/" in url:
            return {}
        if "/api/components/" in url:
            return {"component": {"key": "demo"}}
        if "/api/webservices/" in url:
            return catalog(project=None)
        if "/api/measures/" in url:
            assert "software_quality_security_rating" in url
            return {"component": {"measures": []}}
        assert (
            "/api/issues/search" in url and "resolved=" not in url and "issueStatuses=" not in url
        )
        return {
            "paging": {"total": 1},
            "issues": [
                {
                    "key": "example",
                    "issueStatus": "ACCEPTED",
                    "impacts": [{"softwareQuality": "SECURITY", "severity": "HIGH"}],
                }
            ],
        }

    monkeypatch.setattr(get_data, "fetch", fetch)
    report = get_data.get_report_data(
        "https://example.org", "token", "demo", include_rules=False, include_snippets=False
    )
    assert report.mode_setting
    assert report.issues[0].status == "ACCEPTED"
    assert report.finding_filters == []
