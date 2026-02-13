from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(slots=True)
class CellAddress:
    row: int
    col: int


@dataclass(slots=True)
class RepoConfig:
    name: str
    path: Path
    branch: str | None = None


@dataclass(slots=True)
class ProjectConfig:
    name: str
    repos: list[RepoConfig] = field(default_factory=list)
    branch: str | None = None


@dataclass(slots=True)
class ReportConfig:
    template_path: Path
    output_dir: Path
    output_name_pattern: str
    timezone_name: str
    title_prefix: str
    owner_tag: str
    team_line: str
    table_index: int
    this_week_cell: CellAddress
    next_week_cell: CellAddress


@dataclass(slots=True)
class CollectConfig:
    include_merges: bool
    default_branch: str
    author_names: list[str] = field(default_factory=list)
    author_emails: list[str] = field(default_factory=list)


@dataclass(slots=True)
class SummarizeConfig:
    max_items_per_project: int
    done_keywords: list[str] = field(default_factory=list)
    in_progress_keywords: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LlmConfig:
    enabled: bool
    api_key_env: str
    base_url: str
    model: str
    temperature: float
    timeout_sec: int


@dataclass(slots=True)
class AppConfig:
    report: ReportConfig
    collect: CollectConfig
    summarize: SummarizeConfig
    llm: LlmConfig
    projects: list[ProjectConfig]

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.report.timezone_name)


@dataclass(slots=True)
class ReportError:
    code: str
    message: str
    blocking: bool = True


@dataclass(slots=True)
class CommitEntry:
    project_name: str
    repo_name: str
    sha: str
    author: str
    committed_at: datetime
    message: str


@dataclass(slots=True)
class ProjectSummary:
    name: str
    this_week_lines: list[str]
    next_week_lines: list[str]
