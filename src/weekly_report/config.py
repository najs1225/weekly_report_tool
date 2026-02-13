from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml

from .models import (
    AppConfig,
    CellAddress,
    CollectConfig,
    LlmConfig,
    ProjectConfig,
    RepoConfig,
    ReportConfig,
    SummarizeConfig,
)


WINDOWS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")


def _require(data: dict[str, Any], key: str) -> Any:
    if key not in data:
        raise ValueError(f"Missing required config key: {key}")
    return data[key]


def _to_path(raw: str, base_dir: Path) -> Path:
    expanded = os.path.expanduser(os.path.expandvars(raw))

    if os.name != "nt" and WINDOWS_PATH_RE.match(expanded):
        drive = expanded[0].lower()
        rest = expanded[2:].replace("\\", "/").lstrip("/")
        return Path(f"/mnt/{drive}/{rest}")

    path = Path(expanded)
    if not path.is_absolute():
        path = (base_dir / path).resolve()
    return path


def _parse_cell(data: dict[str, Any], key: str) -> CellAddress:
    cell_data = _require(data, key)
    row = int(_require(cell_data, "row"))
    col = int(_require(cell_data, "col"))
    if row < 1 or col < 1:
        raise ValueError(f"{key} row/col must be >= 1")
    return CellAddress(row=row, col=col)


def load_config(config_path: Path) -> AppConfig:
    raw_data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, dict):
        raise ValueError("Config root must be a mapping")

    base_dir = config_path.parent

    report_data = _require(raw_data, "report")
    collect_data = raw_data.get("collect", {})
    summarize_data = raw_data.get("summarize", {})
    llm_data = raw_data.get("llm", {})
    projects_data = _require(raw_data, "projects")

    report_cfg = ReportConfig(
        template_path=_to_path(str(_require(report_data, "template_path")), base_dir),
        output_dir=_to_path(str(_require(report_data, "output_dir")), base_dir),
        output_name_pattern=str(report_data.get("output_name_pattern", "주간업무보고_{date}.docx")),
        timezone_name=str(report_data.get("timezone", "Asia/Seoul")),
        title_prefix=str(report_data.get("title_prefix", "주간 업무 보고")),
        owner_tag=str(report_data.get("owner_tag", "(나지선)")),
        team_line=str(_require(report_data, "team_line")),
        table_index=int(report_data.get("table_index", 0)),
        this_week_cell=_parse_cell(report_data, "this_week_cell"),
        next_week_cell=_parse_cell(report_data, "next_week_cell"),
    )

    collect_cfg = CollectConfig(
        include_merges=bool(collect_data.get("include_merges", False)),
        default_branch=str(collect_data.get("branch", "HEAD")),
        author_names=[str(item).strip() for item in collect_data.get("authors", {}).get("names", []) if str(item).strip()],
        author_emails=[str(item).strip() for item in collect_data.get("authors", {}).get("emails", []) if str(item).strip()],
    )

    summarize_cfg = SummarizeConfig(
        max_items_per_project=int(summarize_data.get("max_items_per_project", 8)),
        done_keywords=list(summarize_data.get("status_keywords", {}).get("done", [])),
        in_progress_keywords=list(summarize_data.get("status_keywords", {}).get("in_progress", [])),
    )

    llm_cfg = LlmConfig(
        enabled=bool(llm_data.get("enabled", False)),
        api_key_env=str(llm_data.get("api_key_env", "OPENAI_API_KEY")),
        base_url=str(llm_data.get("base_url", "https://api.openai.com/v1/chat/completions")),
        model=str(llm_data.get("model", "gpt-4o-mini")),
        temperature=float(llm_data.get("temperature", 0.2)),
        timeout_sec=int(llm_data.get("timeout_sec", 60)),
    )

    project_cfgs: list[ProjectConfig] = []
    if not isinstance(projects_data, list) or not projects_data:
        raise ValueError("projects must be a non-empty list")

    for project_data in projects_data:
        if not isinstance(project_data, dict):
            raise ValueError("Each project must be a mapping")

        repos_data = _require(project_data, "repos")
        if not isinstance(repos_data, list) or not repos_data:
            raise ValueError(f"Project '{project_data.get('name', '<unknown>')}' repos must be non-empty list")

        repo_cfgs: list[RepoConfig] = []
        for repo_data in repos_data:
            if not isinstance(repo_data, dict):
                raise ValueError("Each repo must be a mapping")

            repo_cfgs.append(
                RepoConfig(
                    name=str(_require(repo_data, "name")),
                    path=_to_path(str(_require(repo_data, "path")), base_dir),
                    branch=str(repo_data["branch"]) if "branch" in repo_data else None,
                )
            )

        project_cfgs.append(
            ProjectConfig(
                name=str(_require(project_data, "name")),
                repos=repo_cfgs,
                branch=str(project_data["branch"]) if "branch" in project_data else None,
            )
        )

    return AppConfig(
        report=report_cfg,
        collect=collect_cfg,
        summarize=summarize_cfg,
        llm=llm_cfg,
        projects=project_cfgs,
    )
