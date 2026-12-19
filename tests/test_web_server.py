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


if __name__ == '__main__':
    unittest.main()
