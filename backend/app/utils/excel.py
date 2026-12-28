"""Excel（.xlsx）生成与解析工具。

不依赖业务层：
- 导出统一用 write_only 工作簿写出，所有字符串单元格强制为文本类型，
  避免以 `=`、`+`、`-`、`@` 开头的内容被 Excel 当作公式执行（公式注入防护）。
- 读取只解析第一个工作表，返回首行表头与带 Excel 行号的数据行，并拒绝超过
  行数上限的文件。
"""

from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Excel 单元格不允许出现的 XML 控制字符，导出前剔除
_ILLEGAL_CHARS = frozenset(chr(code) for code in range(32)) - {"\t", "\n", "\r"}
_MAX_COLUMN_WIDTH = 50
_MIN_COLUMN_WIDTH = 8
# 列宽估算时 CJK 等宽字符按 2 个字符计
_WIDE_CHAR_THRESHOLD = 0x2E80


class ExcelFormatError(ValueError):
    """文件不是可解析的 xlsx 工作簿，或工作表结构不符合预期。"""


class ExcelLimitError(ValueError):
    """数据行数超过允许上限。"""


@dataclass(frozen=True)
class SheetSpec:
    """一个工作表的描述：标题、表头与数据行。"""

    title: str
    headers: Sequence[str]
    rows: Sequence[Sequence[object]] = ()


def _clean_text(value: str) -> str:
    return "".join(ch for ch in value if ch not in _ILLEGAL_CHARS)


def _display_width(value: object) -> int:
    text = "" if value is None else str(value)
    return sum(2 if ord(ch) >= _WIDE_CHAR_THRESHOLD else 1 for ch in text)


def _estimate_widths(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> list[int]:
    widths = [_display_width(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row[: len(headers)]):
            widths[index] = max(widths[index], _display_width(value))
    return [max(_MIN_COLUMN_WIDTH, min(_MAX_COLUMN_WIDTH, width + 2)) for width in widths]


def _text_cell(worksheet, value: str) -> WriteOnlyCell:
    """写入强制为文本类型的单元格，防止字符串被推断为公式。"""
    cell = WriteOnlyCell(worksheet, value=_clean_text(value))
    cell.data_type = "s"
    return cell


def build_workbook(sheets: Sequence[SheetSpec]) -> bytes:
    """按描述生成 xlsx 字节；表头加粗并冻结首行，列宽按内容估算。"""
    workbook = Workbook(write_only=True)
    header_font = Font(bold=True)

    for spec in sheets:
        worksheet = workbook.create_sheet(title=spec.title)
        worksheet.freeze_panes = "A2"
        widths = _estimate_widths(spec.headers, spec.rows)
        for index, width in enumerate(widths, start=1):
            letter = get_column_letter(index)
            worksheet.column_dimensions[letter].width = width

        header_cells = []
        for header in spec.headers:
            cell = _text_cell(worksheet, str(header))
            cell.font = header_font
            header_cells.append(cell)
        worksheet.append(header_cells)

        for row in spec.rows:
            cells: list[WriteOnlyCell] = []
            for value in row[: len(spec.headers)]:
                if value is None:
                    cells.append(WriteOnlyCell(worksheet, value=None))
                elif isinstance(value, str):
                    cells.append(_text_cell(worksheet, value))
                else:
                    cells.append(WriteOnlyCell(worksheet, value=value))
            worksheet.append(cells)

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def read_rows(content: bytes, *, max_rows: int) -> tuple[list[str], list[tuple[int, list[object]]]]:
    """读取第一个工作表，返回 (表头, [(Excel 行号, 单元格值列表)])。

    跳过全空行；数据行数超过 max_rows 时抛 ExcelLimitError；
    文件损坏或结构异常抛 ExcelFormatError。
    """
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl 对畸形 zip/XML 会抛出多种底层异常
        raise ExcelFormatError("无法解析 Excel 文件，请确认是有效的 .xlsx 文件") from exc

    try:
        if not workbook.worksheets:
            raise ExcelFormatError("Excel 文件缺少工作表")
        worksheet = workbook.worksheets[0]

        headers: list[str] | None = None
        rows: list[tuple[int, list[object]]] = []
        for row_number, raw_values in enumerate(worksheet.iter_rows(values_only=True), start=1):
            values = list(raw_values)
            if all(
                value is None or (isinstance(value, str) and not value.strip()) for value in values
            ):
                continue
            if headers is None:
                headers = ["" if value is None else str(value).strip() for value in values]
                continue
            if len(rows) >= max_rows:
                raise ExcelLimitError(f"导入数据超过 {max_rows} 行上限")
            rows.append((row_number, values))
        if headers is None:
            raise ExcelFormatError("Excel 文件没有表头")
        return headers, rows
    finally:
        workbook.close()
