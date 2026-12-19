"""独立网页版：复用桌面版求解器，提供 JSON 与 Excel 接口。"""
from io import BytesIO
from itertools import combinations
from pathlib import Path

from flask import Flask, jsonify, request, send_file
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from algorithms import SOLVERS, verify_layout, week_layout, cp_available

app = Flask(__name__, static_folder='web_static', static_url_path='')
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024


@app.get('/')
def index():
    return app.send_static_file('index.html')


def solve(data):
    students = data.get('students', [])
    if not isinstance(students, list) or not students or len(students) > 200 or any(not isinstance(s, str) or not s.strip() or len(s) > 100 for s in students):
        raise ValueError('请输入 1–200 名有效学生。')
    students = [s.strip() for s in students]
    rows, cols = int(data.get('rows', 5)), int(data.get('cols', 8))
    if not 1 <= rows <= 20 or not 1 <= cols <= 20:
        raise ValueError('行数和列数须在 1–20 之间。')
    blocked = set(data.get('blocked', []))
    if any(type(i) is not int or i < 0 or i >= rows * cols for i in blocked):
        raise ValueError('禁用座位无效。')
    if len(students) > rows * cols - len(blocked):
        raise ValueError('学生人数超过可用座位数。')
    pairs = set()
    groups = data.get('groups', [])
    if not isinstance(groups, list) or len(groups) > 200:
        raise ValueError('规则组无效。')
    for group in groups:
        if not isinstance(group, list) or len(group) < 2 or any(type(i) is not int or i < 0 or i >= len(students) for i in group) or len(set(group)) != len(group):
            raise ValueError('规则组中的学生无效。')
        pairs.update(frozenset(pair) for pair in combinations(group, 2))
    algorithm = data.get('algorithm', 'TS')
    if algorithm not in SOLVERS:
        raise ValueError('未知算法。')
    row_shift, col_shift = int(data.get('rowShift', 0)), int(data.get('colShift', 0))
    weeks = int(data.get('weeks', 1))
    if not -20 <= row_shift <= 20 or not -20 <= col_shift <= 20 or not 1 <= weeks <= 12:
        raise ValueError('轮换参数无效。')
    solver = SOLVERS[algorithm](len(students), pairs, rows, cols, row_shift=row_shift, col_shift=col_shift, weeks=weeks, blocked_seats=blocked)
    solution = solver.to_physical_solution(solver.solve())
    layouts, conflicts = [], []
    for step in range(solver.weeks):
        layout = week_layout(solution, rows, cols, row_shift, col_shift, step, blocked_seats=blocked)
        layouts.append(layout)
        conflicts.append(verify_layout(layout, pairs, rows, cols))
    return {'students': students, 'rows': rows, 'cols': cols, 'blocked': sorted(blocked), 'layouts': layouts, 'conflicts': conflicts, 'infeasible': bool(getattr(solver, 'infeasible', False)), 'cpAvailable': cp_available() if algorithm == 'CPSAT' else None}


@app.post('/api/solve')
def api_solve():
    try:
        return jsonify(solve(request.get_json(force=True)))
    except (ValueError, TypeError, KeyError) as exc:
        return jsonify(error=str(exc)), 400


@app.post('/api/import')
def import_students():
    try:
        file = request.files['file']
        if not file.filename.lower().endswith('.xlsx'):
            raise ValueError('请上传 .xlsx 文件。')
        wb = load_workbook(file, read_only=True, data_only=True)
        sheet = wb.active
        rows = sheet.iter_rows(values_only=True)
        first = next(rows, None)
        if not first:
            raise ValueError('表格为空。')
        header = [str(v).strip() if v is not None else '' for v in first]
        column = header.index('姓名') if '姓名' in header else 0
        names = [] if '姓名' in header or header[0].lower() in ('name', '学生姓名') else [header[0]]
        for row in rows:
            if column < len(row) and row[column] is not None and str(row[column]).strip():
                names.append(str(row[column]).strip())
            if len(names) > 200:
                raise ValueError('最多导入 200 名学生。')
        wb.close()
        if not names:
            raise ValueError('没有找到学生姓名。')
        return jsonify(students=names)
    except Exception as exc:
        return jsonify(error=f'导入失败：{exc}'), 400


@app.post('/api/export')
def export():
    try:
        data = request.get_json(force=True)
        students, layouts = data['students'], data['layouts']
        rows, cols = int(data['rows']), int(data['cols'])
        if not (1 <= rows <= 20 and 1 <= cols <= 20 and 1 <= len(layouts) <= 12 and len(students) <= 200):
            raise ValueError('数据范围无效')
        wb = Workbook()
        for week, layout in enumerate(layouts):
            if len(layout) != rows * cols or any(type(i) is not int or i < -1 or i >= len(students) for i in layout):
                raise ValueError('座位数据无效')
            ws = wb.active if week == 0 else wb.create_sheet()
            ws.title = f'第{week + 1}周'
            ws.append([''] + [f'第{i+1}列' for i in range(cols)])
            for r in range(rows):
                # 避免姓名以公式形式被 Excel 执行
                ws.append([f'第{r+1}排'] + [("'" + students[i] if students[i].startswith(('=', '+', '-', '@')) else students[i]) if i >= 0 else '空位' for i in layout[r*cols:(r+1)*cols]])
            for column in ws.columns:
                ws.column_dimensions[column[0].column_letter].width = 16
                for cell in column:
                    cell.alignment = Alignment(horizontal='center', vertical='center')
            for cell in ws[1]:
                cell.fill = PatternFill('solid', fgColor='DCECE6')
                cell.font = Font(bold=True)
        output = BytesIO()
        wb.save(output)
        output.seek(0)
        return send_file(output, as_attachment=True, download_name='seating.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        return jsonify(error=f'导出失败：{exc}'), 400


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8501)
