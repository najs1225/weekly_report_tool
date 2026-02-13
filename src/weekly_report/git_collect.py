from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from git import InvalidGitRepositoryError, NoSuchPathError, Repo

from .models import AppConfig, CommitEntry, ReportError


def build_week_window(as_of: date, tz_name: str) -> tuple[datetime, datetime]:
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(tz_name)
    monday = as_of - timedelta(days=as_of.weekday())
    friday = monday + timedelta(days=4)
    start_dt = datetime.combine(monday, time.min, tzinfo=tz)
    end_dt = datetime.combine(friday, time.max, tzinfo=tz)
    return start_dt, end_dt


def _matches_author_filter(config: AppConfig, commit) -> bool:
    name_filters = [item.lower() for item in config.collect.author_names if item.strip()]
    email_filters = [item.lower() for item in config.collect.author_emails if item.strip()]

    if not name_filters and not email_filters:
        return True

    author_name = (getattr(commit.author, "name", "") or "").lower()
    author_email = (getattr(commit.author, "email", "") or "").lower()
    committer_name = (getattr(commit.committer, "name", "") or "").lower()
    committer_email = (getattr(commit.committer, "email", "") or "").lower()

    if name_filters and any(
        token in value
        for token in name_filters
        for value in (author_name, committer_name)
        if value
    ):
        return True

    if email_filters and any(
        token in value
        for token in email_filters
        for value in (author_email, committer_email)
        if value
    ):
        return True

    return False


def collect_weekly_commits(
    config: AppConfig,
    start_dt: datetime,
    end_dt: datetime,
) -> tuple[dict[str, list[CommitEntry]], list[ReportError]]:
    collected: dict[str, list[CommitEntry]] = defaultdict(list)
    errors: list[ReportError] = []

    for project in config.projects:
        for repo_cfg in project.repos:
            if not repo_cfg.path.exists():
                errors.append(
                    ReportError(
                        code="REPO_MISSING",
                        message=f"[{project.name}/{repo_cfg.name}] path not found: {repo_cfg.path}",
                        blocking=True,
                    )
                )
                continue

            try:
                repo = Repo(repo_cfg.path)
            except (InvalidGitRepositoryError, NoSuchPathError):
                errors.append(
                    ReportError(
                        code="INVALID_REPO",
                        message=f"[{project.name}/{repo_cfg.name}] invalid git repository: {repo_cfg.path}",
                        blocking=True,
                    )
                )
                continue

            branch = repo_cfg.branch or project.branch or config.collect.default_branch

            try:
                commit_iter = repo.iter_commits(
                    rev=branch,
                    since=start_dt.isoformat(),
                    until=end_dt.isoformat(),
                )
            except Exception as exc:  # pragma: no cover - Git internals vary by env
                errors.append(
                    ReportError(
                        code="GIT_QUERY_ERROR",
                        message=f"[{project.name}/{repo_cfg.name}] failed to read commits: {exc}",
                        blocking=True,
                    )
                )
                continue

            for commit in commit_iter:
                if not config.collect.include_merges and len(commit.parents) > 1:
                    continue

                committed_at = commit.committed_datetime
                if committed_at.tzinfo is None:
                    committed_at = committed_at.replace(tzinfo=timezone.utc)

                committed_local = committed_at.astimezone(start_dt.tzinfo)
                if committed_local < start_dt or committed_local > end_dt:
                    continue

                message = (commit.message or "").strip()
                if not message:
                    continue

                subject = message.splitlines()[0].strip()
                if not subject:
                    continue

                if not config.collect.include_merges and subject.lower().startswith("merged revision(s)"):
                    continue

                if not _matches_author_filter(config, commit):
                    continue

                collected[project.name].append(
                    CommitEntry(
                        project_name=project.name,
                        repo_name=repo_cfg.name,
                        sha=commit.hexsha[:8],
                        author=(commit.author.name or "unknown").strip(),
                        committed_at=committed_local,
                        message=subject,
                    )
                )

    for project_name in list(collected.keys()):
        collected[project_name] = sorted(collected[project_name], key=lambda item: item.committed_at)

    return dict(collected), errors
