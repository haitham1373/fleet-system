"""توليد عقود نقل المصلين بصيغة ثابتة وبيانات متغيرة.

الصيغة (البنود والعناوين) ثابتة como في نماذج «أمجاد» و«رياض»،
وكل ما يتغيّر من عقد لآخر يُدخل من واجهة التطبيق. المخرج ملف PDF
بتخطيط واضح ومناسب للطباعة بالأبيض والأسود، بخط عربي واتجاه RTL.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, fields
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .config import BASE_DIR, LOGO_CIRCLE_PATH, LOGO_PATH
from .pdf import HOSPITALITY_LOGO_PATH, ltr, register_fonts, rtl

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_X = 17 * mm
MARGIN_Y = 15 * mm
CONTENT_WIDTH = PAGE_WIDTH - (2 * MARGIN_X)

# ألوان تصلح للطباعة بالأبيض والأسود: codes داكنة وخلفيات فاتحة جداً.
GREEN = colors.HexColor("#0f4c3a")
GOLD = colors.HexColor("#9a6b1d")
LIGHT = colors.HexColor("#f1f6f3")
LIGHT_GOLD = colors.HexColor("#faf5ea")
LINE = colors.HexColor("#c3d0c9")
INK = colors.HexColor("#111827")
MUTED = colors.HexColor("#1f2937")
WHITE = colors.white

# ---------------------------------------------------------------------------
# النصوص الثابتة للعقد (لا تتغير بين العقود)
# ---------------------------------------------------------------------------
ACKNOWLEDGE = (
    "أقر الطرفان بأهليتهما الشرعية والقانونية للاتفاق والتعاقد واتفقا على ما يأتي:"
)
PREAMBLE = (
    "التمهيد : بما ان الطرف الأول مشغل لخدمة نقل المصلين من والى المسجد الحرام "
    "وتمتلك اسطولا كبيرا من الحافلات الحديثة والمكيفة ذات المواصفات الفنية العالية "
    "ولرغبة الطرف الثاني في نقل الحجاج من أماكن سكنهم الى الحرم المكي الشريف "
    "لاداء الصلوات وفق خط سير محدد على مدار اليوم وحيث رغب الطرفان في تنظيم "
    "علاقتهما التعاقدية فقد اتفقا على ما يلي :"
)
CLAUSE_FIRST = "أولا : التمهيد أعلاه جزء لا يتجزأ من هذا العقد."
CLAUSE_SECOND = (
    "ثانيًا : إن خدمة نقل المصلين لموسم عمره هذا العام {season}هـ سوف يتم تنفيذها "
    "من الشركة بناءُا على هذا العقد ووفق الضوابط التشغيلية المعتمدة تحت إشراف "
    "لجنة تنظيم ومتابعة نقل المعتمرين والمصلين من وإلى المسجد الحرام والنقابة "
    "العامة للسيارات ، وسوف يكون الطرف الأول المسؤول أمام الطرف الثاني في توقيع "
    "هذه الاتفاقية وعمل الخطة التشغيلية لنقل المعتمرين لخدمة الصلوات ."
)
PRICE_NOTE = (
    "هذه الأسعار قابلة للتعديل في حالة صدور أي قرارات بفرض رسوم تؤثر على "
    "التكاليف التشغيلية لتشغيل حافلات الطرف الأول ."
)
PAYMENT_BEFORE_BANK = (
    "يعتبر العقد معتمد وملزم لكلا الطرفين بعد توقيع العقد من الطرفين .",
    "يلتزم الطرف الثاني  بعد التوقيع على العقد بسداد قيمة العقد على النحو التالي :",
    "أ- الدفعة الأولى : دفعة كاملة مقدمة من قيمة تشغيل {month} بتاريخ  {date} م",
    "يلتزم الطرف الأول بتسليم الفواتير للتنفيذ الفعلي نهاية كل شهر ميلادي .",
    "مدة هذا العقد اعتبارا من تاريخ بداية التشغيل وحتى نهاية التشغيل  .",
    "يلتزم الطرف الثاني بالسداد الى حساب الطرف الأول على النحو التالي : ",
)
PAYMENT_AFTER_BANK = (
    "يلتزم الطرف الأول بعمل الفواتير الضريبية  الخاصة بالخدمة باسم الطرف الثاني . ",
)
CLAUSE_SIXTH_HEADING = "سادسًا : فسخ العقد :"
CLAUSE_SIXTH = (
    "لا يحق للطرف الثاني فسخ العقد قبل انتهاء مدته إلا في حالة إخلال الطرف الأول "
    "بإلتزاماته المنصوص عليها في العقد أو الامتناع في تنفيذ شروط العقد ، ويشترط "
    "لذلك حصول الطرف الأول على تنبيه أو إنذار خطي مسبق في تحديد وجه الخطأ لغرض "
    "تداركه ومعالجته واعطائه الوقت الكافي ( 10 أيام عمل ) قبل فسخ العقد ، وفي حالة "
    "عدم التزام الطرف الثاني بما ورد وقيامه بفسخ العقد قبل انتهاء مدته بدون وجه حق "
    "فلا يحق له مطالبة الطرف الاول بأي مستحقات مالية .",
    "يستثنى الطرف الثاني من دفع ما ورد في البند المحدد في الفقرة أعلاه  اذا  كان "
    "إيقاف الخدمة بسبب عائد لقرار حكومي بإيقاف عمل منشأه الطرف الثاني مع تقديم ما "
    "يثبت ذلك للطرف الأول ， او في حالة صدور قرار بإيقاف الخدمة من الجهات المشرفة على "
    "تشغيل خدمة نقل المصلين من والى الحرم او في حالة صدور قرار بايقاف قدوم جميع "
    "المعتمرين من خارج المملكة من الجهات الرسمية .",
)
CLAUSE_SEVENTH_HEADING = "سابعًا : التزامات الطرف الأول :"
CLAUSE_SEVENTH = (
    "يلتزم الطرف الأول في حال تعطل الحافلة أثناء الخدمة بإصلاحها أو تأمين حافلة "
    "بديلة خلال 3 ساعات من حصول العطل .",
    "يلتزم الطرف الأول بالحصول على موافقة الجهات المعنية لتنزيل وتحميل المعتمرين من محطة {station}",
    "يلتزم الطرف الأول بتشغيل اللوحات الالكترونية على الحافلات بالاسم الخاص بالطرف الثاني  ",
    "يتعهد الطرف الأول بستخدم سائقين ثابتين لكل حافلة ذوي خبره ولهم أخلاق وسلوك حسنة "
    "مع الحجاج وفي حالة ارتكاب أحدهم لمخالفات عند مطالبة الطرف الثاني بتعيين شخص أخر "
    "بديل عنه فسوف يقوم الطرف الأول باستبداله فوراً.",
    "يلتزم الطرف الأول بتأمين الاعاشة للسائقين طوال فترة عملهم .",
    "يلتزم الطرف الأول بتعيين موظفين ومشرفين ميدانيين من ذو الخبرة للعمل والاشراف على "
    "تشغيل الخدمة على مدار اليوم بالتنسيق مع موظفي الطرف الثاني",
    "في حالة عدم توفير الحافلات في الوقت المناسب من الطرف الأول واضطرار الطرف الثاني "
    "لاستئجار حافلات ، فيتم خصم التكلفة من الطرف الأول بعد اشعاره بذلك خلال 72 ساعة "
    "من حصول الحالة .",
)
CLAUSE_EIGHTH_HEADING = "ثامنًا / التزامات الطرف الثاني :"
CLAUSE_EIGHTH = (
    "يلتزم الطرف الثاني بتوفير موقف مناسب للحافلة امام الفندق وفي حالة حصول أي مخالفة "
    "مرورية او بلدية للحافلة نتيجة عدم توفر موقف امام الفندق فيلتزم الطرف الثاني "
    "بتحمل قيمة المخالفات التي تحدث نتيجة ذلك ، وسوف يقوم الطرف الأول بسدادها "
    "وادراجها على حساب الطرف الثاني وارسال اشعار للطرف الثاني بذلك  .",
    "يلتزم الطرف الثاني بإبلاغ مشرفي الطرف الأول بأي عطل أو عدم تنفيذ عند حصول الحالة .",
    "يلتزم الطرف الثاني بإثبات أي تعثر في تنفيذ الخدمة من الطرف الاول خلال 48 ساعة "
    "بحد أقصى من تاريخ التعثر في التنفيذ من خلال مجموعة واتس اب بين موظفي الطرفين "
    "او على العناوين المعتمدة لكلا الطرفين في العقد ، ولن يقبل الطرف الأول بأي تعثر "
    "في تنفيذ الخدمة لا يتم اثباته بعد الفترة المذكورة على العناوين الموضحة في البند تاسعاً. ",
    "يلتزم الطرف الثاني بتوفير سكن مناسب للسائقين خلال شهر مضان {season}هـ .",
    "يلتزم الطرف الثاني بعدم وضع  أي ملصقات او استيكرات على الحافلات الا وفق الضوابط "
    "المعتمدة لذلك من الهيئة العامة للنقل والنقابة العامة للسيارات تحت اشراف "
    "الهيئة الملكية لمكة المكرمة  . ",
    "يلتزم الطرف الثاني بتوفير خدمة النقل للفندق / الفنادق التابعة له  بشكل مناسب "
    "لاداء الخدمة  لنزلاء الفندق بواقع عدد 1 حافلة لكل 200 معتمر بحد ادنى ، حسب "
    "المعايير المعتمدة  من لجنة نقل المصلين بإمارة منطقة مكة المكرمة والهيئة الملكية "
    "لمكة المكرمة والنقابة العامة للسيارات ، وفي حال رصد أي تكدس في محطة التحميل أو "
    "تم تحرير محضر بخصوص ذلك من زيادة الطاقة التشغيلية للفندق من قبل الشركة المشغلة "
    "للمحطة أو هيئة النقابة العامة للسيارات تحت اشراف المركز العام للنقل وعلى الطرف "
    "الثاني بزيادة عدد الحافلات خلال 24 ساعة بحد أقصى وفي حال عدم التزام الطرف الثاني "
    "بذلك فيحق للطرف  الأول ايقاف تشغيل الحافلات عن الطرف الثاني بعد اشعاره بالزيادة "
    "عن طريق أرقام التواصل الموجودة في العقد أو رسالة على تطبيق الواتس اب أو "
    "البريد الالكتروني مع استحقاقه لكامل قيمة العقد .",
)
CLAUSE_NINTH = (
    "تاسعًا / من المفهوم لدى الطرف الثاني ان الطرف الأول يعمل تحت إشراف النقابة "
    "العامة للسيارات من وإلى المسجد الحرام بناء على موافقة صاحب السمو الملكي مستشار "
    "خادم الحرمين الشريفين امير منطقة مكة المكرمة رئيس الهيئة العليا لمراقبة نقل "
    "المعتمرين الأمير خالد الفيصل المشار إليها بعالية .وبناء عليه فإن الطرفين يلتزمان "
    "بتنفيذ الخطة والمعايير التشغيلية التي تتطلبها لجنة تنظيم ومتابعة نقل المعتمرين "
    "والمصلين من وإلى المسجد الحرام لموقع محطة التشغيل الموضحه في البند سادسا فقرة رقم 2 ."
)
CLAUSE_TENTH_HEADING = "عاشرًا / العناوين المعتمدة للطرفين  :"
CLAUSE_ELEVENTH_HEADING = "الحادي عشر / المستندات المرفقة بالعقد"
ATTACHED_DOCUMENTS = (
    "نسخة من السجل التجاري الخاص بكلا الطرفين",
    "نسخة من تصنيف هيئة السياحة الخاص بفندق / فنادق الطرف الثاني المتعاقد عليها  "
    "لهذا العقد، او تصريح إسكان الحج لعام {season} بحد ادنى ",
)
CLAUSE_TWELFTH = (
    "الثاني عشر / في حالة نشوء أي خلاف أو نزاع لا قدر الله حول تفسير أو تنفيذ أي بند "
    "من بنود هذا الـــعقد يتم اللجوء إلى المحاكم المختصة بالمملكة العربية السعودية "
    "للفصل في هذا النزاع."
)
CLAUSE_THIRTEENTH = (
    "الثالث عشر / حرر هذا العقد من نسختين أصلية نسخة بيد كل طرف للعمل بموجبها عند اللزوم."
)
SIGN_INTRO = "وعليه جرى التوقيع ... "


# ---------------------------------------------------------------------------
# البيانات المتغيرة
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ContractData:
    season: str = "1448"
    contract_date: date = date(2026, 12, 1)
    hijri_date: str = "21/06/1448"
    weekday_ar: str = "الثلاثاء"
    weekday_en: str = "Tuesday"
    first_party_name: str = "شركة بروج العالم للنقل البري"
    first_party_address: str = "مكة المكرمة"
    first_party_register: str = "4031072935"
    first_party_tax: str = "301308958700003"
    first_party_representative: str = "محمد علي الجائفي"
    first_party_role: str = "مدير تشغيل"
    first_party_email: str = "brouj.alalm@deafah.com"
    first_party_mobile: str = "0555821068"
    second_party_name: str = "فندق أمجاد الضيافة"
    second_party_address: str = "مكة المكرمة"
    second_party_register: str = "4031057628"
    second_party_tax: str = "311148983600003"
    second_party_representative: str = "علي عياش المزجاجي"
    second_party_role: str = "رئيس مجلس الإدارة"
    second_party_email: str = "mol@deafah.com"
    second_party_mobile: str = "0555501276"
    hotel_group: str = "مجموعة الضيافة العالمية للإدارة والاستثمار"
    bus_type: str = "سيتي باص"
    drivers_count: int = 12
    pilgrims_count: int = 1200
    buses_count: int = 6
    working_hours: str = "24 ساعة منها 2 ساعة لتعبئة الديزل وتنظيف الحافلة"
    station: str = "جبل الكعبة"
    route_type: str = "مسار ترددي"
    month_name: str = "ديسمبر"
    start_date: date = date(2026, 12, 1)
    end_date: date = date(2026, 12, 31)
    days_count: int = 31
    daily_price: float = 1500.0
    daily_price_incl_vat: float = 1725.0
    bank_name: str = "بنك الجزيرة"
    bank_account: str = "SA78 6010 0005 0950 1152 7001"
    first_contract_role: str = "مسئول العقود"
    first_contract_phone: str = "0500443045"
    second_contract_role: str = "مسئول التشغيل"
    second_contract_phone: str = "0500184183"


PRESETS: dict[str, ContractData] = {
    "فندق أمجاد الضيافة": ContractData(),
    "فندق رياض الضيافة": ContractData(
        second_party_name="فندق رياض الضيافة",
        second_party_register="4031062576",
        drivers_count=2,
        pilgrims_count=200,
        buses_count=1,
    ),
}
DEFAULT_PRESET = "فندق أمجاد الضيافة"


def preset_values(name: str) -> dict[str, object]:
    """يعيد قيم النموذج المختار بأسماء مفاتيح عناصر الواجهة."""
    data = PRESETS.get(name, PRESETS[DEFAULT_PRESET])
    return {f"contract_{field.name}": getattr(data, field.name) for field in fields(data)}


_WEEKDAYS_AR = (
    "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"
)


def days_count(data: ContractData) -> int:
    """عدد أيام التشغيل من تاريخ البداية إلى نهاية العقد شاملة."""
    return max(1, (data.end_date - data.start_date).days + 1)


def hijri_date_from_gregorian(value: date) -> str:
    """التاريخ الهجري (تقويم أم القرى) الموافق للتاريخ الميلادي المختار."""
    try:
        from hijridate import Gregorian

        year, month, day = Gregorian(
            value.year, value.month, value.day
        ).to_hijri().datetuple()
        return f"{day:02d}/{month:02d}/{year}"
    except Exception:
        return ""


def weekday_labels(day: date) -> tuple[str, str]:
    """اسم اليوم بالعربية والإنجليزية للتاريخ المختار."""
    return _WEEKDAYS_AR[day.weekday()], day.strftime("%A")


def _weekday_labels(day: date) -> tuple[str, str]:
    return weekday_labels(day)


def counts_from_buses(buses_count: int) -> tuple[int, int]:
    """(عدد السائقين، عدد الحجاج) = (حافلات × 2، حافلات × 200)."""
    buses = max(0, int(buses_count or 0))
    return buses * 2, buses * 200


VAT_RATE = 0.15


def price_with_vat(price: float) -> float:
    """السعر شامل الضريبة = السعر قبل الضريبة مضافاً إليه 15%."""
    return round(float(price or 0) * (1 + VAT_RATE), 2)


def contract_total(data: ContractData) -> int:
    """الإجمالي = السعر شامل الضريبة × عدد الحافلات × عدد الأيام."""
    return int(
        round(float(data.daily_price_incl_vat) * int(data.buses_count) * days_count(data))
    )


def _fmt_number(value: object) -> str:
    number = float(value or 0)
    return f"{number:.0f}" if number.is_integer() else f"{number:.2f}"


def _fmt_date(value: date) -> str:
    return value.strftime("%Y/%m/%d")


# ---------------------------------------------------------------------------
# الأنماط وأدوات التخطيط
# ---------------------------------------------------------------------------
def _styles() -> dict[str, ParagraphStyle]:
    body_font, bold_font = register_fonts()
    return {
        "masthead": ParagraphStyle(
            "contract_masthead", fontName=bold_font, fontSize=15, leading=19,
            alignment=TA_CENTER, textColor=GREEN,
        ),
        "masthead_sub": ParagraphStyle(
            "contract_masthead_sub", fontName=body_font, fontSize=9.5, leading=13,
            alignment=TA_CENTER, textColor=MUTED,
        ),
        "brand": ParagraphStyle(
            "contract_brand", fontName=bold_font, fontSize=8.5, leading=12,
            alignment=TA_CENTER, textColor=INK,
        ),
        "capital": ParagraphStyle(
            "contract_capital", fontName=body_font, fontSize=8, leading=11,
            alignment=TA_CENTER, textColor=MUTED,
        ),
        "meta_label": ParagraphStyle(
            "contract_meta_label", fontName=bold_font, fontSize=8.2, leading=11,
            alignment=TA_CENTER, textColor=GREEN,
        ),
        "meta_value": ParagraphStyle(
            "contract_meta_value", fontName=body_font, fontSize=8.8, leading=12,
            alignment=TA_CENTER, textColor=INK,
        ),
        "lead": ParagraphStyle(
            "contract_lead", fontName=bold_font, fontSize=9.5, leading=14,
            alignment=TA_RIGHT, textColor=INK, spaceAfter=5,
        ),
        "section": ParagraphStyle(
            "contract_section", fontName=bold_font, fontSize=10, leading=14,
            alignment=TA_RIGHT, textColor=GREEN,
        ),
        "clause": ParagraphStyle(
            "contract_clause", fontName=body_font, fontSize=8.8, leading=13.4,
            alignment=TA_RIGHT, textColor=INK, spaceAfter=4,
        ),
        "marker": ParagraphStyle(
            "contract_marker", fontName=bold_font, fontSize=8.6, leading=13.4,
            alignment=TA_CENTER, textColor=GOLD,
        ),
        "card_title": ParagraphStyle(
            "contract_card_title", fontName=bold_font, fontSize=9, leading=12,
            alignment=TA_CENTER, textColor=WHITE,
        ),
        "cell": ParagraphStyle(
            "contract_cell", fontName=body_font, fontSize=8.4, leading=11.8,
            alignment=TA_RIGHT, textColor=INK,
        ),
        "cell_label": ParagraphStyle(
            "contract_cell_label", fontName=bold_font, fontSize=8.2, leading=11.8,
            alignment=TA_RIGHT, textColor=MUTED,
        ),
        "cell_center": ParagraphStyle(
            "contract_cell_center", fontName=body_font, fontSize=8.4, leading=11.8,
            alignment=TA_CENTER, textColor=INK,
        ),
        "cell_latin": ParagraphStyle(
            "contract_cell_latin", fontName=body_font, fontSize=8, leading=11.8,
            alignment=TA_CENTER, textColor=INK,
        ),
        "note": ParagraphStyle(
            "contract_note", fontName=body_font, fontSize=8, leading=12,
            alignment=TA_RIGHT, textColor=MUTED,
        ),
        "total_label": ParagraphStyle(
            "contract_total_label", fontName=bold_font, fontSize=10, leading=14,
            alignment=TA_RIGHT, textColor=GREEN,
        ),
        "total_value": ParagraphStyle(
            "contract_total_value", fontName=bold_font, fontSize=12, leading=15,
            alignment=TA_CENTER, textColor=INK,
        ),
        "signature": ParagraphStyle(
            "contract_signature", fontName=body_font, fontSize=8.5, leading=12,
            alignment=TA_CENTER, textColor=MUTED,
        ),
        "footer": ParagraphStyle(
            "contract_footer", fontName=body_font, fontSize=7.5, leading=10,
            alignment=TA_CENTER, textColor=MUTED,
        ),
    }


def _ar(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(xml_escape(rtl("" if text is None else str(text))), style)


def _en(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(xml_escape(ltr("" if text is None else str(text))), style)


def _table(rows: list[list[object]], widths: list[float], style: TableStyle) -> Table:
    table = Table(rows, colWidths=widths, hAlign="CENTER")
    table.setStyle(style)
    return table


def _section(text: str, styles: dict[str, ParagraphStyle]) -> Table:
    """عنوان بند بشريط خفيف وخط جانبي — أوضح بصرياً من النص العريض فقط."""
    inner = _ar(text, styles["section"])
    return _table(
        [[inner]],
        [CONTENT_WIDTH],
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                ("LINEAFTER", (0, 0), (0, 0), 3, GREEN),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        ),
    )


def _card(
    title: str,
    rows: list[tuple[str, object]],
    styles: dict[str, ParagraphStyle],
    width: float,
    *,
    latin: set[str] | None = None,
) -> Table:
    """بطاقة عنوان + صفوف «عنوان/قيمة»؛ العمود الأيمن للعناوين."""
    latin = latin or set()
    data: list[list[object]] = [[Paragraph(rtl(title), styles["card_title"]), ""]]
    for label, value in rows:
        value_cell = (
            _en(value, styles["cell_latin"])
            if label in latin
            else _ar(value, styles["cell"])
        )
        data.append([value_cell, _ar(label, styles["cell_label"])])
    return _table(
        data,
        [width * 0.62, width * 0.38],
        TableStyle(
            [
                ("SPAN", (0, 0), (1, 0)),
                ("BACKGROUND", (0, 0), (1, 0), GREEN),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 1), (-1, -1), 0.5, LINE),
                ("BACKGROUND", (1, 1), (1, -1), LIGHT),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        ),
    )


def _numbered(
    items: list[str], styles: dict[str, ParagraphStyle], *, bullet: str = ""
) -> Table:
    """بنود مرقّمة أو بنقاط، مع رقم/نقطة في عمود ضيق على اليمين."""
    marker = bullet or None
    rows = [
        [
            _ar(item, styles["clause"]),
            _ar(marker if marker else str(index), styles["marker"]),
        ]
        for index, item in enumerate(items, 1)
    ]
    return _table(
        rows,
        [CONTENT_WIDTH - 22, 22],
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        ),
    )


def _total_band(label: str, value: str, styles: dict[str, ParagraphStyle]) -> Table:
    return _table(
        [[_ar(value, styles["total_value"]), _ar(label, styles["total_label"])]],
        [CONTENT_WIDTH * 0.5, CONTENT_WIDTH * 0.5],
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_GOLD),
                ("BOX", (0, 0), (-1, -1), 1, GOLD),
                ("LINEBEFORE", (0, 0), (0, 0), 1, GOLD),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ]
        ),
    )


def _logo(path: Path, max_width: float, max_height: float) -> Image | None:
    if not path.is_file():
        return None
    try:
        image = Image(str(path))
    except Exception:
        return None
    scale = min(max_width / (image.imageWidth or 1), max_height / (image.imageHeight or 1))
    image.drawWidth = (image.imageWidth or 1) * scale
    image.drawHeight = (image.imageHeight or 1) * scale
    return image


def _masthead(data: ContractData, styles: dict[str, ParagraphStyle]) -> list[object]:
    buroj = (
        _logo(BASE_DIR / "contract_burooj_logo.jpeg", 42, 42)
        or _logo(LOGO_CIRCLE_PATH, 42, 42)
        or _logo(LOGO_PATH, 42, 42)
    )
    hospitality = _logo(BASE_DIR / "Deafah.png", 62, 34) or _logo(
        HOSPITALITY_LOGO_PATH, 62, 34
    )
    left = [hospitality] if hospitality else []
    left.append(_ar(data.second_party_name, styles["brand"]))
    right = [buroj] if buroj else []
    right.append(_ar(data.first_party_name, styles["brand"]))
    identity = _table(
        [[left, [_ar("عقد نقل مصلين", styles["masthead"]),
                 _ar(f"موسم عمرة {data.season}", styles["masthead_sub"])], right]],
        [CONTENT_WIDTH * 0.28, CONTENT_WIDTH * 0.44, CONTENT_WIDTH * 0.28],
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (0, 0), "LEFT"),
                ("ALIGN", (1, 0), (1, 0), "CENTER"),
                ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        ),
    )
    return [
        identity,
        HRFlowable(width="100%", thickness=1.2, color=GREEN, spaceAfter=3),
        HRFlowable(width="100%", thickness=0.4, color=GOLD, spaceAfter=6),
    ]


def _meta_strip(data: ContractData, styles: dict[str, ParagraphStyle], fmt: dict[str, object]) -> Table:
    weekday_ar, weekday_en = _weekday_labels(data.contract_date)
    cells = [
        (
            _ar(data.hijri_date, styles["meta_value"]),
            _ar("الموافق", styles["meta_label"]),
        ),
        (
            _ar(_fmt_date(data.contract_date), styles["meta_value"]),
            _ar("التاريخ", styles["meta_label"]),
        ),
        (
            _ar(f"{weekday_ar} {weekday_en}", styles["meta_value"]),
            _ar("اليوم", styles["meta_label"]),
        ),
    ]
    row = [cell for value, label in cells for cell in (value, label)]
    return _table(
        [row],
        [CONTENT_WIDTH / 6] * 6,
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        ),
    )


def _signature_block(data: ContractData, styles: dict[str, ParagraphStyle]) -> Table:
    rows = [
        [
            _ar(data.second_party_name, styles["cell"]),
            _ar(data.first_party_name, styles["cell"]),
        ],
        [
            _ar(data.second_party_representative, styles["cell"]),
            _ar(data.first_party_representative, styles["cell"]),
        ],
        [
            _ar(data.second_party_role, styles["cell"]),
            _ar(data.first_party_role, styles["cell"]),
        ],
        [
            _ar("التوقيع / الختم", styles["signature"]),
            _ar("التوقيع / الختم", styles["signature"]),
        ],
        ["", ""],
    ]
    table = _table(
        rows,
        [CONTENT_WIDTH / 2, CONTENT_WIDTH / 2],
        TableStyle(
            [
                ("SPAN", (0, 0), (0, 0)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BACKGROUND", (0, 0), (-1, 2), LIGHT),
                ("BOX", (0, 0), (-1, 2), 0.5, LINE),
                ("LINEBELOW", (0, 1), (-1, 1), 0.4, LINE),
                ("LINEBELOW", (0, 2), (-1, 2), 0.4, LINE),
                ("LINEABOVE", (0, 4), (-1, 4), 0.8, INK),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        ),
    )
    return table


def _page_footer(canvas: object, doc: object) -> None:
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.4)
    canvas.line(MARGIN_X, 13 * mm, PAGE_WIDTH - MARGIN_X, 13 * mm)
    canvas.setFont("ArabicBody", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawCentredString(
        PAGE_WIDTH / 2,
        9 * mm,
        rtl(f"شركة بروج العالم للنقل   •   صفحة {doc.page}"),
    )
    canvas.restoreState()


# ---------------------------------------------------------------------------
# بناء المستند
# ---------------------------------------------------------------------------
def _build_styled_pdf(data: ContractData) -> bytes:
    """مولّد احتياطي إن لم يتوفر قالب Excel الأصلي."""

    styles = _styles()
    story: list[object] = []
    total = _fmt_number(contract_total(data))
    operating_days = days_count(data)
    season = str(data.season or "").strip()
    fmt = dict(
        season=season,
        station=data.station,
        month=data.month_name,
        date=_fmt_date(data.start_date),
    )

    story.extend(_masthead(data, styles))
    story.append(Spacer(1, 10))
    story.append(_meta_strip(data, styles, fmt))
    story.append(Spacer(1, 12))
    story.append(_ar("بعون الله وتوفيقه تم الاتفاق بين كل من:", styles["lead"]))

    # الطرف الأول يميناً ثم الطرف الثاني يساراً.
    parties = _table(
        [
            [
                _card(
                    "الطرف الثاني",
                    [
                        ("الاسم", data.second_party_name),
                        ("يمثلها", data.second_party_representative),
                        ("بصفته", data.second_party_role),
                        ("السجل التجاري", data.second_party_register),
                        ("الرقم الضريبي", data.second_party_tax),
                        ("البريد الالكتروني", data.second_party_email),
                        ("رقم الجوال", data.second_party_mobile),
                        ("العنوان", data.second_party_address),
                    ],
                    styles,
                    CONTENT_WIDTH / 2,
                    latin={"البريد الالكتروني"},
                ),
                _card(
                    "الطرف الأول",
                    [
                        ("الاسم", data.first_party_name),
                        ("يمثله", data.first_party_representative),
                        ("بصفته", data.first_party_role),
                        ("السجل التجاري", data.first_party_register),
                        ("الرقم الضريبي", data.first_party_tax),
                        ("البريد الالكتروني", data.first_party_email),
                        ("رقم الجوال", data.first_party_mobile),
                        ("العنوان", data.first_party_address),
                    ],
                    styles,
                    CONTENT_WIDTH / 2,
                    latin={"البريد الالكتروني"},
                ),
            ]
        ],
        [CONTENT_WIDTH / 2, CONTENT_WIDTH / 2],
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
            ]
        ),
    )
    story.append(parties)
    story.append(Spacer(1, 9))
    story.append(_ar(ACKNOWLEDGE, styles["lead"]))
    story.append(_ar(PREAMBLE, styles["clause"]))
    story.append(Spacer(1, 4))
    story.append(_ar(CLAUSE_FIRST, styles["clause"]))
    story.append(_ar(CLAUSE_SECOND.format(**fmt), styles["clause"]))

    # ثالثاً: الأسعار
    story.append(Spacer(1, 5))
    story.append(_section("ثالثًا/ قائمة الأسعار المعتمدة :", styles))
    story.append(Spacer(1, 6))
    story.append(
        _table(
            [
                [
                    _ar("السعر شامل الضريبة", styles["cell_label"]),
                    _ar("سعر الايجار اليومي", styles["cell_label"]),
                    _ar("عقد شهري 2026", styles["cell_label"]),
                    _ar("المسار", styles["cell_label"]),
                ],
                [
                    _ar(_fmt_number(data.daily_price_incl_vat), styles["cell_center"]),
                    _ar(_fmt_number(data.daily_price), styles["cell_center"]),
                    _ar(data.month_name, styles["cell_center"]),
                    _ar("نقل المصلين", styles["cell_center"]),
                ],
            ],
            [CONTENT_WIDTH * ratio for ratio in (0.28, 0.24, 0.22, 0.26)],
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), GREEN),
                    ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                    ("BACKGROUND", (0, 1), (-1, 1), LIGHT),
                    ("GRID", (0, 0), (-1, -1), 0.5, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            ),
        )
    )
    story.append(Spacer(1, 4))
    story.append(_ar(f"* {PRICE_NOTE}", styles["note"]))

    # رابعاً: تفاصيل العقد
    story.append(Spacer(1, 7))
    story.append(_section("رابعًا / تفاصيل العقد   :", styles))
    story.append(Spacer(1, 6))
    story.append(
        _table(
            [
                [
                    _card(
                        "بيانات الفندق والتشغيل",
                        [
                            ("اسم الفندق", data.hotel_group),
                            ("محطة التشغيل", data.station),
                            ("عدد الحجاج", _fmt_number(data.pilgrims_count)),
                            ("أوقات العمل", data.working_hours),
                        ],
                        styles,
                        CONTENT_WIDTH / 2,
                    ),
                    _card(
                        "بيانات الحافلات",
                        [
                            ("نوع الحافلات", data.bus_type),
                            ("عدد السائقين", str(data.drivers_count)),
                            ("شهر التشغيل", data.month_name),
                            ("سنة العقد", _fmt_date(data.start_date)[:4]),
                        ],
                        styles,
                        CONTENT_WIDTH / 2,
                    ),
                ]
            ],
            [CONTENT_WIDTH / 2, CONTENT_WIDTH / 2],
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (0, 0), 0),
                    ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ]
            ),
        )
    )
    story.append(Spacer(1, 6))
    period_rows = [
        ["", "", _fmt_date(data.end_date), "إلى", _fmt_date(data.start_date), "من"],
        ["", "", data.route_type, "نوع المسار", str(data.buses_count), "عدد الحافلات"],
        [
            "",
            "",
            _fmt_number(data.daily_price_incl_vat),
            "السعر شامل الضريبة",
            str(operating_days),
            "عدد الأيام",
        ],
    ]
    period_rows = [[cell for cell in row[2:]] for row in period_rows]
    story.append(
        _table(
            period_rows,
            [CONTENT_WIDTH * ratio for ratio in (0.27, 0.23, 0.27, 0.23)],
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, LINE),
                    ("BACKGROUND", (1, 0), (1, -1), LIGHT),
                    ("BACKGROUND", (3, 0), (3, -1), LIGHT),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            ),
        )
    )
    story.append(Spacer(1, 5))
    story.append(_total_band("اجمالي قيمة العقد (ريال سعودي)", total, styles))

    # خامساً: السداد
    story.append(Spacer(1, 8))
    story.append(_section("خامسًا / تفاصيل العقد ومدته طريقة السداد:", styles))
    story.append(Spacer(1, 6))
    story.append(
        _table(
            [
                [
                    _ar(total, styles["total_value"]),
                    _ar("اجمالي القيمة التقديرية للعقد  مبلغ وقدره", styles["cell_label"]),
                ]
            ],
            [CONTENT_WIDTH * 0.3, CONTENT_WIDTH * 0.7],
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), LIGHT_GOLD),
                    ("BOX", (0, 0), (-1, -1), 0.6, GOLD),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            ),
        )
    )
    story.append(Spacer(1, 5))
    story.append(_numbered([line.format(**fmt) for line in PAYMENT_BEFORE_BANK], styles))
    story.append(Spacer(1, 4))
    story.append(
        _card(
            "بيانات الحساب البنكي",
            [
                ("اسم البنك", data.bank_name),
                ("رقم الحساب", data.bank_account),
                ("اسم صاحب الحساب", data.first_party_name),
            ],
            styles,
            CONTENT_WIDTH,
            latin={"رقم الحساب"},
        )
    )
    story.append(Spacer(1, 5))
    story.append(_numbered(list(PAYMENT_AFTER_BANK), styles, bullet="•"))

    # بقية البنود
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=0.8, color=LINE, spaceAfter=6))

    story.append(_section(CLAUSE_SIXTH_HEADING, styles))
    story.append(Spacer(1, 5))
    story.append(_numbered(list(CLAUSE_SIXTH), styles))

    story.append(Spacer(1, 7))
    story.append(_section(CLAUSE_SEVENTH_HEADING, styles))
    story.append(Spacer(1, 5))
    story.append(_numbered([line.format(**fmt) for line in CLAUSE_SEVENTH], styles))

    story.append(Spacer(1, 7))
    story.append(_section(CLAUSE_EIGHTH_HEADING, styles))
    story.append(Spacer(1, 5))
    story.append(_numbered([line.format(**fmt) for line in CLAUSE_EIGHTH], styles))

    story.append(Spacer(1, 6))
    story.append(_ar(CLAUSE_NINTH.format(**fmt), styles["clause"]))

    story.append(Spacer(1, 7))
    story.append(_section(CLAUSE_TENTH_HEADING, styles))
    story.append(Spacer(1, 5))
    story.append(
        _card(
            "العناوين المعتمدة",
            [
                ("الطرف الأول", f"{data.first_contract_role} — {data.first_contract_phone} — {data.first_party_email}"),
                ("الطرف الثاني", f"{data.second_contract_role} — {data.second_contract_phone} — {data.second_party_email}"),
            ],
            styles,
            CONTENT_WIDTH,
            latin={"الطرف الأول", "الطرف الثاني"},
        )
    )

    story.append(Spacer(1, 7))
    story.append(_section(CLAUSE_ELEVENTH_HEADING, styles))
    story.append(Spacer(1, 5))
    story.append(_numbered([doc.format(**fmt) for doc in ATTACHED_DOCUMENTS], styles, bullet="•"))

    story.append(Spacer(1, 6))
    story.append(_ar(CLAUSE_TWELFTH, styles["clause"]))
    story.append(_ar(CLAUSE_THIRTEENTH, styles["clause"]))

    story.append(Spacer(1, 14))
    story.append(KeepTogether([_ar(SIGN_INTRO, styles["lead"]), _signature_block(data, styles)]))

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=MARGIN_X,
        leftMargin=MARGIN_X,
        topMargin=MARGIN_Y,
        bottomMargin=MARGIN_Y,
        title=f"عقد نقل مصلين - {data.second_party_name} - {data.season}",
        author="شركة بروج العالم للنقل",
    )
    document.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return buffer.getvalue()


def build_contract_pdf(data: ContractData | None = None) -> bytes:
    """يطبع العقد من قالب Excel المعتمد، ويرجع للمولّد الداخلي عند غيابه."""
    data = data or PRESETS[DEFAULT_PRESET]
    try:
        from .contract_sheet import TEMPLATE_PATH, render as render_sheet

        if TEMPLATE_PATH.is_file():
            return render_sheet(data, TEMPLATE_PATH)
    except Exception:
        pass
    return _build_styled_pdf(data)
