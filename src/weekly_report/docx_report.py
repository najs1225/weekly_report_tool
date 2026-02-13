from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Iterable

from docx import Document
from docx.text.paragraph import Paragraph

from .models import ReportConfig


def _replace_paragraph_text_preserve_runs(paragraph: Paragraph, text: str) -> None:
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
        return

    paragraph.add_run(text)


def _normalize_line_items(lines: Iterable[tuple[str, int] | str]) -> list[tuple[str, int]]:
    normalized: list[tuple[str, int]] = []

    for item in lines:
        if isinstance(item, tuple):
            text, level = item
            text_value = "" if text is None else str(text)
            level_value = int(level)

            if level_value < 0:
                level_value = 0

            if not text_value.strip():
                normalized.append(("", level_value))
                continue

            normalized.append((text_value.strip(), level_value))
        else:
            text_value = str(item).strip()
            level_value = 0
            if not text_value:
                continue
            normalized.append((text_value, level_value))

    return normalized


def _paragraph_level(paragraph: Paragraph) -> int | None:
    ppr = paragraph._p.pPr
    if ppr is None or ppr.numPr is None or ppr.numPr.ilvl is None:
        return None

    value = ppr.numPr.ilvl.val
    try:
        return int(str(value))
    except Exception:
        return None


def _choose_template(level_templates: dict[int, object], default_template, level: int):
    if level in level_templates:
        return level_templates[level]

    if not level_templates:
        return default_template

    available = sorted(level_templates.keys())
    lower = [item for item in available if item <= level]
    if lower:
        return level_templates[max(lower)]

    return level_templates[min(available)]


def _replace_cell_lines(cell, lines: list[tuple[str, int]] | list[str]) -> None:
    sanitized = _normalize_line_items(lines)
    if not sanitized:
        sanitized = [("", 0)]

    if not cell.paragraphs:
        cell.add_paragraph()

    template_paragraphs = list(cell.paragraphs)
    default_template = deepcopy(template_paragraphs[0]._element)

    level_templates: dict[int, object] = {}
    for paragraph in template_paragraphs:
        level = _paragraph_level(paragraph)
        if level is None:
            continue
        if level not in level_templates:
            level_templates[level] = deepcopy(paragraph._element)

    for existing in list(cell.paragraphs):
        existing._element.getparent().remove(existing._element)

    for _, level in sanitized:
        template_element = _choose_template(level_templates, default_template, level)
        cell._tc.append(deepcopy(template_element))

    for idx, (line, _) in enumerate(sanitized):
        _replace_paragraph_text_preserve_runs(cell.paragraphs[idx], line)


def _clear_cell_blank(cell) -> None:
    _replace_cell_lines(cell, [("", 0)])


def write_docx_report(
    report_cfg: ReportConfig,
    title_text: str,
    this_week_lines: list[tuple[str, int]],
    next_week_lines: list[tuple[str, int]],
    output_path: Path,
) -> None:
    document = Document(str(report_cfg.template_path))

    for paragraph in document.paragraphs:
        if report_cfg.title_prefix in paragraph.text:
            _replace_paragraph_text_preserve_runs(paragraph, title_text)
            break

    for paragraph in document.paragraphs:
        if "팀명" in paragraph.text and "성명" in paragraph.text:
            _replace_paragraph_text_preserve_runs(paragraph, report_cfg.team_line)
            break

    if report_cfg.table_index >= len(document.tables):
        raise ValueError(f"table_index out of range: {report_cfg.table_index}")

    table = document.tables[report_cfg.table_index]

    this_row = report_cfg.this_week_cell.row - 1
    this_col = report_cfg.this_week_cell.col - 1
    next_row = report_cfg.next_week_cell.row - 1
    next_col = report_cfg.next_week_cell.col - 1

    if this_row < 0 or this_col < 0 or next_row < 0 or next_col < 0:
        raise ValueError("Cell row/col must be >= 1")

    this_week_cell = table.cell(this_row, this_col)
    next_week_cell = table.cell(next_row, next_col)

    _replace_cell_lines(this_week_cell, this_week_lines)
    _replace_cell_lines(next_week_cell, next_week_lines)

    if len(table.rows) >= 4:
        try:
            _clear_cell_blank(table.cell(3, 1))
        except Exception:
            pass
        try:
            _clear_cell_blank(table.cell(3, 2))
        except Exception:
            pass

    output_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(output_path))
