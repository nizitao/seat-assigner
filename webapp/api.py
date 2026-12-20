"""HTTP 路由：排座求解、名单导入、座位表导出。"""

from __future__ import annotations

from flask import Blueprint, jsonify, request, send_file

from . import excel_io, seating

api = Blueprint("api", __name__, url_prefix="/api")


def _bad_request(exc: Exception) -> tuple:
    return jsonify(error=str(exc)), 400


@api.post("/solve")
def solve():
    """执行排座，返回各周座位布局与冲突。"""
    try:
        result = seating.solve(request.get_json(force=True))
        return jsonify(result)
    except (ValueError, TypeError, KeyError) as exc:
        return _bad_request(exc)


@api.post("/import")
def import_roster():
    """从上传的 .xlsx 解析学生名单。"""
    try:
        if "file" not in request.files:
            raise ValueError("请选择要导入的文件。")
        students = excel_io.import_students(request.files["file"])
        return jsonify(students=students)
    except Exception as exc:  # noqa: BLE001 —— 导入失败原因需要透传给用户
        return _bad_request(exc)


@api.post("/export")
def export():
    """把当前结果导出为多周 Excel 工作簿。"""
    try:
        output = excel_io.export_workbook(request.get_json(force=True))
        return send_file(
            output,
            as_attachment=True,
            download_name="seating.xlsx",
            mimetype=excel_io.EXPORT_MIME,
        )
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        return _bad_request(exc)
