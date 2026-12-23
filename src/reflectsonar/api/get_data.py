"""
This module is used to fetch data from SonarQube API
"""

import re
import traceback
from datetime import datetime
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Union
from urllib.parse import parse_qsl, quote, urlencode, urlsplit
import requests

from ..data.models import (
    SonarQubeProject,
    SonarQubeIssue,
    SonarQubeMeasure,  # pylint: disable=import-error
    SonarQubeHotspot,
    ReportData,
    SonarQubeRule,
)  # pylint: disable=import-error

from ..report.utils import log, log_progress, finish_progress, print_message

PAGE_SIZE = 500
API_RESULT_LIMIT = 10000
ISSUE_IMPACT_QUALITIES = ("SECURITY", "RELIABILITY", "MAINTAINABILITY")
ISSUE_STATUSES = ("OPEN", "CONFIRMED", "FALSE_POSITIVE", "ACCEPTED", "FIXED", "IN_SANDBOX")
SNIPPET_FETCH_WORKERS = 8  # Tune for server load vs speed - SonarQube can handle around 8 concurrent requests without significant performance degradation in our testing

COMMON_METRIC_KEYS = (
    "accepted_issues",
    "coverage",
    "duplicated_lines_density",
    "lines",
    "lines_to_cover",
)
MQR_METRIC_KEYS = (
    "software_quality_security_rating",
    "software_quality_reliability_rating",
    "software_quality_maintainability_rating",
    "software_quality_maintainability_issues",
    "software_quality_security_issues",
    "software_quality_reliability_issues",
)
STANDARD_METRIC_KEYS = (
    "security_rating",
    "reliability_rating",
    "sqale_rating",
    "vulnerabilities",
    "bugs",
    "code_smells",
)


# Helpers
def create_session(token: str) -> requests.Session:
    """Create a requests session configured for SonarQube authentication."""
    session = requests.Session()
    session.auth = (token, "")
    return session


def build_api_url(base_url: str, path: str, params: Optional[Dict] = None) -> str:
    """Build a SonarQube API URL with safely encoded query parameters."""
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    if params:
        url = f"{url}?{urlencode(params)}"
    return url


def get_mode_setting(settings_data: Dict, default: bool = False) -> bool:
    """Read the MQR mode flag from the SonarQube settings response."""
    setting_key = "sonar.multi-quality-mode.enabled"

    for setting in settings_data.get("settings", []):
        if setting.get("key") == setting_key:
            return str(setting.get("value", str(default))).lower() == "true"

    # Retain compatibility with non-standard proxies that flatten settings.
    legacy_setting = settings_data.get(setting_key, {})
    if isinstance(legacy_setting, dict) and "value" in legacy_setting:
        return str(legacy_setting["value"]).lower() == "true"

    return default


def get_metric_keys(mqr_mode: bool) -> List[str]:
    """Return metric keys appropriate for the active SonarQube mode."""
    mode_keys = MQR_METRIC_KEYS if mqr_mode else STANDARD_METRIC_KEYS
    return list(mode_keys + COMMON_METRIC_KEYS)


def normalize_issue_statuses(
    issue_statuses: Optional[Union[str, List[str]]] = None,
) -> List[str]:
    """Parse, validate and deduplicate requested issue statuses."""
    if not issue_statuses:
        return []

    if isinstance(issue_statuses, str):
        raw_values = issue_statuses.split(",")
    elif isinstance(issue_statuses, (list, tuple, set)):
        raw_values = []
        for value in issue_statuses:
            raw_values.extend(str(value).split(","))
    else:
        raw_values = [str(issue_statuses)]

    statuses = []
    for raw_value in raw_values:
        status = raw_value.strip().upper()
        if not status:
            continue
        if status not in ISSUE_STATUSES:
            valid_values = ", ".join(ISSUE_STATUSES)
            raise ValueError(
                f"Unsupported issue status '{raw_value.strip()}'. Valid values: {valid_values}"
            )
        if status not in statuses:
            statuses.append(status)
    return statuses


def get_issue_status(issue_data: Dict) -> str:
    """Return the canonical issue status for current and legacy API responses."""
    status = str(issue_data.get("issueStatus") or issue_data.get("status") or "").upper()
    resolution = str(issue_data.get("resolution") or "").upper()

    if status in ("OPEN", "REOPENED"):
        return "OPEN"
    if status == "CLOSED":
        return "FIXED"
    if status == "RESOLVED":
        if resolution == "FALSE_POSITIVE":
            return "FALSE_POSITIVE"
        if resolution in ("WONTFIX", "WONT_FIX", "ACCEPTED"):
            return "ACCEPTED"
        if resolution in ("FIXED", "REMOVED"):
            return "FIXED"
    return status


def filter_issues_by_status(issues: List[Dict], statuses: List[str]) -> List[Dict]:
    """Keep issues whose canonical status matches the requested statuses."""
    allowed_statuses = set(statuses)
    return [issue for issue in issues if get_issue_status(issue) in allowed_statuses]


def get_json(url: str, token: str, session: requests.Session = None) -> Dict:
    """Helper function to perform GET request and return JSON response"""
    created_session = None
    client = session
    if client is None:
        created_session = create_session(token)
        client = created_session

    try:
        response = client.get(url, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError(f"Expected a JSON object from {url}")
        return payload
    finally:
        if created_session is not None:
            created_session.close()


def fetch(
    name: str,
    url: str,
    token: str,
    verbose: bool,
    inline: bool = False,
    session: requests.Session = None,
) -> Dict:
    """Fetches data from SonarQube API by using get_json and utils.log"""
    if inline:
        log_progress(verbose, f"Fetching {name}...")
    else:
        log(verbose, f"Fetching {name}...")
    return get_json(url, token, session=session)


def search_parameters(base_url, token, verbose, session):
    """Discover renamed search parameters and whether legacy hotspots still exist."""
    try:
        catalog = fetch(
            "Web API catalog",
            build_api_url(base_url, "/api/webservices/list"),
            token,
            verbose,
            session=session,
        )
    except requests.RequestException as error:
        log(verbose, f"API catalog unavailable, trying current search parameters ({error})")
        catalog = {}

    searches = {
        service["path"].strip("/"): {param["key"] for param in action.get("params", [])}
        for service in catalog.get("webServices", [])
        for action in service.get("actions", [])
        if action.get("key") == "search" and service.get("path")
    }
    issues = searches.get("api/issues", set())
    hotspots = searches.get("api/hotspots", set())
    component = (
        "componentKeys"
        if "componentKeys" in issues and "components" not in issues
        else "components"
    )
    supports_issue_statuses = not issues or "issueStatuses" in issues
    if issues and "api/hotspots" not in searches:
        return component, None, supports_issue_statuses
    return (
        component,
        "projectKey" if "projectKey" in hotspots and "project" not in hotspots else "project",
        supports_issue_statuses,
    )


def issue_partitions(template, total, token, verbose, session):
    """Partition on a complete, single-valued facet, or bisect the creation interval."""
    parts = urlsplit(template)
    params = dict(parse_qsl(parts.query))
    endpoint = parts._replace(query="").geturl()

    def probe(**filters):
        url = endpoint + "?" + urlencode({**params, **filters, "ps": 1, "p": 1})
        return fetch("issue distribution", url, token, verbose, session=session)

    # Facets can be capped. Never assume all rules are present.
    candidates = [key for key in ("severities", "languages", "rules") if key not in params]
    if candidates:
        facets = probe(facets=",".join(candidates)).get("facets", [])
        for facet in facets:
            key = facet["property"]
            buckets = [b for b in facet["values"] if b["count"] > 0]
            if key in candidates and len(buckets) > 1 and sum(b["count"] for b in buckets) == total:
                return [template + "&" + urlencode({key: b["val"]}) for b in buckets]

    def extreme(ascending):
        found = probe(s="CREATION_DATE", asc=ascending).get("issues", [])
        if not found or not found[0].get("creationDate"):
            return None
        return datetime.strptime(found[0]["creationDate"], "%Y-%m-%dT%H:%M:%S%z")

    first, last = extreme("true"), extreme("false")
    if first is None or last is None or first >= last:
        return []
    midpoint = first + (last - first) / 2
    boundary = datetime.fromtimestamp(int(midpoint.timestamp()) + 1, first.tzinfo)
    params.pop("ps", None)
    params.pop("p", None)
    return [
        endpoint
        + "?"
        + urlencode({**params, key: boundary.strftime("%Y-%m-%dT%H:%M:%S%z")})
        + "&ps={page_size}&p={page}"
        for key in ("createdBefore", "createdAfter")
    ]


def fetch_paginated_items(
    name: str,
    item_key: str,
    url_template: str,
    token: str,
    verbose: bool = False,
    session: requests.Session = None,
    parent_total: Optional[int] = None,
) -> Dict:
    """Fetch every page for a paginated SonarQube API endpoint."""
    all_items = []
    page = 1
    total = None
    failure = f"Inconsistent or oversized {name}; refusing to generate an incomplete report"
    while True:
        page_url = url_template.format(page_size=PAGE_SIZE, page=page)

        try:
            page_data = fetch(
                f"{name} page {page}...",
                page_url,
                token,
                verbose,
                inline=True,
                session=session,
            )
        except requests.RequestException as e:
            finish_progress()
            raise RuntimeError(f"Failed to fetch {name} page {page}: {e}") from e

        page_items = page_data.get(item_key)
        count = page_data.get("paging", {}).get("total", page_data.get("total"))
        if not isinstance(page_items, list) or not isinstance(count, int) or count < 0:
            raise RuntimeError(failure)
        if total is not None and count != total:
            raise RuntimeError(failure)
        total = count
        if parent_total is not None and total >= parent_total:
            raise RuntimeError(failure)
        if total > API_RESULT_LIMIT:
            finish_progress()
            if item_key != "issues":
                raise RuntimeError(failure)
            partitions = issue_partitions(url_template, total, token, verbose, session)
            if not partitions:
                raise RuntimeError(f"{failure}. Try --issue-status or a narrower branch.")
            for subset in partitions:
                result = fetch_paginated_items(
                    name, item_key, subset, token, verbose, session, total
                )
                all_items.extend(result[item_key])
            break

        all_items.extend(page_items)
        if len(all_items) >= total:
            break
        if not page_items or (page + 1) * PAGE_SIZE > API_RESULT_LIMIT:
            raise RuntimeError(failure)
        page += 1

    finish_progress()
    keys = {item.get("key") for item in all_items}
    if len(all_items) != total or len(keys) != total or None in keys or "" in keys:
        raise RuntimeError(failure)
    return {item_key: all_items, "paging": {"pageIndex": 1, "pageSize": total, "total": total}}


# Getters
def get_rules(
    base_url: str,
    token: str,
    rule_keys: List[str],
    verbose: bool = False,
    session: requests.Session = None,
) -> Dict[str, "SonarQubeRule"]:
    """Fetches rule descriptions from SonarQube API for given rule keys"""
    if not rule_keys:
        return {}

    try:
        # SonarQube API: /api/rules/show?key=rule_key
        rules = {}
        total_rules = len(rule_keys)

        for index, rule_key in enumerate(rule_keys, start=1):
            rule_url = build_api_url(base_url, "/api/rules/show", {"key": rule_key})
            response = fetch(
                f"rule description {index}/{total_rules}: {rule_key}",
                rule_url,
                token,
                verbose,
                inline=True,
                session=session,
            )

            if "rule" in response:
                rules[rule_key] = SonarQubeRule.from_dict(response["rule"])

        finish_progress()
        log(verbose, f"   ✅ Fetched {len(rules)} rule descriptions")
        return rules

    except requests.RequestException as e:
        finish_progress()
        raise RuntimeError(f"Failed to fetch rule descriptions: {e}") from e


# Function to fetch code snippet for a specific issue or hotspot
def get_code_snippet(
    base_url: str,
    token: str,
    component: str,
    line: int,
    session: requests.Session = None,
    branch: Optional[str] = None,
) -> str:
    """Fetches code snippet for a specific issue or hotspot from SonarQube API"""
    try:
        # Calculate line range (line ± context_lines)
        from_line = max(1, line - 3)
        to_line = line + 3

        params = {"key": component, "from": from_line, "to": to_line}
        if branch:
            params["branch"] = branch

        sources_url = build_api_url(
            base_url,
            "/api/sources/show",
            params,
        )

        try:
            response = fetch("code snippets...", sources_url, token, False, session=session)
        except requests.RequestException as api_error:
            print_message(f"ERROR: API call failed: {api_error}")
            return ""

        sources = response.get("sources", [])

        if not sources:
            print_message(f"ERROR: No sources found for {component}:{line}")
            print_message(f"ERROR: Full API response: {response}")
            return ""

        # Format the code snippet with line numbers
        snippet_lines = []
        for source in sources:
            line_num = source[0]
            # Strip syntax highlighting before the renderer decodes HTML entities.
            code = re.sub(r"</?span\b[^>]*>", "", source[1], flags=re.IGNORECASE)
            # Mark the problematic line with >>>
            marker = ">>> " if line_num == line else "    "
            snippet_lines.append(f"{marker}{line_num:3d}: {code}")

        result = "\n".join(snippet_lines)
        return result
    except requests.RequestException as e:
        print_message(
            f"ERROR: Error fetching code snippet for {component}:{line}: {e}"
        )  # Debug log
        traceback.print_exc()
        return ""


def populate_code_snippets(
    items,
    base_url: str,
    token: str,
    item_type: str,
    verbose: bool = False,
    branch: Optional[str] = None,
):
    """Fetch code snippets concurrently for issues or hotspots with line numbers."""
    items_with_lines = []

    for item in items:
        if item.line:
            items_with_lines.append(item)
            continue

        if item_type == "issue":
            print_message(f"ERROR: Issue {item.key} has no line number, skipping code snippet")
        else:
            log(verbose, f"Hotspot {item.key} has no line number, skipping code snippet")

    total_items = len(items_with_lines)
    if not total_items:
        return

    plural = f"{item_type}s"
    log(verbose, f"Fetching code snippets for {total_items} {plural}...")

    worker_count = min(SNIPPET_FETCH_WORKERS, total_items)
    thread_local = threading.local()
    created_sessions = []
    sessions_lock = threading.Lock()

    def get_worker_session():
        if not hasattr(thread_local, "session"):
            thread_local.session = create_session(token)
            with sessions_lock:
                created_sessions.append(thread_local.session)
        return thread_local.session

    def fetch_item_snippet(item):
        snippet = get_code_snippet(
            base_url,
            token,
            item.component,
            item.line,
            session=get_worker_session(),
            branch=branch,
        )
        if not snippet.strip():
            if item_type == "issue":
                snippet = "No code snippet available for this issue."
            else:
                snippet = "No code snippet available for this hotspot."
        return item, snippet

    try:
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            future_map = {
                executor.submit(fetch_item_snippet, item): item for item in items_with_lines
            }

            completed = 0
            for future in as_completed(future_map):
                item, snippet = future.result()
                item.code_snippet = snippet
                completed += 1

                if completed % 10 == 0 or completed == total_items:
                    log_progress(verbose, f"   Processed {completed}/{total_items} {plural}...")
    finally:
        finish_progress()
        for created_session in created_sessions:
            created_session.close()


def fetch_all_issues(
    base_url: str,
    token: str,
    project_key: str,
    verbose: bool = False,
    mqr_mode: bool = False,
    session: requests.Session = None,
    branch: Optional[str] = None,
    issue_statuses: Optional[Union[str, List[str]]] = None,
    supports_issue_statuses: bool = True,
    component_param: str = "components",
) -> Dict:
    """Fetch all project issues using an endpoint compatible with the active mode."""
    statuses = normalize_issue_statuses(issue_statuses)
    encoded_project_key = quote(project_key, safe="")
    branch_param = f"&branch={quote(branch, safe='')}" if branch else ""
    status_param = ""
    if statuses and supports_issue_statuses:
        status_param = f"&issueStatuses={quote(','.join(statuses), safe='')}"

    if not mqr_mode:
        issues_url_template = (
            f"{base_url.rstrip('/')}/api/issues/search?{component_param}={encoded_project_key}"
            f"{branch_param}{status_param}"
            "&ps={page_size}&p={page}"
        )
        issues = fetch_paginated_items(
            "issues data",
            "issues",
            issues_url_template,
            token,
            verbose,
            session=session,
        ).get("issues", [])
    else:
        issues_by_key = {}

        for impact_quality in ISSUE_IMPACT_QUALITIES:
            issues_url_template = (
                f"{base_url.rstrip('/')}/api/issues/search?{component_param}={encoded_project_key}"
                f"{branch_param}{status_param}"
                f"&impactSoftwareQualities={impact_quality}"
                "&ps={page_size}&p={page}"
            )
            issues_data = fetch_paginated_items(
                f"issues data ({impact_quality})",
                "issues",
                issues_url_template,
                token,
                verbose,
                session=session,
            )

            for issue in issues_data.get("issues", []):
                issue_key = issue.get("key")
                if not issue_key:
                    continue

                if issue_key not in issues_by_key:
                    issues_by_key[issue_key] = issue
                    continue

                existing_issue = issues_by_key[issue_key]
                existing_impacts = existing_issue.setdefault("impacts", [])
                for impact in issue.get("impacts", []):
                    if impact not in existing_impacts:
                        existing_impacts.append(impact)

        issues = list(issues_by_key.values())

    if statuses:
        issues = filter_issues_by_status(issues, statuses)

    return {
        "issues": issues,
        "paging": {
            "pageIndex": 1,
            "pageSize": len(issues),
            "total": len(issues),
        },
    }


def fetch_all_hotspots(
    base_url: str,
    token: str,
    project_key: str,
    verbose: bool = False,
    session: requests.Session = None,
    branch: Optional[str] = None,
    project_param: str = "project",
) -> Dict:
    """Fetches all security hotspots from a project"""
    encoded_project_key = quote(project_key, safe="")
    branch_param = f"&branch={quote(branch, safe='')}" if branch else ""
    hotspots_url_template = (
        f"{base_url.rstrip('/')}/api/hotspots/search?{project_param}={encoded_project_key}"
        f"{branch_param}"
        "&ps={page_size}&p={page}"
    )
    return fetch_paginated_items(
        "hotspots",
        "hotspots",
        hotspots_url_template,
        token,
        verbose,
        session=session,
    )


def issue_matches_top_severity(
    issue: SonarQubeIssue, mqr_mode: bool
) -> bool:  # pylint: disable=unused-argument
    """Return whether an issue is BLOCKER or has at least one HIGH impact."""
    high_impacts = [
        impact
        for impact in issue.impacts
        if impact.get("severity", "").upper() in ("BLOCKER", "HIGH")
    ]
    if high_impacts:
        issue.impacts = high_impacts
        return True

    if issue.severity.upper() == "BLOCKER":
        # Drop lower-severity impacts so MQR rendering falls back to BLOCKER.
        issue.impacts = []
        return True

    return False


def hotspot_matches_top_severity(hotspot: SonarQubeHotspot) -> bool:
    """Return whether a hotspot matches the highest-severity filter."""
    return hotspot.vulnerability_probability.upper() == "HIGH"


def filter_findings_by_priority(
    issues: List[SonarQubeIssue], hotspots: List[SonarQubeHotspot], mqr_mode: bool
):
    """Keep only BLOCKER or HIGH-severity issues and HIGH-risk hotspots."""
    filtered_issues = [issue for issue in issues if issue_matches_top_severity(issue, mqr_mode)]
    filtered_hotspots = [hotspot for hotspot in hotspots if hotspot_matches_top_severity(hotspot)]
    return filtered_issues, filtered_hotspots


def format_exclusions_note(
    include_snippets: bool, high_severity_only: bool, include_rules: bool
) -> Optional[str]:
    """Build a human-readable cover-page note describing excluded content."""
    excluded_parts = []

    if not include_snippets:
        excluded_parts.append("code snippets")
    if high_severity_only:
        excluded_parts.append("non-BLOCKER/non-HIGH issues and non-HIGH-probability hotspots")
    if not include_rules:
        excluded_parts.append("the Rules Reference section")

    if not excluded_parts:
        return None

    if len(excluded_parts) == 1:
        excluded_summary = excluded_parts[0]
    elif len(excluded_parts) == 2:
        excluded_summary = f"{excluded_parts[0]} and {excluded_parts[1]}"
    else:
        excluded_summary = f"{', '.join(excluded_parts[:-1])}, and {excluded_parts[-1]}"

    return f"This report excludes {excluded_summary}."


# Main function to get all report data
def get_report_data(
    base_url: str,
    token: str,
    project_key: str,
    verbose: bool = False,
    include_snippets: bool = True,
    high_severity_only: bool = False,
    include_rules: bool = True,
    branch: Optional[str] = None,
    issue_status: Optional[Union[str, List[str]]] = None,
) -> ReportData:
    """Main function that fetches all necessary data from SonarQube API"""
    issue_statuses = normalize_issue_statuses(issue_status)
    base_url = base_url.rstrip("/")
    settings_url = build_api_url(
        base_url,
        "/api/settings/values",
        {"keys": "sonar.multi-quality-mode.enabled"},
    )

    session = create_session(token)
    try:
        try:
            settings_data = fetch(
                "SonarQube settings...", settings_url, token, verbose, session=session
            )
        except requests.RequestException as error:
            settings_data = {}
            print_message(
                "WARNING: Could not detect SonarQube mode; defaulting to Standard Experience "
                f"({error})"
            )

        settings = get_mode_setting(settings_data, default=False)

        component_params = {"component": project_key}
        if branch:
            component_params["branch"] = branch
        component_url = build_api_url(base_url, "/api/components/show", component_params)

        component_data = fetch(
            "project component data...", component_url, token, verbose, session=session
        )
        component_param, project_param, supports_issue_statuses = search_parameters(
            base_url, token, verbose, session
        )
        issues_data = fetch_all_issues(
            base_url,
            token,
            project_key,
            verbose,
            mqr_mode=settings,
            issue_statuses=issue_statuses,
            supports_issue_statuses=supports_issue_statuses,
            component_param=component_param,
            session=session,
            branch=branch,
        )
        issues = [
            SonarQubeIssue.from_dict(issue_data) for issue_data in issues_data.get("issues", [])
        ]
        if not settings and any(i.impacts and not i.type for i in issues):
            # An instance can hide mode settings while returning only MQR fields.
            settings = True
        metrics_param = ",".join(get_metric_keys(settings))
        measures_params = {"component": project_key, "metricKeys": metrics_param}
        if branch:
            measures_params["branch"] = branch
        measures_url = build_api_url(
            base_url,
            "/api/measures/component",
            measures_params,
        )

        measures_data = fetch("measures data...", measures_url, token, verbose, session=session)
        hotspots_data: Dict = {"hotspots": []}
        if project_param:
            hotspots_data = fetch_all_hotspots(
                base_url,
                token,
                project_key,
                verbose,
                session=session,
                branch=branch,
                project_param=project_param,
            )

        project = SonarQubeProject.from_dict(component_data)

        hotspots = [
            SonarQubeHotspot.from_dict(hotspot_data)
            for hotspot_data in hotspots_data.get("hotspots", [])
        ]

        if high_severity_only:
            issues, hotspots = filter_findings_by_priority(issues, hotspots, settings)
            log(
                verbose,
                "Filtering findings to top severity only (BLOCKER or HIGH-severity issues / HIGH hotspots)...",
            )  # pylint: disable=line-too-long

        if include_snippets:
            log(verbose, f"Processing {len(issues)} issues and fetching code snippets...")
            populate_code_snippets(issues, base_url, token, "issue", verbose, branch=branch)
        else:
            log(verbose, "Skipping issue code snippets (--no-snippets enabled)")

        measures: Dict[str, SonarQubeMeasure] = {
            m["metric"]: SonarQubeMeasure.from_dict(m)
            for m in measures_data.get("component", {}).get("measures", [])
        }

        if include_snippets:
            log(
                verbose,
                f"Processing {len(hotspots)} security hotspots and fetching code snippets...",
            )
            populate_code_snippets(hotspots, base_url, token, "hotspot", verbose, branch=branch)
        else:
            log(verbose, "Skipping hotspot code snippets (--no-snippets enabled)")

        # Collect unique rule keys from issues and hotspots
        if include_rules:
            rule_keys = set()
            for issue in issues:
                if issue.rule:
                    rule_keys.add(issue.rule)
            for hotspot in hotspots:
                if hotspot.rule_key:
                    rule_keys.add(hotspot.rule_key)

            log(verbose, f"📋 Fetching descriptions for {len(rule_keys)} unique rules...")

            # Fetch rule descriptions
            rules = get_rules(base_url, token, list(rule_keys), verbose, session=session)
        else:
            log(
                verbose,
                "Skipping rule descriptions and Rules Reference section (--no-rules enabled)",
            )
            rules = {}

        log(verbose, "Data collection summary:")
        log(verbose, f"   • Project: {project.name}")
        if branch:
            log(verbose, f"   • Branch: {branch}")
        log(verbose, f"   • Issues collected: {len(issues)}")
        log(verbose, f"   • Hotspots collected: {len(hotspots)}")
        log(verbose, f"   • Measures collected: {len(measures)}")
        log(verbose, f"   • MQR mode enabled: {settings}")
        log(verbose, f"   • Code snippets enabled: {include_snippets}")
        log(verbose, f"   • Top severity only: {high_severity_only}")
        log(verbose, f"   • Issue statuses: {', '.join(issue_statuses) or 'all'}")
        log(verbose, f"   • Rules section enabled: {include_rules}")
        log(
            verbose,
            f"   • Issues with code snippets: {sum(1 for i in issues if i.code_snippet and i.code_snippet.strip())}",
        )  # pylint: disable=line-too-long
        log(
            verbose,
            f"   • Hotspots with code snippets: {sum(1 for h in hotspots if h.code_snippet and h.code_snippet.strip())}",
        )  # pylint: disable=line-too-long
        log(verbose, f"   • Rules descriptions fetched: {len(rules)}")

        finding_filters = []
        if issue_statuses:
            finding_filters.append(f"Issue status: {', '.join(issue_statuses)}")
        if high_severity_only:
            finding_filters.append(
                "Top severity only (BLOCKER/HIGH issues and HIGH-probability hotspots)"
            )

        note = format_exclusions_note(include_snippets, high_severity_only, include_rules)
        if issue_statuses:
            status_note = (
                f"Only issues with status {', '.join(issue_statuses)} are included. "
                "Project metrics cover the full analysis."
            )
            note = f"{status_note} {note}" if note else status_note
        return ReportData(
            project=project,
            issues=issues,
            measures=measures,
            hotspots=hotspots,
            quality_gate={},
            quality_profiles=[],
            mode_setting=settings,
            rules=rules,
            exclusions_note=note,
            branch=branch,
            finding_filters=finding_filters,
        )
    finally:
        session.close()
