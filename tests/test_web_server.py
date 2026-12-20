import unittest
from io import BytesIO
from openpyxl import Workbook, load_workbook
from web_server import app


class WebServerTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.data = dict(students=['同名', '同名', '小明', '小红'], rows=2, cols=3,
                         groups=[[0, 1]], blocked=[1], rowShift=1, weeks=2)

    def test_solve_rotation_and_export(self):
        response = self.client.post('/api/solve', json=self.data)
        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(len(result['layouts']), 2)
        for layout in result['layouts']:
            self.assertEqual(layout[1], -1)
            self.assertEqual(sorted(i for i in layout if i >= 0), list(range(4)))
        exported = self.client.post('/api/export', json=result)
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(load_workbook(BytesIO(exported.data)).sheetnames, ['第1周', '第2周'])

    def test_invalid_capacity_and_rule(self):
        self.data['blocked'] = [0, 1, 2]
        self.assertEqual(self.client.post('/api/solve', json=self.data).status_code, 400)
        self.data['blocked'] = []
        self.data['groups'] = [[0, 99]]
        self.assertEqual(self.client.post('/api/solve', json=self.data).status_code, 400)

    def test_import(self):
        book = Workbook()
        book.active.append(['学号', '姓名'])
        book.active.append([1, '张三'])
        file = BytesIO()
        book.save(file)
        file.seek(0)
        response = self.client.post('/api/import', data={'file': (file, 'names.xlsx')})
        self.assertEqual(response.get_json()['students'], ['张三'])

    def test_export_formula_is_not_executable(self):
        data = dict(students=['=1+1'], rows=1, cols=1, layouts=[[0]])
        response = self.client.post('/api/export', json=data)
        cell = load_workbook(BytesIO(response.data)).active['B2']
        self.assertEqual(cell.data_type, 's')

    def test_index_and_assets_are_served(self):
        index = self.client.get('/')
        try:
            self.assertEqual(index.status_code, 200)
            self.assertIn('座位计划', index.get_data(as_text=True))
        finally:
            index.close()
        for asset in ('/js/main.js', '/js/store.js', '/css/base.css', '/css/board.css'):
            response = self.client.get(asset)
            try:
                self.assertEqual(response.status_code, 200, asset)
            finally:
                response.close()

    def test_unknown_api_returns_json_404(self):
        response = self.client.get('/api/nope')
        self.assertEqual(response.status_code, 404)
        self.assertIn('error', response.get_json())

    def test_solve_reports_elapsed_time(self):
        response = self.client.post('/api/solve', json=self.data)
        self.assertIsInstance(response.get_json()['elapsedMs'], int)


if __name__ == '__main__':
    unittest.main()
