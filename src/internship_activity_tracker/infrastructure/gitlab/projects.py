import asyncio
import base64
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from statistics import median
from urllib.parse import urlparse

from internship_activity_tracker.infrastructure.gitlab._helpers import parse_gid
from internship_activity_tracker.infrastructure.gitlab.graphql_queries import GQL_USER_PROJECTS

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models (from glabflow a7 ProjectsAPI)
# ---------------------------------------------------------------------------


@dataclass
class PipelineHealth:
    project_id: int
    period_start: str
    period_end: str
    total_pipelines: int = 0
    successful_pipelines: int = 0
    failed_pipelines: int = 0
    skipped_pipelines: int = 0
    success_rate: float = 0.0
    avg_duration_minutes: float = 0.0
    p50_duration_minutes: float = 0.0
    p90_duration_minutes: float = 0.0
    avg_queue_minutes: float = 0.0
    flaky_rate: float = 0.0
    failure_reasons: dict[str, int] = field(default_factory=dict)
    health_score: float = 0.0


@dataclass
class JobCoverage:
    project_id: int
    stages: list[str] = field(default_factory=list)
    stage_job_counts: dict[str, int] = field(default_factory=dict)
    missing_recommended_stages: list[str] = field(default_factory=list)
    coverage_percentage: float | None = None
    test_enabled: bool = False
    lint_enabled: bool = False
    security_scan_enabled: bool = False


@dataclass
class ToolDetection:
    project_id: int
    languages: list[str] = field(default_factory=list)
    test_frameworks: list[str] = field(default_factory=list)
    linters: list[str] = field(default_factory=list)
    formatters: list[str] = field(default_factory=list)
    deploy_tools: list[str] = field(default_factory=list)
    ci_config_path: str | None = None
    has_docker: bool = False
    has_kubernetes: bool = False


@dataclass
class CIAnalysisResult:
    project_id: int
    period_start: str
    period_end: str
    pipeline_health: PipelineHealth
    job_coverage: JobCoverage
    tools: ToolDetection
    overall_score: float = 0.0
    recommendations: list[str] = field(default_factory=list)


async def get_user_projects_graphql(client, username: str) -> dict:
    """
    Fetch user projects via GraphQL — one query (contributedProjects + projectMemberships).
    Returns same {personal, contributed, all} shape as get_user_projects_async().
    """
    gql = await client._ensure_graphql_client()

    data = await gql.execute(GQL_USER_PROJECTS, {"username": username})
    user_data = data.get("user") or {}

    def _normalize(node: dict) -> dict:
        ns = node.get("namespace") or {}
        return {
            "id": parse_gid(node.get("id")),
            "name": node.get("name"),
            "name_with_namespace": node.get("nameWithNamespace"),
            "path_with_namespace": node.get("pathWithNamespace"),
            "web_url": node.get("webUrl"),
            "namespace": {
                "path": ns.get("path"),
                "kind": "user" if (ns.get("path") or "").lower() == username.lower() else "group",
            },
        }

    seen_ids: set[int | None] = set()
    personal: list[dict] = []
    contributed: list[dict] = []

    # contributedProjects — classify by namespace path (kind not available in this GitLab version)
    for node in (user_data.get("contributedProjects") or {}).get("nodes") or []:
        p = _normalize(node)
        if p["id"] in seen_ids:
            continue
        seen_ids.add(p["id"])
        ns_path = (p.get("namespace") or {}).get("path") or ""
        if ns_path.lower() == username.lower():
            personal.append(p)
        else:
            contributed.append(p)

    # projectMemberships — may surface personal projects not in contributedProjects
    for node_wrapper in (user_data.get("projectMemberships") or {}).get("nodes") or []:
        node = node_wrapper.get("project") or {}
        if not node:
            continue
        p = _normalize(node)
        if p["id"] in seen_ids:
            continue
        seen_ids.add(p["id"])
        ns_path = (p.get("namespace") or {}).get("path") or ""
        if ns_path.lower() == username.lower():
            personal.append(p)
        else:
            contributed.append(p)

    all_projects = personal + contributed
    logger.info(f"[GraphQL/Projects] {len(personal)} personal, {len(contributed)} contributed for {username}")
    return {"personal": personal, "contributed": contributed, "all": all_projects}


def extract_path_from_url(input_str: str) -> str:
    """Extract project path from GitLab URL or return input as is."""
    input_str = input_str.strip()
    try:
        path = urlparse(input_str).path.strip("/")
        if path.endswith(".git"):
            return path[:-4]
        return path
    except Exception:
        return input_str


def get_project_with_retries(gl_client, path_or_id):
    """Fetch project by ID or path from gitlab client wrapper."""
    from urllib.parse import quote

    try:
        pid = int(path_or_id) if str(path_or_id).isdigit() else path_or_id
        encoded_path = quote(str(pid), safe="")
        return gl_client._get(f"/projects/{encoded_path}")
    except Exception:
        raise


async def get_user_projects_async(client, user_id, username):
    """
    Fetches all projects for a user asynchronously. Tries GraphQL first.
    """
    if username:
        try:
            return await get_user_projects_graphql(client, username)
        except Exception as exc:
            logger.warning(f"[GraphQL/Projects] Fast path failed, falling back to REST: {exc}")
    try:
        # Step 1 & 2: Fetch projects and events concurrently
        f_projects = client._async_get_paginated(
            f"/users/{user_id}/projects",
            params={"simple": "true"},
            per_page=50,
            max_pages=10,
        )
        f_events = client._async_get_paginated(
            f"/users/{user_id}/events",
            params={},
            per_page=100,
            max_pages=5,
        )

        projects_data, events_data = await asyncio.gather(f_projects, f_events)

        seen_ids = set()
        unique_projects = []

        for p in projects_data:
            if p["id"] not in seen_ids:
                unique_projects.append(p)
                seen_ids.add(p["id"])

        event_project_ids = set()
        for e in events_data:
            pid = e.get("project_id")
            if pid and pid not in seen_ids:
                event_project_ids.add(pid)

        # Step 3: Fetch extra project details concurrently
        if event_project_ids:
            extra_f = [client._async_get(f"/projects/{pid}", params={"simple": "true"}) for pid in event_project_ids]
            extra_projects = await asyncio.gather(*extra_f)
            for p_extra in extra_projects:
                if p_extra and isinstance(p_extra, dict) and "id" in p_extra:
                    if p_extra["id"] not in seen_ids:
                        unique_projects.append(p_extra)
                        seen_ids.add(p_extra["id"])

        personal = []
        contributed = []

        for p in unique_projects:
            namespace = p.get("namespace", {})
            ns_path = namespace.get("path")
            ns_kind = namespace.get("kind")

            if ns_kind == "user" and str(ns_path).lower() == str(username).lower():
                personal.append(p)
            else:
                contributed.append(p)

        return {"personal": personal, "contributed": contributed, "all": unique_projects}

    except Exception as e:
        print(f"Error fetching projects: {e}")
        return {"personal": [], "contributed": [], "all": []}


def get_user_projects(client, user_id, username):
    """Sync wrapper — delegates to get_user_projects_async via the bridge loop."""
    from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

    return run_on_loop(get_user_projects_async(client, user_id, username), timeout=60)


def search_projects(client, query):
    """Sync wrapper — delegates to search_projects_async via the bridge loop."""
    from internship_activity_tracker.infrastructure.gitlab.bridge import run_on_loop

    return run_on_loop(search_projects_async(client, query), timeout=30)


# ---------------------------------------------------------------------------
# New functions from glabflow a7 ProjectsAPI
# ---------------------------------------------------------------------------


async def get_project_by_path_async(client, path: str) -> dict:
    """Fetch a project by path (e.g. 'namespace/project-name')."""
    from urllib.parse import quote

    data = await client._async_get(f"/projects/{quote(path, safe='')}")
    if not data or not isinstance(data, dict):
        raise ValueError(f"Project '{path}' not found.")
    return data


async def get_project_languages_async(client, project_id: int | str) -> dict[str, float]:
    """
    Get programming language breakdown for a project.
    Returns dict of {language: percentage}, e.g. {"Python": 85.3, "Shell": 14.7}.
    """
    gl = await client._ensure_rest_client()
    try:
        return await gl.projects.get_languages(project_id)
    except Exception as e:
        logger.warning(f"[projects] get_languages failed for {project_id}: {e}")
        return {}


def get_primary_language(languages: dict[str, float]) -> str | None:
    """Return the language with the highest usage percentage."""
    if not languages:
        return None
    return max(languages, key=lambda k: languages[k])


async def search_projects_async(client, query: str, per_page: int = 20) -> list[dict]:
    """Search for projects by name. Async version using paginate."""
    return await client._async_get_paginated(
        "/projects",
        params={"search": query, "simple": "true"},
        per_page=per_page,
        max_pages=1,
    )


# ---------------------------------------------------------------------------
# CI/CD Analysis (adapted from glabflow a7 ProjectsAPI.ci_analysis)
# ---------------------------------------------------------------------------


async def _analyze_pipeline_health(
    client, project_id: int, start: datetime, end: datetime, max_pipelines: int
) -> PipelineHealth:
    health = PipelineHealth(
        project_id=project_id,
        period_start=start.isoformat(),
        period_end=end.isoformat(),
    )
    try:
        pipelines = await client._async_get_paginated(
            f"/projects/{project_id}/pipelines",
            params={
                "updated_after": start.isoformat(),
                "order_by": "updated_at",
                "sort": "desc",
            },
            per_page=100,
            max_pages=(max_pipelines // 100) + 1,
        )
    except Exception:
        return health

    pipelines = pipelines[:max_pipelines]
    if not pipelines:
        return health

    health.total_pipelines = len(pipelines)
    health.successful_pipelines = sum(1 for p in pipelines if p.get("status") == "success")
    health.failed_pipelines = sum(1 for p in pipelines if p.get("status") == "failed")
    health.skipped_pipelines = sum(1 for p in pipelines if p.get("status") == "skipped")
    health.success_rate = round(
        (health.successful_pipelines / health.total_pipelines * 100) if health.total_pipelines > 0 else 0.0, 1
    )

    durations: list[float] = []
    queue_durations: list[float] = []
    for p in pipelines:
        dur = p.get("duration")
        if dur is not None and dur > 0:
            durations.append(dur / 60)
        queued = p.get("queued_duration")
        if queued is not None and queued > 0:
            queue_durations.append(queued / 60)

    if durations:
        health.avg_duration_minutes = round(sum(durations) / len(durations), 1)
        health.p50_duration_minutes = round(median(durations), 1)
        sorted_d = sorted(durations)
        p90_idx = min(int(len(sorted_d) * 0.9), len(sorted_d) - 1)
        health.p90_duration_minutes = round(sorted_d[p90_idx], 1)
    if queue_durations:
        health.avg_queue_minutes = round(sum(queue_durations) / len(queue_durations), 1)

    # Failure reason analysis (sample up to 20 failed pipelines)
    failure_reasons: dict[str, int] = {}
    if health.failed_pipelines > 0:
        failed = [p for p in pipelines if p.get("status") == "failed"][:20]
        sem = asyncio.Semaphore(10)

        async def _get_failure_reasons(pipeline: dict) -> dict[str, int]:
            async with sem:
                reasons: dict[str, int] = {}
                try:
                    jobs = await client._async_get_paginated(
                        f"/projects/{project_id}/pipelines/{pipeline['id']}/jobs",
                        params={"scope[]": "failed"},
                        per_page=100,
                        max_pages=1,
                    )
                    for job in jobs:
                        reason = job.get("failure_reason")
                        if reason:
                            reasons[reason] = reasons.get(reason, 0) + 1
                except Exception:
                    pass
                return reasons

        reason_results = await asyncio.gather(*[_get_failure_reasons(p) for p in failed])
        for rd in reason_results:
            for reason, count in rd.items():
                failure_reasons[reason] = failure_reasons.get(reason, 0) + count

    health.failure_reasons = failure_reasons
    health.flaky_rate = _detect_flaky_pipelines(pipelines)
    health.health_score = _calc_pipeline_health_score(health)
    return health


async def _analyze_job_coverage(
    client, project_id: int, start: datetime, end: datetime, max_pipelines: int
) -> JobCoverage:
    coverage = JobCoverage(project_id=project_id)
    try:
        pipelines = await client._async_get_paginated(
            f"/projects/{project_id}/pipelines",
            params={"updated_after": start.isoformat(), "order_by": "updated_at", "sort": "desc"},
            per_page=50,
            max_pages=1,
        )
    except Exception:
        return coverage

    pipeline_ids = [p["id"] for p in pipelines[: min(max_pipelines, 20)]]
    if not pipeline_ids:
        return coverage

    sem = asyncio.Semaphore(10)

    async def _get_jobs(pid: int) -> list[dict]:
        async with sem:
            try:
                return await client._async_get_paginated(
                    f"/projects/{project_id}/pipelines/{pid}/jobs",
                    per_page=100,
                    max_pages=1,
                )
            except Exception:
                return []

    job_results = await asyncio.gather(*[_get_jobs(pid) for pid in pipeline_ids])
    all_jobs: list[dict] = [job for jobs in job_results for job in jobs]

    all_stages: set[str] = set()
    stage_job_counts: dict[str, int] = {}
    all_job_names: set[str] = set()

    for job in all_jobs:
        stage = job.get("stage", "unknown")
        all_stages.add(stage)
        stage_job_counts[stage] = stage_job_counts.get(stage, 0) + 1
        all_job_names.add(job.get("name", ""))

    coverage.stages = sorted(all_stages)
    coverage.stage_job_counts = stage_job_counts

    recommended = {"build", "test", "lint", "deploy", "security"}
    coverage.missing_recommended_stages = sorted(recommended - all_stages)
    coverage.test_enabled = any("test" in s.lower() for s in all_stages) or any(
        "test" in n.lower() for n in all_job_names
    )
    coverage.lint_enabled = any("lint" in s.lower() for s in all_stages) or any(
        n.lower() in ("lint", "rubocop", "eslint", "ruff", "flake8") for n in all_job_names
    )
    coverage.security_scan_enabled = any("security" in s.lower() for s in all_stages) or any(
        any(kw in n.lower() for kw in ("sast", "dast", "security")) for n in all_job_names
    )
    if recommended:
        coverage.coverage_percentage = round((len(recommended & all_stages) / len(recommended)) * 100, 1)

    return coverage


async def _detect_ci_tools(client, project_id: int) -> ToolDetection:
    tools = ToolDetection(project_id=project_id)
    ci_content: str | None = None

    for ref in ("main", "master", "develop"):
        try:
            data = await client._async_get(
                f"/projects/{project_id}/repository/files/.gitlab-ci.yml",
                params={"ref": ref},
            )
            if data and isinstance(data, dict):
                ci_content = base64.b64decode(data.get("content", "")).decode("utf-8", errors="replace")
                tools.ci_config_path = ".gitlab-ci.yml"
                break
        except Exception:
            continue

    if not ci_content:
        return tools

    ci_lower = ci_content.lower()

    test_patterns = {
        "pytest": r"pytest|py\.test",
        "jest": r"\bjest\b",
        "rspec": r"\brspec\b",
        "mocha": r"\bmocha\b",
        "unittest": r"unittest",
        "go test": r"go test",
        "phpunit": r"\bphpunit\b",
        "cypress": r"\bcypress\b",
        "playwright": r"\bplaywright\b",
    }
    tools.test_frameworks = sorted(n for n, p in test_patterns.items() if re.search(p, ci_lower))

    linter_patterns = {
        "ruff": r"\bruff\b",
        "eslint": r"\beslint\b",
        "rubocop": r"\brubocop\b",
        "flake8": r"\bflake8\b",
        "pylint": r"\bpylint\b",
        "black": r"\bblack\b",
        "prettier": r"\bprettier\b",
        "mypy": r"\bmypy\b",
        "clippy": r"\bclippy\b",
        "golangci-lint": r"\bgolangci-lint\b",
    }
    tools.linters = sorted(n for n, p in linter_patterns.items() if re.search(p, ci_lower))

    formatter_patterns = {
        "black": r"\bblack\b",
        "prettier": r"\bprettier\b",
        "isort": r"\bisort\b",
        "rustfmt": r"\brustfmt\b",
        "gofmt": r"\bgofmt\b",
    }
    tools.formatters = sorted(n for n, p in formatter_patterns.items() if re.search(p, ci_lower))

    deploy_patterns = {
        "docker": r"\bdocker\b",
        "kubectl": r"\bkubectl\b",
        "terraform": r"\bterraform\b",
        "ansible": r"\bansible\b",
        "helm": r"\bhelm\b",
        "aws": r"\baws\b",
        "gcloud": r"\bgcloud\b",
        "azure": r"\bazure\b",
        "heroku": r"\bheroku\b",
        "ssh": r"\bssh\b",
    }
    tools.deploy_tools = sorted(n for n, p in deploy_patterns.items() if re.search(p, ci_lower))

    lang_patterns = {
        "python": r"python|pip|poetry|pipenv",
        "node": r"npm|yarn|pnpm|node",
        "ruby": r"ruby|gem|bundler",
        "java": r"\bjava\b|mvn|gradle",
        "go": r"\bgo\b|golang",
        "rust": r"\bcargo\b|rustc",
        "php": r"\bphp\b|composer",
        "dotnet": r"\bdotnet\b|nuget",
    }
    tools.languages = sorted(n for n, p in lang_patterns.items() if re.search(p, ci_lower))
    tools.has_docker = "docker" in tools.deploy_tools
    tools.has_kubernetes = any(k in tools.deploy_tools for k in ("kubectl", "helm"))
    return tools


def _detect_flaky_pipelines(pipelines: list[dict]) -> float:
    if len(pipelines) < 4:
        return 0.0
    ref_results: dict[str, list[str]] = {}
    for p in pipelines:
        ref = p.get("ref", "")
        status = p.get("status", "")
        if ref and status in ("success", "failed"):
            ref_results.setdefault(ref, []).append(status)
    flaky = sum(
        1
        for statuses in ref_results.values()
        if len(statuses) >= 3 and sum(1 for i in range(1, len(statuses)) if statuses[i] != statuses[i - 1]) >= 2
    )
    return round((flaky / max(len(ref_results), 1)) * 100, 1)


def _calc_pipeline_health_score(health: PipelineHealth) -> float:
    score = 50.0 + (health.success_rate / 100) * 30
    if health.avg_duration_minutes > 0:
        score += max(0, 10 - (health.avg_duration_minutes / 10))
    score -= min(health.flaky_rate, 10)
    return round(max(0, min(100, score)), 1)


def _calc_overall_score(pipeline_health: PipelineHealth, job_coverage: JobCoverage, tools: ToolDetection) -> float:
    score = pipeline_health.health_score * 0.4
    score += (job_coverage.coverage_percentage or 0) * 0.3
    tool_score = 0.0
    if tools.test_frameworks:
        tool_score += 30
    if tools.linters:
        tool_score += 25
    if tools.formatters:
        tool_score += 15
    if job_coverage.security_scan_enabled:
        tool_score += 15
    if tools.has_docker:
        tool_score += 15
    score += tool_score * 0.3
    return round(max(0, min(100, score)), 1)


def _generate_recommendations(
    pipeline_health: PipelineHealth, job_coverage: JobCoverage, tools: ToolDetection
) -> list[str]:
    recs: list[str] = []
    if pipeline_health.success_rate < 80:
        recs.append(f"Pipeline success rate is {pipeline_health.success_rate}%. Investigate frequent failures.")
    if pipeline_health.flaky_rate > 10:
        recs.append(f"Flaky pipeline rate is {pipeline_health.flaky_rate}%. Identify and fix flaky tests.")
    if pipeline_health.avg_queue_minutes > 5:
        recs.append(f"Average queue time is {pipeline_health.avg_queue_minutes}min. Consider adding more runners.")
    if job_coverage.missing_recommended_stages:
        recs.append(f"Missing CI stages: {', '.join(job_coverage.missing_recommended_stages)}.")
    if not tools.test_frameworks:
        recs.append("No test framework detected. Add automated testing.")
    if not tools.linters:
        recs.append("No linter detected. Add code quality checks.")
    if not job_coverage.security_scan_enabled:
        recs.append("No security scanning detected. Enable SAST/DAST.")
    return recs


async def ci_analysis_async(
    client,
    project_id: int,
    *,
    days: int = 30,
    max_pipelines: int = 100,
) -> CIAnalysisResult:
    """
    Comprehensive CI/CD analysis for a project.
    Adapted from glabflow a7 ProjectsAPI.ci_analysis.

    Returns pipeline health (success rate, durations, flaky rate),
    job coverage (stages present/missing, test/lint/security enabled),
    CI tool detection (frameworks, linters, deploy tools from .gitlab-ci.yml),
    an overall score (0-100), and actionable recommendations.
    """
    end = datetime.now(UTC)
    start = end - timedelta(days=days)

    pipeline_health, job_coverage, tools = await asyncio.gather(
        _analyze_pipeline_health(client, project_id, start, end, max_pipelines),
        _analyze_job_coverage(client, project_id, start, end, max_pipelines),
        _detect_ci_tools(client, project_id),
    )

    return CIAnalysisResult(
        project_id=project_id,
        period_start=start.isoformat(),
        period_end=end.isoformat(),
        pipeline_health=pipeline_health,
        job_coverage=job_coverage,
        tools=tools,
        overall_score=_calc_overall_score(pipeline_health, job_coverage, tools),
        recommendations=_generate_recommendations(pipeline_health, job_coverage, tools),
    )
