from __future__ import annotations

from docx import Document
from git import InvalidGitRepositoryError, NoSuchPathError, Repo

from .models import AppConfig, ReportError


def _cell_exists(table, row_1based: int, col_1based: int) -> bool:
    row_index = row_1based - 1
    col_index = col_1based - 1
    if row_index < 0 or col_index < 0:
        return False
    if row_index >= len(table.rows):
        return False
    return col_index < len(table.rows[row_index].cells)


def validate_config(config: AppConfig) -> list[ReportError]:
    issues: list[ReportError] = []

    template_path = config.report.template_path
    if not template_path.exists():
        issues.append(
            ReportError(
                code="TEMPLATE_NOT_FOUND",
                message=f"template_path not found: {template_path}",
                blocking=True,
            )
        )
    else:
        try:
            document = Document(str(template_path))
            if config.report.table_index >= len(document.tables):
                issues.append(
                    ReportError(
                        code="TABLE_INDEX_INVALID",
                        message=(
                            f"table_index={config.report.table_index} out of range "
                            f"(tables={len(document.tables)})"
                        ),
                        blocking=True,
                    )
                )
            else:
                table = document.tables[config.report.table_index]
                if not _cell_exists(table, config.report.this_week_cell.row, config.report.this_week_cell.col):
                    issues.append(
                        ReportError(
                            code="THIS_WEEK_CELL_INVALID",
                            message=(
                                f"this_week_cell not found: "
                                f"row={config.report.this_week_cell.row}, col={config.report.this_week_cell.col}"
                            ),
                            blocking=True,
                        )
                    )
                if not _cell_exists(table, config.report.next_week_cell.row, config.report.next_week_cell.col):
                    issues.append(
                        ReportError(
                            code="NEXT_WEEK_CELL_INVALID",
                            message=(
                                f"next_week_cell not found: "
                                f"row={config.report.next_week_cell.row}, col={config.report.next_week_cell.col}"
                            ),
                            blocking=True,
                        )
                    )
        except Exception as exc:
            issues.append(
                ReportError(
                    code="TEMPLATE_READ_ERROR",
                    message=f"Failed to read template: {exc}",
                    blocking=True,
                )
            )

    try:
        config.report.output_dir.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        issues.append(
            ReportError(
                code="OUTPUT_DIR_INVALID",
                message=f"Failed to access/create output_dir: {exc}",
                blocking=True,
            )
        )

    if "{date}" not in config.report.output_name_pattern:
        issues.append(
            ReportError(
                code="OUTPUT_NAME_PATTERN_WARN",
                message="output_name_pattern does not include '{date}'",
                blocking=False,
            )
        )

    if not config.collect.author_names and not config.collect.author_emails:
        issues.append(
            ReportError(
                code="AUTHOR_FILTER_WARN",
                message="No author filter configured (all commit authors will be included)",
                blocking=False,
            )
        )

    for project in config.projects:
        for repo_cfg in project.repos:
            if not repo_cfg.path.exists():
                issues.append(
                    ReportError(
                        code="REPO_PATH_MISSING",
                        message=f"[{project.name}/{repo_cfg.name}] repo path not found: {repo_cfg.path}",
                        blocking=True,
                    )
                )
                continue

            try:
                Repo(repo_cfg.path)
            except (InvalidGitRepositoryError, NoSuchPathError):
                issues.append(
                    ReportError(
                        code="REPO_INVALID",
                        message=f"[{project.name}/{repo_cfg.name}] invalid git repository: {repo_cfg.path}",
                        blocking=True,
                    )
                )

    return issues
