"""عرض نموذج عقد نقل المصلين كما هو من ملف Excel المعتمد.

يقرأ القالب (نسخة من أمجاد.xlsx)، يضع البيانات المتغيرة في خلاياها، ثم
يرسم نفس الشبكة والحدود والصور على صفحات A4 عبر ReportLab. بهذا يبقى شكل
العقد مطابقاً للمرفق حتى على Streamlit Cloud حيث لا يوجد Excel.
"""

from __future__ import annotations

import io
from datetime import date, datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import openpyxl
from openpyxl.cell.cell import MergedCell
from openpyxl.styles.colors import COLOR_INDEX
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .config import BASE_DIR
from .contracts import (
    ContractData,
    counts_from_buses,
    days_count,
    price_with_vat,
    weekday_labels,
)
from .pdf import (
    FOOTER_AR,
    FOOTER_EMAIL,
    FOOTER_EN,
    REF_GOLD,
    REF_GRID,
    ltr,
    register_fonts,
    rtl,
)

TEMPLATE_PATH = BASE_DIR / "contract_template.xlsx"

# Excel print setup from the approved template.
SCALE = 0.85
# ارتفاع الصفوف في القالب أعلى قليلاً على A4؛ ضغط بسيط يبقي المحتوى في صفحتين.
ROW_SCALE = 0.95
# صور المرفق تبدأ بعد هامش القالب بزيادة بسيطة.
IMAGE_X_OFFSET = 12.0
IMAGE_FOOTER_Y_OFFSET = 12.0
LEFT_MARGIN = 0.25 * inch
TOP_MARGIN = 0.75 * inch
PAGE_WIDTH, PAGE_HEIGHT = A4
FIRST_PAGE_LAST_ROW = 51
PRINT_AREA_LAST_ROW = 85

BORDER_WIDTHS = {"hair": 0.2, "thin": 0.5, "medium": 1.0, "thick": 1.5}

_FONT_PAIR: tuple[str, str] | None = None


def contract_fonts() -> tuple[str, str]:
    """خط العقد الأصلي (Arial) إن وُجد، وإلا بديل عربي متاح على السحابة."""
    global _FONT_PAIR
    if _FONT_PAIR is None:
        windows_fonts = Path("C:/Windows/Fonts")
        regular = windows_fonts / "arial.ttf"
        bold = windows_fonts / "arialbd.ttf"
        if regular.is_file() and bold.is_file():
            pdfmetrics.registerFont(TTFont("ContractArial", str(regular)))
            pdfmetrics.registerFont(TTFont("ContractArialBold", str(bold)))
            _FONT_PAIR = ("ContractArial", "ContractArialBold")
        else:
            font_file = BASE_DIR / "Amiri-Regular.ttf"
            if font_file.is_file():
                pdfmetrics.registerFont(TTFont("ContractAmiri", str(font_file)))
                _FONT_PAIR = ("ContractAmiri", "ContractAmiri")
            else:
                _FONT_PAIR = register_fonts()
    return _FONT_PAIR


def _fmt_date(value: object) -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y/%m/%d")
    return "" if value is None else str(value)


def _fmt_number(value: object) -> str:
    number = float(value or 0)
    return f"{number:.0f}" if number.is_integer() else f"{number:.2f}"


def _set(ws: object, address: str, value: object) -> None:
    ws[address] = value


def fill_template(data: ContractData, template: Path = TEMPLATE_PATH) -> bytes:
    """يعيد نسخة من القالب بعد كتابة البيانات المتغيرة فيها."""
    workbook = openpyxl.load_workbook(template)
    ws = workbook.active
    # سطر «رأس مال قدره» غير مطلوب في العقد: يُفرّغ ويُطوى في الصفحتين الأولى والثانية.
    for address, row in (("A5", 5), ("A52", 52)):
        _set(ws, address, "")
        ws.row_dimensions[row].height = 0.1
    operating_days = days_count(data)
    start_text = _fmt_date(data.start_date)
    # اليوم يتبع تاريخ العقد الميلادي المختار، لا التاريخ الافتراضي في القالب.
    weekday_ar, weekday_en = weekday_labels(data.contract_date)
    # السائقون والحجاج يُحسبان من عدد الحافلات: سائقان و200 حاج لكل حافلة.
    drivers, pilgrims = counts_from_buses(data.buses_count)
    # السعر شامل الضريبة = السعر اليومي + 15%.
    incl_vat = price_with_vat(data.daily_price)
    total = int(round(incl_vat * int(data.buses_count) * operating_days))

    # العنوان والتاريخ
    _set(ws, "B7", f"عقد نقل مصلين لموسم عمرة {data.season}")
    _set(ws, "F8", weekday_ar)
    _set(ws, "G8", weekday_en)
    _set(ws, "I8", data.contract_date)
    _set(ws, "K8", data.hijri_date)

    # الطرف الأول
    _set(ws, "C11", data.first_party_name)
    _set(ws, "C12", data.first_party_address)
    _set(ws, "C13", data.first_party_representative)
    _set(ws, "C14", data.first_party_role)
    _set(ws, "I11", data.first_party_register)
    _set(ws, "I12", data.first_party_tax)
    _set(ws, "I13", data.first_party_email)
    _set(ws, "I14", data.first_party_mobile)

    # الطرف الثاني
    _set(ws, "C16", data.second_party_name)
    _set(ws, "C17", data.second_party_address)
    _set(ws, "C18", data.second_party_representative)
    _set(ws, "C19", data.second_party_role)
    _set(ws, "I16", data.second_party_register)
    _set(ws, "I17", data.second_party_tax)
    _set(ws, "I18", data.second_party_email)
    _set(ws, "I19", data.second_party_mobile)

    # الأسعار والتشغيل
    _set(ws, "F26", f"عقد شهري{_fmt_date(data.start_date)[:4]}ـ")
    _set(ws, "F27", data.month_name)
    _set(ws, "H27", float(data.daily_price))
    _set(ws, "I27", incl_vat)
    _set(ws, "C30", data.hotel_group)
    _set(ws, "G30", data.bus_type)
    _set(ws, "J30", int(drivers))
    _set(ws, "C31", data.station)
    _set(ws, "G31", int(pilgrims))
    _set(ws, "J31", data.working_hours)

    # المدة والإجمالي
    _set(ws, "B33", "من")
    _set(ws, "D33", "الى")
    _set(ws, "K33", _fmt_date(data.start_date)[:4])
    _set(ws, "B34", data.start_date)
    _set(ws, "D34", data.end_date)
    _set(ws, "F34", int(data.buses_count))
    _set(ws, "G34", data.route_type)
    _set(ws, "H34", incl_vat)
    _set(ws, "I34", operating_days)
    _set(ws, "J34", total)
    _set(ws, "J35", total)
    _set(ws, "K34", data.month_name)
    _set(ws, "F37", total)
    _set(
        ws,
        "B40",
        f"الدفعة الأولى : دفعة كاملة مقدمة من قيمة تشغيل  "
        f"{data.month_name} بتاريخ  {start_text} م",
    )

    # البنك وجهات الاتصال والتوقيعات
    _set(ws, "B45", data.bank_name)
    _set(ws, "E45", data.bank_account)
    _set(ws, "J58", data.station)
    _set(
        ws,
        "B68",
        f"يلتزم الطرف الثاني بتوفير سكن مناسب للسائقين خلال شهر مضان {data.season}هـ .",
    )
    _set(ws, "D73", data.first_contract_role)
    _set(ws, "F73", data.first_contract_phone)
    _set(ws, "I73", data.first_party_email)
    _set(ws, "D75", data.second_contract_role)
    _set(ws, "F75", data.second_contract_phone)
    _set(ws, "I75", data.second_party_email)
    _set(
        ws,
        "B78",
        "نسخة من تصنيف هيئة السياحة الخاص بفندق / فنادق الطرف الثاني المتعاقد عليها  "
        f"لهذا العقد، او تصريح إسكان الحج لعام {data.season} بحد ادنى ",
    )
    _set(ws, "B82", "   الطرف الأول: ")
    _set(ws, "I82", "الطرف الثاني:   ")
    _set(ws, "B83", data.first_party_name)
    _set(ws, "H83", data.second_party_name)
    _set(ws, "B84", data.first_party_representative)
    _set(ws, "H84", data.second_party_representative)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# الرسم على صفحات A4
# ---------------------------------------------------------------------------
# ترتيب ألوان theme في Excel: 0=lt1, 1=dk1, 2=lt2, 3=dk2, ثم accent1..6.
_THEME_ORDER = (
    "lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3",
    "accent4", "accent5", "accent6", "hlink", "folHlink",
)
_THEME_FALLBACK = {
    "lt1": "FFFFFF", "dk1": "000000", "lt2": "E7E6E6", "dk2": "44546A",
    "accent1": "4472C4", "accent2": "ED7D31", "accent3": "A5A5A5",
    "accent4": "FFC000", "accent5": "5B9BD5", "accent6": "70AD47",
    "hlink": "0563C1", "folHlink": "954F72",
}


def _theme_colors(workbook: object) -> list[colors.Color]:
    """يقرأ لوحة ألوان Excel من القالب نفسه (سواء كانت fores أو system)."""
    palette = dict(_THEME_FALLBACK)
    try:
        xml = workbook.loaded_theme
        if xml:
            root = ET.fromstring(xml)
            ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
            scheme = root.find(".//a:clrScheme", ns)
            if scheme is not None:
                for child in scheme:
                    name = child.tag.rsplit("}", 1)[-1]
                    node = child.find("a:srgbClr", ns)
                    value = node.get("val") if node is not None else None
                    if not value:
                        node = child.find("a:sysClr", ns)
                        value = node.get("lastClr") if node is not None else None
                    if value and len(value) == 6:
                        palette[name] = value
    except Exception:
        pass
    return [
        colors.HexColor("#" + palette[name][-6:]) for name in _THEME_ORDER
    ]


def _rgb(value: object, default: colors.Color, theme: list[colors.Color] | None = None) -> colors.Color:
    """يحلّل ألوان Excel: rgb مباشر، أو theme + tint (وهو ما يستخدمه القالب)."""
    if value is None:
        return default
    try:
        if value.type == "rgb" and value.rgb:
            return colors.HexColor("#" + str(value.rgb)[-6:])
        if value.type == "theme" and theme is not None:
            index = int(value.theme)
            if 0 <= index < len(theme):
                base = theme[index]
                tint = float(value.tint or 0)
                channels = (base.red, base.green, base.blue)
                if tint < 0:
                    adjusted = [channel * (1 + tint) for channel in channels]
                else:
                    adjusted = [channel * (1 - tint) + tint for channel in channels]
                return colors.Color(*(min(1.0, max(0.0, channel)) for channel in adjusted))
        if value.type in ("indexed", "auto"):
            index = 64 if value.type == "auto" else int(value.indexed)
            if index == 64:
                return colors.black
            if 0 <= index < len(COLOR_INDEX):
                return colors.HexColor("#" + str(COLOR_INDEX[index])[-6:])
    except Exception:
        pass
    return default


def _alignment(cell: object, text: str = "") -> int:
    horizontal = (cell.alignment.horizontal or "").lower()
    # خلايا الجداول في القالب مضبوطة على التوسيط، فيبقى النص في منتصف الخانة.
    if horizontal in ("center", "centercontinuous", "distributed"):
        return TA_CENTER
    # بقية النص العربي يبدأ من اليمين في كل سطر، بغض النظر عن محاذاة الخانة في Excel.
    if any("\u0600" <= char <= "\u06ff" for char in text):
        return TA_RIGHT
    # الأعمدة تُرسم بترتيب RTL، لذلك المحاذاة هي المحاذاة الفعلية على الصفحة.
    return {
        "left": TA_LEFT,
        "right": TA_RIGHT,
        "justify": TA_LEFT,
    }.get(horizontal, TA_RIGHT)


def _vertical(cell: object) -> str:
    return {
        "top": "TOP",
        "bottom": "BOTTOM",
        "center": "MIDDLE",
        "justify": "MIDDLE",
    }.get((cell.alignment.vertical or "").lower(), "MIDDLE")


def _cell_text(cell: object) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        text = _fmt_date(value)
    else:
        text = str(value)
    if text.startswith("="):
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # علامات الاتجاه التي يضيفها ltr لا تظهر في المرفق الأصلي.
    text = text.replace("\u202a", "").replace("\u202c", "")
    if any("\u0600" <= char <= "\u06ff" for char in text):
        visual = rtl(text.replace("\n", " "))
    else:
        visual = ltr(text.replace("\n", " "))
    visual = visual.replace("\u202a", "").replace("\u202c", "")
    return visual.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _cell_logical_text(cell: object) -> str:
    """النص الخام بترتيبه المنطقي، قبل تشكيله للعرض (للفصل الصحيح للكلمات)."""
    value = cell.value
    if value is None:
        return ""
    text = _fmt_date(value) if isinstance(value, (date, datetime)) else str(value)
    if text.startswith("="):
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for mark in ("\u202a", "\u202c", "\u200e", "\u200f"):
        text = text.replace(mark, "")
    return " ".join(text.split("\n"))


def _escape_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _visual_lines(text: str, font: str, size: float, available: float) -> list[str]:
    """يفصم النص عند حدود الكلمات ثم يوجّه كل سطر RTL على حدة.

    الفصل قبل التشكيل هو الذي يمنع تقطيع الكلمات العربية ويعكس ترتيب الأسطر
    بشكل صحيح (أول سطر هو الأيمن والأعلى).
    """
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if (
            current
            and available > 0
            and pdfmetrics.stringWidth(rtl(candidate), font, size) > available
        ):
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return [rtl(line) for line in lines]


def _column_points(ws: object) -> list[float]:
    points: list[float] = []
    default = float(ws.sheet_format.defaultColWidth or 9)
    for index in range(1, 12):
        letter = get_column_letter(index)
        dimension = ws.column_dimensions.get(letter)
        width = float(dimension.width) if dimension and dimension.width else default
        pixels = width * 7 + 5
        points.append(pixels * 0.75 * SCALE)
    return points


def _row_points(ws: object) -> dict[int, float]:
    default = float(ws.sheet_format.defaultRowHeight or 15)
    heights: dict[int, float] = {}
    for row in range(1, PRINT_AREA_LAST_ROW + 1):
        dimension = ws.row_dimensions.get(row)
        height = float(dimension.height) if dimension and dimension.height else default
        heights[row] = height * SCALE * ROW_SCALE
    return heights


def _merge_map(ws: object, start_row: int, end_row: int) -> tuple[dict, list[tuple]]:
    covered: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    spans: list[tuple] = []
    for merged in ws.merged_cells.ranges:
        min_col, min_row, max_col, max_row = merged.min_col, merged.min_row, merged.max_col, merged.max_row
        if max_row < start_row or min_row > end_row:
            continue
        top = max(min_row, start_row)
        bottom = min(max_row, end_row)
        if top != min_row:
            continue
        spans.append((min_col - 1, top - start_row, max_col - 1, bottom - start_row))
        for row in range(top, bottom + 1):
            for col in range(min_col, max_col + 1):
                covered[(row, col)] = (min_row, min_col)
    return covered, spans


def _image_placements(ws: object, widths: list[float], heights: dict[int, float]) -> list[tuple]:
    """يعيد (page, x, y_top, width, height, image_bytes) لكل صورة في القالب."""
    cumulative = [0.0]
    for width in widths:
        cumulative.append(cumulative[-1] + width)

    def right_edge(col: int, offset_emu: float) -> float:
        return LEFT_MARGIN + cumulative[-1] - cumulative[col] - offset_emu / 12700

    placements: list[tuple] = []
    for image in ws._images:
        anchor = image.anchor
        from_col = int(anchor._from.col)
        from_row = int(anchor._from.row)
        try:
            data = image._data()
        except Exception:
            continue
        to_col = from_col + 3
        to_row = from_row + 3
        to_col_off = 0.0
        to_row_off = 0.0
        if hasattr(anchor, "to") and anchor.to is not None:
            to_col = int(anchor.to.col)
            to_row = int(anchor.to.row)
            to_col_off = float(anchor.to.colOff or 0)
            to_row_off = float(anchor.to.rowOff or 0)
        x_right = right_edge(from_col, float(anchor._from.colOff or 0))
        x_left = right_edge(to_col, to_col_off)
        x = min(x_right, x_left)
        width = abs(x_right - x_left) or 40.0
        y_top = TOP_MARGIN + sum(heights.get(r, 0) for r in range(1, from_row + 1)) + float(anchor._from.rowOff or 0) / 12700
        y_bottom = TOP_MARGIN + sum(heights.get(r, 0) for r in range(1, to_row + 1)) + to_row_off / 12700
        height = abs(y_bottom - y_top) or 20.0
        y_top = min(y_top, y_bottom)
        header = from_row <= 3
        # المرفق يعرض صورة ذيل واحدة فقط (الشعار العريض في أقصى اليسار).
        if not header and from_col < 7:
            continue
        if header:
            x += IMAGE_X_OFFSET
        else:
            x += IMAGE_X_OFFSET
            y_top += IMAGE_FOOTER_Y_OFFSET
        page = 1
        repeat_on_both = header
        placements.append((page, repeat_on_both, x, y_top, width, height, data))
    return placements


# نسبة العرض إلى الارتفاع التي يظهر بها شعار الترويسة في المرفق المعتمد.
_HEADER_ASPECTS: dict[tuple[int, int], float] = {
    (695, 119): 6.47,  # الشعار العربي
    (755, 984): 1.98,  # الشعار الذهبي
    (703, 144): 5.40,  # الشعار الإنجليزي
}


def _match_header_logo_sizes(placements: list[tuple]) -> list[tuple]:
    """يضبط ارتفاع شعارات الترويسة على نسب ظهورها في المرفق المعتمد بدل شدّها."""
    adjusted: list[tuple] = []
    for page, repeat, x, y, width, height, raw in placements:
        try:
            pixel_size = tuple(
                int(value) for value in ImageReader(io.BytesIO(raw)).getSize()
            )
            target = _HEADER_ASPECTS.get(pixel_size)
            if target and width:
                height = width / target
        except Exception:
            pass
        adjusted.append((page, repeat, x, y, width, height, raw))
    return adjusted


def _fit_layout(
    ws: object,
    widths: list[float],
    body_font: str,
    bold_font: str,
    limit: float = 728.0,
) -> tuple[dict[int, float], float]:
    """يحسب ارتفاع كل صف وsize الخط حتى يدخل النص كاملاً في صفحتين."""
    base = float(ws.sheet_format.defaultRowHeight or 15) * SCALE

    def measure(scale: float) -> tuple[dict[int, float], list[float]]:
        heights: dict[int, float] = {}
        totals: list[float] = []
        for start_row, end_row in ((1, FIRST_PAGE_LAST_ROW), (FIRST_PAGE_LAST_ROW + 1, PRINT_AREA_LAST_ROW)):
            covered, spans = _merge_map(ws, start_row, end_row)
            required: dict[int, float] = {}
            for offset in range(end_row - start_row + 1):
                excel_row = start_row + offset
                default_height = base
                dimension = ws.row_dimensions.get(excel_row)
                if dimension and dimension.height:
                    default_height = float(dimension.height) * SCALE
                required[excel_row] = default_height * 0.78
                for col in range(1, len(widths) + 1):
                    if covered.get((excel_row, col), (excel_row, col)) != (excel_row, col):
                        continue
                    cell = ws.cell(excel_row, col)
                    text = _cell_logical_text(cell)
                    if not text.strip():
                        continue
                    span = next(
                        (s for s in spans if s[0] == col - 1 and s[1] == offset),
                        None,
                    )
                    first_col, last_col = (
                        (span[0], span[2]) if span else (col - 1, col - 1)
                    )
                    first_row, last_row = (
                        (span[1], span[3]) if span else (offset, offset)
                    )
                    available = sum(widths[first_col : last_col + 1]) - 4
                    font = bold_font if cell.font.bold else body_font
                    size = float(cell.font.sz or 11) * SCALE * scale
                    lines = len(_visual_lines(text, font, size, available))
                    each = (lines * size * 1.05 + 3) / (last_row - first_row + 1)
                    for row in range(start_row + first_row, start_row + last_row + 1):
                        required[row] = max(required.get(row, 0.0), each)
            heights.update(required)
            totals.append(sum(required.values()))
        return heights, totals

    scale = 1.0
    for _ in range(12):
        heights, totals = measure(scale)
        if all(total <= limit for total in totals):
            return heights, scale
        scale -= 0.02
    return heights, scale


def render(data: ContractData, template: Path = TEMPLATE_PATH) -> bytes:
    """يطبع القالب بعد تعبئته على صفحتين بنفس شكل المرفق."""
    workbook = openpyxl.load_workbook(io.BytesIO(fill_template(data, template)))
    ws = workbook.active
    theme = _theme_colors(workbook)
    body_font, bold_font = contract_fonts()
    widths = _column_points(ws)
    # ورقة العمل RTL: العمود A في أقصى اليمين والعمود K في أقصى اليسار.
    display_widths = list(reversed(widths))

    def display_col(index: int) -> int:
        return len(widths) - 1 - index

    heights, font_scale = _fit_layout(ws, widths, body_font, bold_font)
    # الصفحة الثانية فيها مساحة فارغة في المرفق الأصلي؛ نوزّع الصفوف لتملأها.
    second_rows = range(FIRST_PAGE_LAST_ROW + 1, PRINT_AREA_LAST_ROW + 1)
    second_total = sum(heights[row] for row in second_rows)
    if second_total and second_total < 665:
        stretch = min(1.3, 665 / second_total)
        for row in second_rows:
            heights[row] *= stretch
    placements = _image_placements(ws, widths, heights)
    # شعار نهاية الصفحة (Buruj Al-Alam Land Transport) استُبدل بتذييل بيان الركاب.
    placements = _match_header_logo_sizes(
        [item for item in placements if item[1]]
    )

    chunks = ((1, FIRST_PAGE_LAST_ROW), (FIRST_PAGE_LAST_ROW + 1, PRINT_AREA_LAST_ROW))
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=LEFT_MARGIN,
        rightMargin=0.25 * inch,
        topMargin=TOP_MARGIN,
        bottomMargin=0.75 * inch,
        title=f"عقد نقل مصلين - {data.second_party_name} - {data.season}",
        author="شركة بروج العالم للنقل",
    )

    # إطار خارجي حول صفحة العقد، يشمل تذييل بيان الركاب أسفلها.
    frame_padding = 4.0
    content_width = sum(display_widths)
    table_x = LEFT_MARGIN + max(0.0, (document.width - content_width) / 2)
    frame_bottom = 6.0
    frame_top = PAGE_HEIGHT - TOP_MARGIN + frame_padding
    frame_rects = {
        1: (
            table_x - frame_padding,
            frame_bottom,
            content_width + 2 * frame_padding,
            frame_top - frame_bottom,
        ),
        2: (
            table_x - frame_padding,
            frame_bottom,
            content_width + 2 * frame_padding,
            frame_top - frame_bottom,
        ),
    }

    footer_style_ar = ParagraphStyle(
        "contract_footer_ar",
        fontName=body_font,
        fontSize=7.5,
        leading=10.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#334155"),
    )
    footer_style_en = ParagraphStyle(
        "contract_footer_en",
        fontName=body_font,
        fontSize=7.2,
        leading=9.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#475569"),
    )
    footer_style_page = ParagraphStyle(
        "contract_footer_page",
        fontName=bold_font,
        fontSize=7.5,
        leading=10,
        alignment=TA_RIGHT,
        textColor=colors.HexColor("#111827"),
    )
    footer_entries = [
        Paragraph(rtl(FOOTER_AR), footer_style_ar),
        Paragraph(FOOTER_EN, footer_style_en),
        Paragraph(FOOTER_EMAIL, footer_style_en),
    ]
    total_pages = len(chunks)

    page_images: dict[int, list[tuple]] = {1: [], 2: []}
    for page, repeat, x, y, width, height, raw in placements:
        page_images[1].append((x, y, width, height, raw))
        if repeat or page == 2:
            page_images[2].append((x, y, width, height, raw))

    def draw_page(canvas_object: canvas.Canvas, doc: object) -> None:
        rect = frame_rects.get(doc.page)
        if rect:
            canvas_object.saveState()
            canvas_object.setStrokeColor(colors.black)
            canvas_object.setLineWidth(1.2)
            canvas_object.rect(*rect, stroke=1, fill=0)
            canvas_object.restoreState()
        for x, y, width, height, raw in page_images.get(doc.page, []):
            try:
                canvas_object.drawImage(
                    ImageReader(io.BytesIO(raw)),
                    x,
                    PAGE_HEIGHT - y - height,
                    width,
                    height,
                    mask="auto",
                )
            except Exception:
                continue

        # تذييل بيان الركاب: خط فاصل، بيانات الشركة، ورقم الصفحة.
        line_y = 50.0
        canvas_object.saveState()
        canvas_object.setStrokeColor(REF_GRID)
        canvas_object.setLineWidth(0.6)
        canvas_object.line(table_x, line_y, table_x + content_width, line_y)
        canvas_object.setStrokeColor(REF_GOLD)
        canvas_object.setLineWidth(2)
        canvas_object.line(
            table_x + content_width - 70, line_y, table_x + content_width, line_y
        )
        footer_y = line_y - 4
        for paragraph in footer_entries:
            _, paragraph_height = paragraph.wrapOn(
                canvas_object, content_width, 1000
            )
            footer_y -= paragraph_height
            paragraph.drawOn(canvas_object, table_x, footer_y)
        page_number = Paragraph(
            rtl(f"صفحة {doc.page} من {total_pages}"), footer_style_page
        )
        page_width, page_height = page_number.wrapOn(canvas_object, 120, 1000)
        page_number.drawOn(
            canvas_object,
            table_x + content_width - page_width,
            footer_y - page_height + 2,
        )
        canvas_object.restoreState()

    story: list[object] = []
    for index, (start_row, end_row) in enumerate(chunks):
        covered, spans = _merge_map(ws, start_row, end_row)
        row_count = end_row - start_row + 1
        cells: list[list[object]] = [["" for _ in range(len(widths))] for _ in range(row_count)]
        commands: list[tuple[object, ...]] = []

        for offset_row in range(row_count):
            excel_row = start_row + offset_row
            for col_index in range(len(widths)):
                excel_col = col_index + 1
                if covered.get((excel_row, excel_col), (excel_row, excel_col)) != (
                    excel_row,
                    excel_col,
                ):
                    continue
                cell = ws.cell(excel_row, excel_col)
                is_merged = any(
                    span[0] == col_index and span[1] == offset_row
                    for span in spans
                )
                if isinstance(cell, MergedCell):
                    continue

                if is_merged:
                    span = next(s for s in spans if s[0] == col_index and s[1] == offset_row)
                    # ReportLab يقرأ محتوى الخانة المدمجة من خليتها اليسرى.
                    drawn_col = display_col(span[2])
                    left_col, right_col = drawn_col, display_col(span[0])
                else:
                    drawn_col = display_col(col_index)
                    left_col = right_col = drawn_col

                color = _rgb(cell.font.color, colors.HexColor("#111827"), theme)
                font_name = bold_font if cell.font.bold else body_font
                size = float(cell.font.sz or 11) * SCALE * font_scale
                available = sum(display_widths[left_col : right_col + 1]) - 4
                text = _cell_logical_text(cell)
                # العناوين القصيرة تصغّر قليلاً لتبقى في سطر واحد وتتداخل مع الصفوف.
                text_width = pdfmetrics.stringWidth(rtl(text), font_name, size)
                if text_width > available and len(text) <= 45:
                    size = max(6.5, size * available / text_width)
                lines = _visual_lines(text, font_name, size, available)
                markup = "<br/>".join(_escape_xml(line) for line in lines)
                style = ParagraphStyle(
                    f"sheet_{index}_{excel_row}_{excel_col}",
                    fontName=font_name,
                    fontSize=size,
                    leading=size * 1.05,
                    alignment=_alignment(cell, text),
                    textColor=color,
                )
                cells[offset_row][drawn_col] = Paragraph(markup, style)

                fill = cell.fill
                if fill.patternType == "solid" and fill.fgColor is not None:
                    commands.append(
                        ("BACKGROUND", (drawn_col, offset_row), (drawn_col, offset_row),
                         _rgb(fill.fgColor, colors.white, theme))
                    )
                commands.append(("VALIGN", (drawn_col, offset_row), (drawn_col, offset_row), _vertical(cell)))

                if is_merged:
                    commands.append(("SPAN", (left_col, span[1]), (right_col, span[3])))
                    sides = (
                        ("LINEAFTER", cell.border.left, (right_col, span[1]), (right_col, span[3])),
                        ("LINEBEFORE", cell.border.right, (left_col, span[1]), (left_col, span[3])),
                        ("LINEABOVE", cell.border.top, (left_col, span[1]), (right_col, span[1])),
                        ("LINEBELOW", cell.border.bottom, (left_col, span[3]), (right_col, span[3])),
                    )
                else:
                    sides = (
                        ("LINEAFTER", cell.border.left, (drawn_col, offset_row), (drawn_col, offset_row)),
                        ("LINEBEFORE", cell.border.right, (drawn_col, offset_row), (drawn_col, offset_row)),
                        ("LINEABOVE", cell.border.top, (drawn_col, offset_row), (drawn_col, offset_row)),
                        ("LINEBELOW", cell.border.bottom, (drawn_col, offset_row), (drawn_col, offset_row)),
                    )
                for command, side, first, last in sides:
                    weight = BORDER_WIDTHS.get(str(side.style or "").lower(), 0)
                    if weight:
                        commands.append(
                            (command, first, last, weight, _rgb(side.color, colors.HexColor("#111827"), theme))
                        )

        commands.extend(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
            ]
        )
        table = Table(
            cells,
            colWidths=display_widths,
            rowHeights=[heights[row] for row in range(start_row, end_row + 1)],
            hAlign="CENTER",
        )
        table.setStyle(TableStyle(commands))
        # الصفحة الثانية تبدأ بشعارات في أعلى المربع؛ ننزل النص أسفلها كما في المرفق.
        if index == 1:
            story.append(Spacer(1, 34))
        story.append(table)

    document.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return buffer.getvalue()
