"""Read survey tables for column preview; source files are never executed or saved."""

import csv
from io import BytesIO, StringIO
import math
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile
from xml.etree.ElementTree import ParseError

from fastapi import APIRouter, File, HTTPException, UploadFile
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
import xlrd

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ROWS = 10000
MAX_COLUMNS = 64
MAX_SHEETS = 20


def table_rows(rows):
    result = []
    for row in rows:
        values = list(row)
        while values and (values[-1] is None or values[-1] == ''):
            values.pop()
        if not values or not any(str(value).strip() for value in values if value is not None):
            continue
        if len(values) > MAX_COLUMNS:
            raise ValueError(f'控制点表最多支持 {MAX_COLUMNS} 列，请只保留点名和坐标相关列。')
        normalized = []
        for value in values:
            if value is None or isinstance(value, float) and not math.isfinite(value):
                normalized.append('')
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                normalized.append(value)
            else:
                normalized.append(str(value).strip()[:500])
        result.append(normalized)
        if len(result) > MAX_ROWS + 30:
            raise ValueError(f'控制点表最多支持 {MAX_ROWS:,} 个点（另可包含 30 行表头）。')
    return result


def text_rows(payload):
    if payload.startswith((b'\xff\xfe', b'\xfe\xff')):
        text = payload.decode('utf-16')
    else:
        try:
            text = payload.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = payload.decode('gb18030')
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith(('#', '//'))]
    if not lines:
        return []
    # Keep quoted names and empty delimited cells; whitespace tables accept spaces or tabs.
    candidates = [',', '\t', ';', '，', '；']
    delimiter = max(candidates, key=lambda value: sum(line.count(value) for line in lines[:30]))
    if any(delimiter in line for line in lines[:30]):
        return table_rows(csv.reader(StringIO('\n'.join(lines)), delimiter=delimiter))
    return table_rows(re.split(r'\s+', line) for line in lines)


def read_control_tables(filename, payload):
    extension = Path(filename).suffix.lower()
    if extension in {'.txt', '.csv', '.tsv', '.xyz'}:
        sheets = [{'name': '文本数据', 'rows': text_rows(payload)}]
    elif extension == '.xlsx':
        with ZipFile(BytesIO(payload)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 100 * 1024 * 1024:
                raise ValueError('Excel 解压后超过 100 MiB，请只保留控制点工作表。')
        book = load_workbook(BytesIO(payload), read_only=True, data_only=True, keep_links=False)
        try:
            if len(book.worksheets) > MAX_SHEETS:
                raise ValueError(f'Excel 最多支持 {MAX_SHEETS} 张工作表。')
            sheets = []
            for sheet in book.worksheets:
                if sheet.max_row and sheet.max_row > MAX_ROWS + 30 or sheet.max_column and sheet.max_column > MAX_COLUMNS:
                    raise ValueError(f'工作表“{sheet.title}”范围过大，请删除多余行列后导入。')
                rows = table_rows(sheet.iter_rows(values_only=True))
                if rows:
                    sheets.append({'name': sheet.title, 'rows': rows})
        finally:
            book.close()
    elif extension == '.xls':
        book = xlrd.open_workbook(file_contents=payload, on_demand=True)
        try:
            if book.nsheets > MAX_SHEETS:
                raise ValueError(f'Excel 最多支持 {MAX_SHEETS} 张工作表。')
            sheets = []
            for index in range(book.nsheets):
                sheet = book.sheet_by_index(index)
                if sheet.nrows > MAX_ROWS + 30 or sheet.ncols > MAX_COLUMNS:
                    raise ValueError(f'工作表“{sheet.name}”范围过大，请删除多余行列后导入。')
                rows = table_rows(sheet.row_values(row) for row in range(sheet.nrows))
                if rows:
                    sheets.append({'name': sheet.name, 'rows': rows})
                book.unload_sheet(index)
        finally:
            book.release_resources()
    else:
        raise ValueError('支持 TXT、CSV、TSV、XYZ、XLSX 和 XLS 控制点文件。')
    sheets = [sheet for sheet in sheets if sheet['rows']]
    if not sheets:
        raise ValueError('文件中没有可读取的控制点数据。')
    return {'filename': filename, 'sheets': sheets, 'max_points': MAX_ROWS}


def control_point_router():
    router = APIRouter(prefix='/api/control-points', tags=['导线控制点'])

    @router.post('/parse')
    def parse_control_points(file: UploadFile = File(...)):
        try:
            payload = file.file.read(MAX_FILE_BYTES + 1)
            if len(payload) > MAX_FILE_BYTES:
                raise HTTPException(413, '控制点文件最大 20 MiB。')
            if not payload:
                raise HTTPException(400, '请选择非空的控制点文件。')
            filename = (file.filename or '').replace('\\', '/').rsplit('/', 1)[-1]
            try:
                return read_control_tables(filename, payload)
            except (ValueError, UnicodeError, csv.Error) as error:
                raise HTTPException(400, str(error)) from error
            except (BadZipFile, InvalidFileException, xlrd.XLRDError, ParseError, KeyError, EOFError, OSError) as error:
                raise HTTPException(400, '控制点文件无法解析，请检查格式、文件是否损坏或是否已加密。') from error
        finally:
            file.file.close()

    return router
