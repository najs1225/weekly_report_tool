from __future__ import annotations

import json
import os
import re
from collections import OrderedDict
from dataclasses import asdict
from typing import Any

import requests

from .models import AppConfig, CommitEntry, ProjectSummary, ReportError


CONVENTIONAL_PREFIX_RE = re.compile(
    r"^(feat|fix|docs|refactor|chore|style|test|ci|build|perf)(\([^)]+\))?!?:\s*",
    flags=re.IGNORECASE,
)
SIMPLE_PREFIX_RE = re.compile(
    r"^(feat|fix|docs|refactor|chore|style|test|ci|build|perf)\s*:\s*",
    flags=re.IGNORECASE,
)
RESOLVE_PREFIX_RE = re.compile(r"^\s*(resolves?|refs?)\s*:?\s*", flags=re.IGNORECASE)
TICKET_RE = re.compile(r"\[[A-Z]{2,10}-\d+\]|\b[A-Z]{2,10}-\d+\b|#\d+")
SPACE_RE = re.compile(r"\s+")
PERCENT_RE = re.compile(r"(?<!\d)(\d{1,3})\s*%")
STATUS_PREFIX_RE = re.compile(r"^\[(완료|진행중(?:-\d{1,3}%)?)\]\s*")
RULEWORD_TOKEN_RE = re.compile(
    r"\b(?:revert|refactor|fix|feat|chore|docs|style|test|ci|build|perf)\b",
    flags=re.IGNORECASE,
)
REVERT_PREFIX_RE = re.compile(r"^\s*revert\b", flags=re.IGNORECASE)


def _ensure_style_ending(text: str) -> str:
    value = text.strip().rstrip(".!")
    if value.endswith(("함", "완료", "수정", "구현")):
        return value
    if value.endswith("됨"):
        return f"{value[:-1]}완료"
    return f"{value}함"


def _normalize_subject(subject: str) -> str:
    value = CONVENTIONAL_PREFIX_RE.sub("", subject.strip())
    value = SIMPLE_PREFIX_RE.sub("", value)
    value = STATUS_PREFIX_RE.sub("", value)
    value = value.replace("][", " ")
    value = value.replace("[", " ").replace("]", " ")
    value = TICKET_RE.sub("", value)
    value = RESOLVE_PREFIX_RE.sub("", value)
    value = RULEWORD_TOKEN_RE.sub(" ", value)
    value = value.replace('"', " ")
    value = value.strip(" -_:,;[]()")
    value = SPACE_RE.sub(" ", value).strip()

    if not value:
        return "세부 작업 반영함"

    if value.lower() in {"comment", "comments", "코멘트"}:
        return "주석 정리함"

    if value.lower().startswith("merge"):
        return "브랜치 병합 반영함"

    return _ensure_style_ending(value)


def _extract_percent(subject: str) -> int | None:
    match = PERCENT_RE.search(subject)
    if not match:
        return None
    pct = int(match.group(1))
    if pct < 0:
        return 0
    if pct > 100:
        return 100
    return pct


def _status_from_subject(subject: str, done_keywords: list[str], in_progress_keywords: list[str]) -> str:
    stripped = subject.strip()
    explicit = STATUS_PREFIX_RE.match(stripped)
    if explicit:
        return f"[{explicit.group(1)}]"

    pct = _extract_percent(stripped)
    if pct is not None:
        return f"[진행중-{pct}%]"

    lowered = stripped.lower()

    for keyword in in_progress_keywords:
        if keyword and keyword.lower() in lowered:
            return "[진행중]"

    for keyword in done_keywords:
        if keyword and keyword.lower() in lowered:
            return "[완료]"

    return "[완료]"


def _build_candidate_line(commit: CommitEntry, config: AppConfig) -> str | None:
    if REVERT_PREFIX_RE.match(commit.message):
        return None

    status = _status_from_subject(
        commit.message,
        config.summarize.done_keywords,
        config.summarize.in_progress_keywords,
    )
    action = _normalize_subject(commit.message)

    if action == "세부 작업 반영함":
        return None

    return f"{status} {action}"


def _strip_status(line: str) -> str:
    return STATUS_PREFIX_RE.sub("", line).strip()


def _build_default_summary(project_name: str, commits: list[CommitEntry], config: AppConfig) -> ProjectSummary:
    if not commits:
        return ProjectSummary(name=project_name, this_week_lines=[], next_week_lines=[])

    max_items = max(1, config.summarize.max_items_per_project)
    unique_lines: OrderedDict[str, None] = OrderedDict()

    for commit in commits:
        line = _build_candidate_line(commit, config)
        if line is None:
            continue
        unique_lines.setdefault(line, None)

    this_week_lines = list(unique_lines.keys())[:max_items]
    if not this_week_lines:
        return ProjectSummary(name=project_name, this_week_lines=[], next_week_lines=[])

    next_week_lines: list[str] = []
    for line in this_week_lines:
        if line.startswith("[진행중"):
            action = _strip_status(line)
            next_week_lines.append(f"[진행중] {action} 계속 진행 예정함")

    return ProjectSummary(name=project_name, this_week_lines=this_week_lines, next_week_lines=next_week_lines)


def _extract_json_payload(raw_text: str) -> dict[str, Any]:
    stripped = raw_text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped).strip()
        stripped = re.sub(r"```$", "", stripped).strip()
    return json.loads(stripped)


def _call_llm(
    candidates: list[dict[str, Any]],
    config: AppConfig,
) -> tuple[dict[str, ProjectSummary] | None, ReportError | None]:
    if not config.llm.enabled:
        return None, None

    api_key = os.getenv(config.llm.api_key_env, "").strip()
    if not api_key:
        return (
            None,
            ReportError(
                code="LLM_SKIPPED",
                message=f"LLM enabled but env var not set: {config.llm.api_key_env}",
                blocking=False,
            ),
        )

    messages = [
        {
            "role": "system",
            "content": (
                "너는 주간업무보고 요약기다. 반드시 한국어로만 응답하고 JSON만 반환한다. "
                "입력 데이터 외의 사실을 절대 추가하지 않는다."
            ),
        },
        {
            "role": "user",
            "content": (
                "아래 candidates를 프로젝트별로 요약해 JSON으로 반환해라. "
                "형식: {\"projects\":[{\"name\":\"...\",\"this_week\":[...],\"next_week\":[...]}]}\n"
                "규칙:\n"
                "1) 각 줄은 [완료], [진행중], [진행중-00%] 중 하나로 시작\n"
                "2) 문장 종결은 함/완료/수정/구현 중 하나\n"
                "3) 최대 프로젝트당 this_week 8개\n"
                "4) markdown 금지, JSON 이외 텍스트 금지\n"
                "5) commit 메시지에 없는 새 작업 생성 금지\n\n"
                f"candidates={json.dumps(candidates, ensure_ascii=False)}"
            ),
        },
    ]

    payload = {
        "model": config.llm.model,
        "temperature": config.llm.temperature,
        "messages": messages,
    }

    try:
        response = requests.post(
            config.llm.base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=config.llm.timeout_sec,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        parsed = _extract_json_payload(content)
    except Exception as exc:
        return (
            None,
            ReportError(
                code="LLM_ERROR",
                message=f"LLM summarize failed, fallback applied: {exc}",
                blocking=False,
            ),
        )

    result: dict[str, ProjectSummary] = {}

    try:
        projects = parsed.get("projects", [])
        for project in projects:
            name = str(project["name"])
            this_week_raw = [str(item) for item in project.get("this_week", [])]
            next_week_raw = [str(item) for item in project.get("next_week", [])]

            this_week = [_sanitize_line(item) for item in this_week_raw if item.strip()]
            next_week = [_sanitize_line(item) for item in next_week_raw if item.strip()]

            result[name] = ProjectSummary(name=name, this_week_lines=this_week, next_week_lines=next_week)
    except Exception as exc:
        return (
            None,
            ReportError(
                code="LLM_PARSE_ERROR",
                message=f"LLM parse failed, fallback applied: {exc}",
                blocking=False,
            ),
        )

    return result, None


def _sanitize_line(line: str) -> str:
    value = SPACE_RE.sub(" ", line.strip())
    if not value:
        return "[완료] 세부 작업 반영함"

    if not STATUS_PREFIX_RE.match(value):
        value = f"[완료] {value}"

    status = STATUS_PREFIX_RE.match(value)
    assert status is not None
    action = value[status.end() :].strip()
    action = _ensure_style_ending(action)
    return f"[{status.group(1)}] {action}"


def summarize_by_project(
    grouped_commits: dict[str, list[CommitEntry]],
    config: AppConfig,
) -> tuple[list[ProjectSummary], list[ReportError]]:
    errors: list[ReportError] = []

    candidates = []
    for project_name, commits in grouped_commits.items():
        candidate_lines = []
        for commit in commits:
            line = _build_candidate_line(commit, config)
            if line is None:
                continue
            candidate_lines.append(
                {
                    "repo": commit.repo_name,
                    "sha": commit.sha,
                    "author": commit.author,
                    "message": commit.message,
                    "candidate": line,
                }
            )
        candidates.append({"name": project_name, "lines": candidate_lines})

    llm_result, llm_error = _call_llm(candidates, config)
    if llm_error is not None:
        errors.append(llm_error)

    ordered_summaries: list[ProjectSummary] = []
    llm_result = llm_result or {}

    for project in config.projects:
        commits = grouped_commits.get(project.name, [])
        summary = llm_result.get(project.name)
        if summary is None:
            summary = _build_default_summary(project.name, commits, config)
        ordered_summaries.append(summary)

    # Include any extra key returned by LLM but not in config order.
    known_project_names = {summary.name for summary in ordered_summaries}
    for name, summary in llm_result.items():
        if name not in known_project_names:
            ordered_summaries.append(summary)

    return ordered_summaries, errors


def summaries_to_json_ready(summaries: list[ProjectSummary]) -> list[dict[str, Any]]:
    return [asdict(summary) for summary in summaries]
