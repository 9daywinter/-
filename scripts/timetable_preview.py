# -*- coding: utf-8 -*-
"""Strict, offline inspection for the visual timetable importer.

The legacy CLI parser remains available. The preview identifies ambiguous data
before using the existing detail parser, cleaner and Android JSON contract.
"""
from dataclasses import dataclass, field
import io
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile

from import_timetable import (
    SLOT_COUNT, _docx_tables, _xlsx_grid, _parse_detail, clean_course,
    make_timetable_payload,
)

DAYS = "一二三四五六日"
DAY_RE = re.compile(r"^(?:星期|周)([一二三四五六日天])(?:\s|[（(]|$)")
ROW_RE = re.compile(r"^第\s*(\d+)\s*节")
WEEK_ATOM = r"\d+\s*(?:[-－—–~～至]\s*\d+\s*)?周?(?:\s*[(（]\s*[单双]\s*周?\s*[)）])?"
WEEK_PREFIX = re.compile(rf"^\s*({WEEK_ATOM}(?:\s*[,，、]\s*{WEEK_ATOM})*)")
WEEK_TOKEN = re.compile(
    r"\s*(\d+)\s*(?:[-－—–~～至]\s*(\d+)\s*)?周?"
    r"(?:\s*[(（]\s*([单双])\s*周?\s*[)）])?\s*"
)
SLOT_RE = re.compile(
    r"第\s*(\d+)\s*(?:节\s*(?:[-－—–~～至]\s*第?\s*(\d+)\s*节)?"
    r"|[-－—–~～至]\s*第?\s*(\d+)\s*节)"
)


@dataclass(frozen=True)
class Issue:
    level: str
    where: str
    detail: str


@dataclass
class PreviewReport:
    total: int
    source: str = ""
    courses: list[dict] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    def issue(self, level, where, detail):
        self.issues.append(Issue(level, where, detail))

    @property
    def errors(self):
        return [i for i in self.issues if i.level == "错误"]

    @property
    def warnings(self):
        return [i for i in self.issues if i.level == "提醒"]

    @property
    def exportable(self):
        return bool(self.courses) and not self.errors

    def json_text(self):
        if not self.exportable:
            raise ValueError("存在阻止导出的错误，或没有有效课程。请先修正原文件并重新预览。")
        return json.dumps(make_timetable_payload(self.courses, self.total), ensure_ascii=False, indent=2)


def _snippet(value):
    return " / ".join(str(value or "").splitlines())[:180]


def _cell(rows, row, col):
    return str(rows[row][col] or "").strip() if col < len(rows[row]) else ""


def _headers(rows):
    for ri, cells in enumerate(rows[:8]):
        columns = {}
        for ci, value in enumerate(cells):
            text = str(value or "").strip()
            m = DAY_RE.match(text)
            if m:
                day = 7 if m.group(1) in "日天" else DAYS.index(m.group(1)) + 1
                columns[ci] = day
        if len(columns) >= 2:
            return ri, columns
    return None, {}


def _strict_detail(name, detail, day, total):
    if not name or not re.sub(r"\[[^\]]*\]", "", name).strip():
        raise ValueError("缺少课程名称")
    prefix = WEEK_PREFIX.match(detail)
    if not prefix or "周" not in prefix.group(1):
        raise ValueError("周次格式无法确认；请使用如 1-16周、1-15周(单周)、3周,6周")
    week_text = prefix.group(1)
    weeks = set()
    for part in re.split(r"[,，、]", week_text):
        m = WEEK_TOKEN.fullmatch(part)
        if not m:
            raise ValueError(f"不能识别周次「{part}」")
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        if not 1 <= lo <= hi <= total:
            raise ValueError(f"周次 {lo}–{hi} 超出 1–{total} 或逆序；不会裁剪或猜测")
        weeks.update(w for w in range(lo, hi + 1)
                     if not m.group(3) or (w % 2 == (1 if m.group(3) == "单" else 0)))
    if not weeks:
        raise ValueError("周次无有效教学周")
    rest = detail[prefix.end():].strip()
    if re.match(r"^[,，、~～－—–至\d(（]|^[单双]周", rest):
        raise ValueError("周次后仍有无法确认的字符")
    sm = SLOT_RE.search(rest)
    if not sm:
        raise ValueError("没有可确认的节次；请使用如 第1节-第2节 或 第1-2节")
    s, e = int(sm.group(1)), int(sm.group(2) or sm.group(3) or sm.group(1))
    if not 1 <= s <= e <= SLOT_COUNT:
        raise ValueError(f"节次 {s}–{e} 超出 1–{SLOT_COUNT} 或逆序；不会裁剪")
    teacher, location = rest[:sm.start()].strip(" /"), rest[sm.end():].strip()
    if re.match(r"^\s*[-－—–~～至]\s*第?\s*\d", location):
        raise ValueError("节次范围格式不完整")
    if SLOT_RE.search(location):
        raise ValueError("同一行出现多个节次区间，无法确认对应地点")
    normalized = ",".join(f"{w}周" for w in sorted(weeks))
    normalized += f" /{teacher} 第{s}节-第{e}节 {location}"
    raw = _parse_detail(name, normalized, day)
    # Validate the exact parser result before handing it to the shared cleaner.
    if (raw["weeks"] != sorted(weeks) or raw["start_slot"] != s or raw["end_slot"] != e
            or raw["teacher"] != teacher or raw["location"] != location):
        raise ValueError("解析结果与明确周次、节次、教师或地点不一致")
    for key, maximum, label in (("name", 60, "课程名称"), ("teacher", 30, "教师"), ("location", 60, "地点")):
        if len(raw[key]) > maximum:
            raise ValueError(f"{label}超过 App 的 {maximum} 字符上限；不会截断")
    return clean_course(raw, total)


def _parse_cell_strict(report, content, day, row_slot, where):
    pending = None
    result = []
    for line in (x.strip() for x in content.splitlines() if x.strip()):
        if "[公式没有缓存结果]" in line or "[Excel 单元格错误：" in line:
            report.issue("错误", where, f"单元格结果不可用：{_snippet(line)}")
            continue
        detail = bool(SLOT_RE.search(line) or re.match(r"^(?:第\s*)?\d+.*周", line))
        if detail:
            if pending is None:
                report.issue("错误", where, f"详情没有对应课名：{_snippet(line)}")
                continue
            try:
                course = _strict_detail(pending, line, day, report.total)
            except (ValueError, RuntimeError) as exc:
                report.issue("错误", where, f"{pending}：{exc}；原内容 {_snippet(line)}")
                pending = None
                continue
            if row_slot != course["start_slot"]:
                report.issue("错误", where, f"{course['name']} 的详情为第 {course['start_slot']} 节，所在行却是第 {row_slot} 节。请核对原表。")
                pending = None
                continue
            if not course["teacher"] or not course["location"]:
                report.issue("提醒", where, f"{course['name']} 缺少教师或地点，保留空白。")
            result.append(course)
            pending = None
        else:
            if pending is not None:
                report.issue("错误", where, f"未配对的课名/未知文本：{_snippet(pending)}")
            pending = line
    if pending is not None:
        report.issue("错误", where, f"未识别课程详情：{_snippet(pending)}")
    return result


def inspect_bytes(data, total):
    if not isinstance(total, int) or isinstance(total, bool) or not 1 <= total <= 30:
        raise ValueError("总周数必须为 1–30 的整数，与手机 App 的学期设置一致")
    report = PreviewReport(total)
    if len(data) > 30 * 1024 * 1024 or not zipfile.is_zipfile(io.BytesIO(data)):
        raise ValueError("文件过大或不是合法 .docx / .xlsx 文件")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 80 * 1024 * 1024:
            raise ValueError("文件解压内容过大，请使用普通教务课表")
        names = z.namelist()
    if "word/document.xml" in names:
        candidates = []
        for index, (rows, merges) in enumerate(_docx_tables(data), 1):
            header, cols = _headers(rows)
            if header is not None:
                candidates.append((index, rows, merges, header, cols))
        if not candidates:
            report.issue("错误", "Word", "没有识别到带星期列的课表，请选择教务导出的表格文件。")
            return report
        if len(candidates) != 1:
            report.issue("错误", "Word", f"发现 {len(candidates)} 张疑似课表，无法自动决定；请另存仅包含目标课表的文件。")
            return report
        index, rows, merges, header, columns = candidates[0]
        report.source = f"Word · 第 {index} 张表格"
    elif "xl/workbook.xml" in names:
        rows, merges, sheet, sheet_count = _xlsx_grid(data)
        report.source = f"Excel · 当前工作表「{sheet}」"
        header, columns = _headers(rows)
        if sheet_count > 1:
            report.issue("提醒", report.source, f"共 {sheet_count} 张工作表，仅读取保存时活动的工作表；请确认目标页。")
        if header is None:
            report.issue("错误", report.source, "当前工作表没有识别到星期表头。请在 Excel 中选中目标课表后保存，或另存单页文件。")
            return report
    else:
        raise ValueError("只支持 .docx / .xlsx，不支持 .doc、.xls、图片或 PDF")
    if len(columns.values()) != len(set(columns.values())):
        report.issue("错误", "星期表头", "同一个星期出现在多列，无法判断哪列有效。")
        return report
    if 0 in columns:
        report.issue("错误", "星期表头", "第一列必须是节次列，不能同时作为星期列。")
        return report
    missing = set(range(1, 8)) - set(columns.values())
    if missing:
        report.issue("提醒", "星期表头", "未找到 " + "、".join("周" + DAYS[d-1] for d in sorted(missing)) + "，这些列在预览中保持空白。")
    for ri, a, b in merges:
        if ri > header and len([c for c in columns if a <= c <= b]) > 1:
            report.issue("错误", f"原表第 {ri+1} 行", "有跨多个星期列的合并单元格，无法确定课程属于哪天。")
    seen = set()
    for ri in range(header + 1, len(rows)):
        first = _cell(rows, ri, 0)
        row_match = ROW_RE.match(first)
        relevant = [(ci, day, _cell(rows, ri, ci)) for ci, day in columns.items() if _cell(rows, ri, ci)]
        if not row_match:
            if relevant:
                report.issue("提醒", f"原表第 {ri+1} 行", f"不在明确节次行中的内容未导入：{_snippet(first)} · {_snippet(' / '.join(v for _, _, v in relevant))}")
            elif first and "未排" in first:
                report.issue("提醒", f"原表第 {ri+1} 行", f"不含具体节次的区域未导入：{_snippet(first)}")
            continue
        slot = int(row_match.group(1))
        if not 1 <= slot <= SLOT_COUNT:
            if relevant:
                report.issue("错误", f"原表第 {ri+1} 行", f"所在行第 {slot} 节超出 App 的 1–{SLOT_COUNT} 节。")
            continue
        for ci, value in enumerate(rows[ri]):
            if ci != 0 and ci not in columns and str(value or "").strip():
                report.issue("提醒", f"原表第 {ri+1} 行第 {ci+1} 列", f"未映射到星期列的内容未导入：{_snippet(value)}")
        for ci, day, content in relevant:
            where = f"原表第 {ri+1} 行 · 周{DAYS[day-1]}"
            for course in _parse_cell_strict(report, content, day, slot, where):
                key = tuple(course[k] for k in ("name","teacher","location","day_of_week","start_slot","end_slot")) + (tuple(course["weeks"]),)
                if key in seen:
                    report.issue("提醒", where, f"完全相同的记录「{course['name']}」重复，只保留一条。")
                else:
                    seen.add(key)
                    report.courses.append(course)
    report.courses.sort(key=lambda c: (c["day_of_week"], c["start_slot"], c["end_slot"], c["name"]))
    for i, a in enumerate(report.courses):
        for b in report.courses[i+1:]:
            if b["day_of_week"] != a["day_of_week"]:
                break
            if b["start_slot"] > a["end_slot"]:
                break
            overlap = sorted(set(a["weeks"]) & set(b["weeks"]))
            if overlap:
                report.issue("提醒", f"周{DAYS[a['day_of_week']-1]}", f"「{a['name']}」与「{b['name']}」在 {weeks_text(overlap)} 节次重叠，均保留等待核对。")
    if not report.courses:
        report.issue("错误", report.source, "没有可导出的有效课程；请核对原文件。")
    return report


def inspect_file(path, total):
    src = Path(path)
    if src.suffix.lower() not in (".docx", ".xlsx"):
        raise ValueError("请选择 .docx 或 .xlsx 文件")
    if src.stat().st_size > 30 * 1024 * 1024:
        raise ValueError("文件超过 30 MB，请裁剪为普通课表")
    return inspect_bytes(src.read_bytes(), total)


def weeks_text(weeks):
    """Exact, compact ranges; never confuse alternating weeks with continuous weeks."""
    values = sorted(set(weeks))
    if not values:
        return "无"
    ranges, start, end = [], values[0], values[0]
    for w in values[1:]:
        if w == end + 1:
            end = w
        else:
            ranges.append(str(start) if start == end else f"{start}-{end}")
            start = end = w
    ranges.append(str(start) if start == end else f"{start}-{end}")
    return "、".join(ranges) + "周"


def save_json(path, text, overwrite=False):
    """Refuse existing paths by default; replace only after a confirmed overwrite."""
    target = Path(path)
    if not overwrite:
        with target.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=target.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(text)
        os.replace(tmp, target)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
