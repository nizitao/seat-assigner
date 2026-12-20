"""Excel 名单导入与座位表导出。

导出时对以 ``=``、``+``、``-``、``@`` 开头的姓名加单引号前缀，
避免 Excel 把学生姓名当作公式执行（CSV 注入防护）。
"""

from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, List

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from werkzeug.datastructures import FileStorage

from .seating import MAX_STUDENTS

EXPORT_SHEET_COLOR = "DCECE6"
FORMULA_PREFIXES = ("=", "+", "-", "@")


def import_students(file: FileStorage) -> List[str]:
    """从上传的 .xlsx 中读取学生姓名（自动识别“姓名”列）。"""
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise ValueError("请上传 .xlsx 文件。")

    workbook = load_workbook(file, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        rows = sheet.iter_rows(values_only=True)
        first = next(rows, None)
        if not first:
            raise ValueError("表格为空。")

        header = [str(v).strip() if v is not None else "" for v in first]
        has_header = "姓名" in header or header[0].lower() in ("name", "学生姓名")
        column = header.index("姓名") if "姓名" in header else 0

        # 第一行不是表头时，它本身就是第一条数据
        names: List[str] = [] if has_header else [header[0]]
        for row in rows:
            if column < len(row) and row[column] is not None and str(row[column]).strip():
                names.append(str(row[column]).strip())
            if len(names) > MAX_STUDENTS:
                raise ValueError(f"最多导入 {MAX_STUDENTS} 名学生。")
        if not names:
            raise ValueError("没有找到学生姓名。")
        return names
    finally:
        workbook.close()


def _guard_formula(name: str) -> str:
    """姓名若以公式字符开头，加前缀使其作为纯文本保存。"""
    return "'" + name if name.startswith(FORMULA_PREFIXES) else name


def _write_sheet(sheet: Worksheet, students: List[str], layout: List[int], rows: int, cols: int) -> None:
    sheet.append([""] + [f"第{i + 1}列" for i in range(cols)])
    for r in range(rows):
        line = [f"第{r + 1}排"]
        for i in layout[r * cols : (r + 1) * cols]:
            line.append(_guard_formula(students[i]) if i >= 0 else "空位")
        sheet.append(line)

    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 16
        for cell in column:
            cell.alignment = Alignment(horizontal="center", vertical="center")
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor=EXPORT_SHEET_COLOR)
        cell.font = Font(bold=True)


def export_workbook(data: Dict[str, Any]) -> BytesIO:
    """把各周座位渲染成一个多工作表的 xlsx，返回可下载的字节流。"""
    students = data["students"]
    layouts = data["layouts"]
    rows, cols = int(data["rows"]), int(data["cols"])

    if not (1 <= rows <= 20 and 1 <= cols <= 20 and 1 <= len(layouts) <= 12 and len(students) <= 200):
        raise ValueError("数据范围无效")

    workbook = Workbook()
    for week, layout in enumerate(layouts):
        if len(layout) != rows * cols or any(
            type(i) is not int or i < -1 or i >= len(students) for i in layout
        ):
            raise ValueError("座位数据无效")
        sheet = workbook.active if week == 0 else workbook.create_sheet()
        sheet.title = f"第{week + 1}周"
        _write_sheet(sheet, students, layout, rows, cols)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


EXPORT_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
