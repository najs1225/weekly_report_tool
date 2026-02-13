from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import yaml


def _prompt(message: str, default: str) -> str:
    raw = input(f"{message} [{default}]: ").strip()
    return raw or default


def _prompt_csv(message: str, default_values: list[str]) -> list[str]:
    default_text = ", ".join(default_values)
    raw = input(f"{message} (comma-separated) [{default_text}]: ").strip()
    if not raw:
        return default_values
    return [item.strip() for item in raw.split(",") if item.strip()]


def _confirm(message: str, default_yes: bool = True) -> bool:
    suffix = "Y/n" if default_yes else "y/N"
    raw = input(f"{message} [{suffix}]: ").strip().lower()
    if not raw:
        return default_yes
    return raw in {"y", "yes"}


def _find_sourcetree_bookmarks() -> Path | None:
    if os.name == "nt":
        local_app_data = os.getenv("LOCALAPPDATA", "")
        if local_app_data:
            candidate = Path(local_app_data) / "Atlassian" / "SourceTree" / "bookmarks.xml"
            if candidate.exists():
                return candidate
        return None

    linux_candidates = sorted(Path("/mnt/c/Users").glob("*/AppData/Local/Atlassian/SourceTree/bookmarks.xml"))
    if linux_candidates:
        linux_candidates = sorted(linux_candidates, key=lambda item: item.stat().st_mtime, reverse=True)
        return linux_candidates[0]
    return None


def _parse_sourcetree_bookmarks(bookmarks_path: Path) -> list[dict[str, str]]:
    repos: list[dict[str, str]] = []

    root = ET.fromstring(bookmarks_path.read_text(encoding="utf-8"))
    for node in root.findall(".//TreeViewNode"):
        repo_type = (node.findtext("RepoType") or "").strip().lower()
        if repo_type != "git":
            continue

        name = (node.findtext("Name") or "").strip()
        path = (node.findtext("Path") or "").strip()
        if not name or not path:
            continue

        repos.append({"name": name, "path": path})

    return repos


def _default_output_pattern(user_name: str, fallback: str) -> str:
    safe_name = user_name.strip() or "작성자"
    return f"주간 업무 보고_{safe_name}_{{date}}.docx" if "{date}" in fallback else fallback


def _build_team_line(team: str, role: str, name: str) -> str:
    return f"팀명 : {team}   직위 : {role}       성명 : {name}"


def init_config_file(config_path: Path, example_config_path: Path, force: bool = False) -> int:
    if not example_config_path.exists():
        print(f"[ERROR] Example config not found: {example_config_path}", file=sys.stderr)
        return 1

    if config_path.exists() and not force:
        print(f"[ERROR] Config already exists: {config_path}", file=sys.stderr)
        print("[HINT] Use --force to overwrite.", file=sys.stderr)
        return 1

    raw = yaml.safe_load(example_config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        print("[ERROR] Invalid example config format", file=sys.stderr)
        return 1

    if not sys.stdin.isatty():
        config_path.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
        print(f"[INFO] Config created: {config_path}")
        print("[INFO] Non-interactive mode: copied from example config")
        return 0

    report = raw.setdefault("report", {})
    collect = raw.setdefault("collect", {})
    authors = collect.setdefault("authors", {})

    print("[INIT] 주간업무보고 설정 마법사")

    default_team_line = str(report.get("team_line", "팀명 : 팀명입력   직위 : 직위입력       성명 : 이름입력"))
    team_default = "팀명입력"
    role_default = "직위입력"
    name_default = "이름입력"

    if "팀명 :" in default_team_line and "직위 :" in default_team_line and "성명 :" in default_team_line:
        try:
            team_default = default_team_line.split("팀명 :", 1)[1].split("직위 :", 1)[0].strip() or team_default
            role_default = default_team_line.split("직위 :", 1)[1].split("성명 :", 1)[0].strip() or role_default
            name_default = default_team_line.split("성명 :", 1)[1].strip() or name_default
        except Exception:
            pass

    team = _prompt("팀명", team_default)
    role = _prompt("직위", role_default)
    name = _prompt("성명", name_default)
    report["team_line"] = _build_team_line(team, role, name)
    report["owner_tag"] = _prompt("업무 항목 후미 태그", str(report.get("owner_tag", f"({name})")))

    report["template_path"] = _prompt("템플릿 DOCX 경로", str(report.get("template_path", "")))
    report["output_dir"] = _prompt("출력 폴더 경로", str(report.get("output_dir", "")))
    report["output_name_pattern"] = _prompt(
        "출력 파일명 패턴",
        _default_output_pattern(name, str(report.get("output_name_pattern", "주간 업무 보고_작성자_{date}.docx"))),
    )

    current_names = [str(item) for item in authors.get("names", []) if str(item).strip()]
    current_emails = [str(item) for item in authors.get("emails", []) if str(item).strip()]
    authors["names"] = _prompt_csv("커밋 작성자 이름 필터", current_names or [name])
    authors["emails"] = _prompt_csv("커밋 작성자 이메일 필터", current_emails or ["your-email@example.com"])

    bookmarks_path = _find_sourcetree_bookmarks()
    if bookmarks_path and _confirm(f"SourceTree 북마크 자동 가져오기 사용 ({bookmarks_path})", default_yes=True):
        repo_items = _parse_sourcetree_bookmarks(bookmarks_path)
        if repo_items:
            raw["projects"] = [
                {
                    "name": item["name"],
                    "repos": [{"name": item["name"], "path": item["path"]}],
                }
                for item in repo_items
            ]
            print(f"[INFO] Imported {len(repo_items)} repositories from SourceTree bookmarks")
        else:
            print("[WARN] SourceTree bookmarks found but no Git repos parsed")

    config_path.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"[INFO] Config created: {config_path}")
    return 0
