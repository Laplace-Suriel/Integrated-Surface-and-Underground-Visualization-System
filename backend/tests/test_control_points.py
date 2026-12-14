import io
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from fastapi.testclient import TestClient
from backend.control_points import read_control_tables
from backend.main import create_app


def xlsx_fixture():
    """Minimal OOXML fixture with a title, reordered headers and a named point."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        archive.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        archive.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="控制点" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr('xl/worksheets/sheet1.xml', '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>导线控制点表</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>点名</t></is></c><c r="B2" t="inlineStr"><is><t>高程</t></is></c><c r="C2" t="inlineStr"><is><t>Y</t></is></c><c r="D2" t="inlineStr"><is><t>X</t></is></c></row><row r="3"><c r="A3" t="inlineStr"><is><t>001</t></is></c><c r="B3"><v>-12.5</v></c><c r="C3"><v>3400000.2</v></c><c r="D3"><v>500000.1</v></c></row></sheetData></worksheet>')
    return stream.getvalue()


class ControlPointTests(unittest.TestCase):
    def test_txt_encodings_delimiters_empty_values_and_quotes(self):
        for encoding in ['utf-8-sig', 'gb18030', 'utf-16']:
            data = '# 注释\n点名 X Y Z\nK01 500000 3400000 -25.5\n'.encode(encoding)
            table = read_control_tables('points.txt', data)
            self.assertEqual(table['sheets'][0]['rows'][1], ['K01', '500000', '3400000', '-25.5'])
        rows = read_control_tables('points.csv', b'ID,X,Y,Z\n"A,1",1,,3\n')['sheets'][0]['rows']
        self.assertEqual(rows[1], ['A,1', '1', '', '3'])

    def test_excel_reads_worksheet_and_preserves_coordinate_types(self):
        result = read_control_tables('points.xlsx', xlsx_fixture())
        self.assertEqual(result['sheets'][0]['name'], '控制点')
        self.assertEqual(result['sheets'][0]['rows'][2], ['001', -12.5, 3400000.2, 500000.1])

    def test_legacy_xls_reads_numeric_coordinates(self):
        def record(opcode, payload):
            return struct.pack('<HH', opcode, len(payload)) + payload
        # BIFF2 is a genuine legacy XLS format and requires no external fixture writer.
        payload = record(9, struct.pack('<HH', 2, 16))
        payload += record(4, struct.pack('<HH', 0, 0) + bytes(3) + bytes([2]) + b'K1')
        for column, value in [(1, 1.5), (2, 2.5), (3, -3.5)]:
            payload += record(3, struct.pack('<HH', 0, column) + bytes(3) + struct.pack('<d', value))
        payload += record(10, b'')
        self.assertEqual(read_control_tables('legacy.xls', payload)['sheets'][0]['rows'], [['K1', 1.5, 2.5, -3.5]])

    def test_api_returns_tables_and_rejects_empty_corrupt_and_unsupported_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with TestClient(create_app(root/'app.db', root/'default')) as client:
                for filename, data in [('points.xlsx', xlsx_fixture()), ('points.txt', b'K1 1 2 3\n')]:
                    response = client.post('/api/control-points/parse', files={'file': (filename, data)})
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertTrue(response.json()['sheets'])
                for filename, data in [('empty.txt', b''), ('empty.csv', b'\n'), ('broken.xlsx', b'bad'), ('broken.xls', b'bad'), ('not.pdf', b'bad')]:
                    response = client.post('/api/control-points/parse', files={'file': (filename, data)})
                    self.assertEqual(response.status_code, 400, response.text)
                self.assertEqual(client.get('/api/assets').json()['items'], [])

    def test_table_limits_are_explicit(self):
        with self.assertRaisesRegex(ValueError, '最多支持'):
            read_control_tables('large.txt', b'K1 1 2 3\n' * 10031)
        with self.assertRaisesRegex(ValueError, '列'):
            read_control_tables('wide.txt', (' '.join(['a'] * 65)).encode())


if __name__ == '__main__':
    unittest.main()
