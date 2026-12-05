"""عقود نقل المصلين: بيانات متغيرة وصيغة عقد ثابتة مع تصدير PDF للطباعة."""

from __future__ import annotations

from dataclasses import fields, replace
from datetime import date, datetime

import streamlit as st

from core import auth, contracts, ui
from core.utils import clean_text

auth.require_login()
ui.page_header(
    "عقود نقل المصلين",
    "صيغة عقد ثابتة وبيانات متغيرة — تجهيز العقد للطباعة بصيغة PDF",
    "📄",
)

st.caption(
    "نصوص البنود والعناوين ثابتة مثل نماذج أمجاد ورياض. غيّر البيانات أدناه "
    "ثم جهّز العقد؛ لا يتم حفظ أي بيانات في قاعدة النظام."
)


def _hijri_from_date(value) -> str:
    """التاريخ الهجري (أم القرى) للتاريخ الميلادي المختار."""
    try:
        from hijridate import Gregorian

        year, month, day = Gregorian(
            value.year, value.month, value.day
        ).to_hijri().datetuple()
        return f"{day:02d}/{month:02d}/{year}"
    except Exception:
        return ""


def _weekday_from_date(value: date) -> tuple[str, str]:
    """اسم اليوم بالعربية والإنجليزية للتاريخ الميلادي المختار."""
    try:
        return contracts.weekday_labels(value)
    except Exception:
        return "", ""


def _sync_hijri_date() -> None:
    """يحدّث التاريخ الهجري واسم اليوم تلقائياً من التاريخ الميلادي المختار."""
    selected = st.session_state.get("contract_contract_date")
    if selected:
        st.session_state["contract_hijri_date"] = _hijri_from_date(selected)
        weekday_ar, weekday_en = _weekday_from_date(selected)
        st.session_state["contract_weekday_ar"] = weekday_ar
        st.session_state["contract_weekday_en"] = weekday_en


def _load_preset() -> None:
    """ينسخ قيم النموذج المختار إلى حقول النموذج."""
    st.session_state.update(
        contracts.preset_values(st.session_state["contract_preset"])
    )
    _sync_hijri_date()


st.session_state.setdefault("contract_preset", contracts.DEFAULT_PRESET)
st.selectbox(
    "نموذج سريع",
    options=list(contracts.PRESETS),
    key="contract_preset",
    on_change=_load_preset,
    help="اختر نموذجاً جاهزاً ثم عدّل أي حقل قبل تجهيز العقد.",
)

_defaults_data = contracts.PRESETS[contracts.DEFAULT_PRESET]
_defaults = contracts.preset_values(contracts.DEFAULT_PRESET)
for _key, _value in _defaults.items():
    st.session_state.setdefault(_key, _value)


def _data_from_form() -> contracts.ContractData:
    values: dict[str, object] = {}
    for field in fields(contracts.ContractData):
        value = st.session_state.get(
            f"contract_{field.name}", getattr(_defaults_data, field.name)
        )
        values[field.name] = (
            clean_text(str(value), 300) if isinstance(value, str) else value
        )
    data = contracts.ContractData(**values)
    # القيم المشتقة تُحسب دائماً من الحافلات والسعر والتاريخ، لا تُؤخذ يدوياً.
    drivers, pilgrims = contracts.counts_from_buses(data.buses_count)
    weekday_ar, weekday_en = _weekday_from_date(data.contract_date)
    return replace(
        data,
        drivers_count=drivers,
        pilgrims_count=pilgrims,
        daily_price_incl_vat=contracts.price_with_vat(data.daily_price),
        weekday_ar=weekday_ar or data.weekday_ar,
        weekday_en=weekday_en or data.weekday_en,
    )


# الحقول الثلاثة خارج النموذج حتى يعمل تحديث التاريخ الهجري فور تغيير الميلادي.
st.markdown("##### بيانات العقد")
first, second, third = st.columns(3)
with first:
    st.text_input("موسم العمرة (هـ)", key="contract_season")
with second:
    st.date_input(
        "تاريخ تحرير العقد",
        key="contract_contract_date",
        on_change=_sync_hijri_date,
    )
with third:
    st.text_input(
        "التاريخ الموافق (هـ)",
        key="contract_hijri_date",
        help="يُحسب تلقائياً من التاريخ الميلادي المختار (تقويم أم القرى).",
    )

with st.form("pilgrim_contract_form"):
    st.markdown("---")
    st.markdown("##### الطرف الأول — شركة بروج العالم للنقل البري")
    first, second, third = st.columns(3)
    with first:
        st.text_input("اسم الطرف الأول", key="contract_first_party_name")
        st.text_input("السجل التجاري", key="contract_first_party_register")
        st.text_input("الرقم الضريبي", key="contract_first_party_tax")
    with second:
        st.text_input("يمثله", key="contract_first_party_representative")
        st.text_input("بصفته", key="contract_first_party_role")
        st.text_input("العنوان", key="contract_first_party_address")
    with third:
        st.text_input("البريد الالكتروني", key="contract_first_party_email")
        st.text_input("رقم الجوال", key="contract_first_party_mobile")

    st.markdown("---")
    st.markdown("##### الطرف الثاني — الفندق / مجموعة الضيافة")
    first, second, third = st.columns(3)
    with first:
        st.text_input("اسم الطرف الثاني", key="contract_second_party_name")
        st.text_input("السجل التجاري", key="contract_second_party_register")
        st.text_input("الرقم الضريبي", key="contract_second_party_tax")
    with second:
        st.text_input("يمثلها", key="contract_second_party_representative")
        st.text_input("بصفته", key="contract_second_party_role")
        st.text_input("العنوان", key="contract_second_party_address")
    with third:
        st.text_input("البريد الالكتروني", key="contract_second_party_email")
        st.text_input("رقم الجوال", key="contract_second_party_mobile")

    st.markdown("---")
    st.markdown("##### تفاصيل التشغيل والأسعار")
    st.session_state["contract_drivers_display"], st.session_state[
        "contract_pilgrims_display"
    ] = contracts.counts_from_buses(
        int(st.session_state.get("contract_buses_count", _defaults_data.buses_count) or 0)
    )
    first, second, third = st.columns(3)
    with first:
        st.text_input("اسم الفندق / المجموعة", key="contract_hotel_group")
        st.text_input("نوع الحافلات", key="contract_bus_type")
        st.number_input(
            "عدد السائقين (تلقائي = الحافلات × 2)",
            min_value=0,
            step=1,
            disabled=True,
            key="contract_drivers_display",
        )
    with second:
        st.number_input(
            "عدد الحجاج (تلقائي = الحافلات × 200)",
            min_value=0,
            step=1,
            disabled=True,
            key="contract_pilgrims_display",
        )
        st.number_input(
            "عدد الحافلات",
            min_value=1,
            step=1,
            key="contract_buses_count",
        )
        st.text_input("نوع المسار", key="contract_route_type")
    with third:
        st.text_input("محطة التشغيل", key="contract_station")
        st.text_input("شهر التشغيل", key="contract_month_name")
        st.text_input("أوقات العمل", key="contract_working_hours")

    first, second, third = st.columns(3)
    with first:
        st.date_input("من", key="contract_start_date")
    with second:
        st.date_input("إلى", key="contract_end_date")
    with third:
        st.info("عدد الأيام والإجمالي يُحسبان تلقائياً من التواريخ والسعر.")

    st.session_state["contract_incl_vat_display"] = contracts.price_with_vat(
        float(
            st.session_state.get(
                "contract_daily_price", _defaults_data.daily_price
            )
            or 0
        )
    )
    first, second = st.columns(2)
    with first:
        st.number_input(
            "سعر الايجار اليومي",
            min_value=0.0,
            step=50.0,
            key="contract_daily_price",
        )
    with second:
        st.number_input(
            "السعر اليومي شامل الضريبة (تلقائي +15%)",
            min_value=0.0,
            step=0.01,
            disabled=True,
            key="contract_incl_vat_display",
        )
    st.caption(
        "السائقون والحجاج والسعر شامل الضريبة تُحسب تلقائياً من عدد الحافلات "
        "والسعر اليومي ولا يمكن تعديلها يدوياً."
    )

    st.markdown("---")
    st.markdown("##### السداد والبنك")
    first, second, third = st.columns(3)
    with first:
        st.text_input("اسم البنك", key="contract_bank_name")
        st.text_input("رقم الحساب", key="contract_bank_account")
    with second:
        st.text_input("مسئول العقود (الطرف الأول)", key="contract_first_contract_role")
        st.text_input("جوال مسئول العقود", key="contract_first_contract_phone")
    with third:
        st.text_input("مسئول التشغيل (الطرف الثاني)", key="contract_second_contract_role")
        st.text_input("جوال مسئول التشغيل", key="contract_second_contract_phone")

    preview = _data_from_form()
    st.info(
        f"الإجمالي المتوقع: **{contracts.contract_total(preview):,}** ريال "
        f"({contracts.days_count(preview)} يوم × {preview.buses_count} حافلة × "
        f"{preview.daily_price_incl_vat:g} ريال)"
    )

    submitted = st.form_submit_button(
        "⚙️ تجهيز العقد للطباعة",
        type="primary",
        width="stretch",
    )

if submitted:
    pdf_bytes = contracts.build_contract_pdf(_data_from_form())
    name = clean_text(str(st.session_state["contract_second_party_name"]), 80)
    safe_name = "".join(char for char in name if char.isalnum())[:30] or "contract"
    st.session_state["contract_file_name"] = (
        f"pilgrim_contract_{safe_name}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
    )
    st.session_state["contract_file_bytes"] = pdf_bytes
    st.session_state["contract_data_ready"] = True
    st.success("تم تجهيز العقد بصيغة PDF بنجاح.")

if st.session_state.get("contract_data_ready"):
    st.divider()
    st.download_button(
        "🖨️ تحميل وطباعة العقد (PDF)",
        data=st.session_state["contract_file_bytes"],
        file_name=st.session_state["contract_file_name"],
        mime="application/pdf",
        type="primary",
        width="stretch",
        key="download_contract",
    )
    st.caption("ملف PDF جاهز للطباعة أو الحفظ على الجهاز.")
