from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from .bootstrap import init_config_file
from .config import load_config
from .docx_report import write_docx_report
from .git_collect import build_week_window, collect_weekly_commits
from .models import ProjectSummary, ReportError
from .summarize import summarize_by_project, summaries_to_json_ready
from .validator import validate_config


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect Mon-Fri git commits and generate weekly report DOCX",
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to YAML config file",
    )
    parser.add_argument(
        "--example-config",
        default="config.example.yaml",
        help="Path to example config used by --init",
    )
    parser.add_argument(
        "--as-of",
        required=False,
        help="Reference date (YYYY-MM-DD). Default: today in configured timezone",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not write DOCX. Print computed summary JSON",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Create config file from example (interactive wizard)",
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Validate config/template/repository paths",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force overwrite for --init",
    )
    return parser.parse_args()


def _as_of_date(raw_as_of: str | None, tz_name: str) -> date:
    if raw_as_of:
        return datetime.strptime(raw_as_of, "%Y-%m-%d").date()

    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo(tz_name)).date()


def _build_title(prefix: str, start_dt: datetime, end_dt: datetime) -> str:
    return f"{prefix} ({start_dt.month}월 {start_dt.day}일~ {end_dt.month}월 {end_dt.day}일)"


def _ensure_owner_tag(line: str, owner_tag: str) -> str:
    value = line.strip()
    if not value:
        return value
    tag = owner_tag.strip()
    if not tag:
        return value
    if value.endswith(tag):
        return value
    return f"{value} {tag}"


def _split_project_name(project_name: str) -> tuple[str, str | None]:
    parts = [part.strip() for part in re.split(r"\s*/\s*", project_name) if part.strip()]
    if not parts:
        value = project_name.strip()
        return value, None

    main = parts[0]
    sub = " / ".join(parts[1:]) if len(parts) > 1 else None
    return main, sub


def _compose_this_week_lines(summaries: list[ProjectSummary], owner_tag: str) -> list[tuple[str, int]]:
    lines: list[tuple[str, int]] = []
    current_main: str | None = None

    for summary in summaries:
        if not summary.this_week_lines:
            continue

        main, sub = _split_project_name(summary.name)

        if main != current_main:
            lines.append((main, 0))
            current_main = main

        if sub:
            lines.append((sub, 1))

        lines.append(("", 2))
        for line in summary.this_week_lines:
            lines.append((_ensure_owner_tag(line, owner_tag), 3))

    return lines


def _compose_next_week_lines(summaries: list[ProjectSummary], owner_tag: str) -> list[tuple[str, int]]:
    lines: list[tuple[str, int]] = []
    current_main: str | None = None

    for summary in summaries:
        if not summary.next_week_lines:
            continue

        main, sub = _split_project_name(summary.name)

        if main != current_main:
            lines.append((main, 0))
            current_main = main

        if sub:
            lines.append((sub, 1))

        lines.append(("", 2))
        for line in summary.next_week_lines:
            lines.append((_ensure_owner_tag(line, owner_tag), 3))

    return lines


def _print_errors(errors: list[ReportError]) -> None:
    for error in errors:
        level = "ERROR" if error.blocking else "WARN"
        print(f"[{level}] {error.code}: {error.message}", file=sys.stderr)


def run(argv: list[str] | None = None) -> int:
    if argv is not None:
        sys.argv = [sys.argv[0], *argv]

    args = _parse_args()
    config_path = Path(args.config).resolve()
    example_config_path = Path(args.example_config).resolve()

    if args.init:
        init_result = init_config_file(
            config_path=config_path,
            example_config_path=example_config_path,
            force=args.force,
        )
        if init_result != 0:
            return init_result
        if not args.check_config:
            return 0

    if not config_path.exists():
        print(f"[ERROR] CONFIG_NOT_FOUND: {config_path}", file=sys.stderr)
        return 1

    try:
        config = load_config(config_path)
    except Exception as exc:
        print(f"[ERROR] CONFIG_INVALID: {exc}", file=sys.stderr)
        return 1

    if args.check_config:
        issues = validate_config(config)
        if issues:
            _print_errors(issues)
        else:
            print("[INFO] CONFIG_CHECK_OK")
        return 1 if any(item.blocking for item in issues) else 0

    as_of = _as_of_date(args.as_of, config.report.timezone_name)
    start_dt, end_dt = build_week_window(as_of, config.report.timezone_name)
    title_text = _build_title(config.report.title_prefix, start_dt, end_dt)

    grouped_commits, collect_errors = collect_weekly_commits(config, start_dt, end_dt)
    if collect_errors:
        _print_errors(collect_errors)

    summaries, summarize_errors = summarize_by_project(grouped_commits, config)
    if summarize_errors:
        _print_errors(summarize_errors)

    this_week_lines = _compose_this_week_lines(summaries, config.report.owner_tag)
    next_week_lines = _compose_next_week_lines(summaries, config.report.owner_tag)

    output_name = config.report.output_name_pattern.format(date=end_dt.strftime("%Y%m%d"))
    output_path = config.report.output_dir / output_name

    if args.dry_run:
        payload = {
            "start": start_dt.isoformat(),
            "end": end_dt.isoformat(),
            "title": title_text,
            "output_path": str(output_path),
            "summaries": summaries_to_json_ready(summaries),
            "errors": [asdict(error) for error in [*collect_errors, *summarize_errors]],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        try:
            write_docx_report(
                report_cfg=config.report,
                title_text=title_text,
                this_week_lines=this_week_lines,
                next_week_lines=next_week_lines,
                output_path=output_path,
            )
            print(f"[INFO] Report generated: {output_path}")
        except Exception as exc:
            print(f"[ERROR] DOCX_WRITE_ERROR: {exc}", file=sys.stderr)
            return 1

    has_blocking = any(error.blocking for error in [*collect_errors, *summarize_errors])
    return 1 if has_blocking else 0


if __name__ == "__main__":
    raise SystemExit(run())
