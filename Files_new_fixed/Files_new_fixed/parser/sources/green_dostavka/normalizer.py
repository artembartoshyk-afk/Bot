from __future__ import annotations

import logging
import re
from typing import Any

from parser.core.interfaces.source_client import RawProduct

logger = logging.getLogger("parser.sources.green.normalizer")


# --- Извлечение БЖУ/ккал/кДж из свободного текста описания -----------------
#
# На сайте это не отдельное структурированное поле, а часть текста
# "Описание товара" (подтверждено пользователем), поэтому это regex-эвристика,
# а не надёжный парсинг JSON-поля. Паттерны рассчитаны на типовые формулировки
# русскоязычных карточек товара; если ни один паттерн не сработал — поле
# остаётся NULL, это ожидаемое поведение, а не баг.

_NUM = r"(\d+(?:[.,]\d+)?)"

_NUTRITION_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "proteins": [
        re.compile(rf"белки?[:\s]*{_NUM}\s*г", re.IGNORECASE),
        re.compile(rf"{_NUM}\s*г\s*белк", re.IGNORECASE),
    ],
    "fats": [
        re.compile(rf"жиры?[:\s]*{_NUM}\s*г", re.IGNORECASE),
        re.compile(rf"{_NUM}\s*г\s*жир", re.IGNORECASE),
    ],
    "carbohydrates": [
        re.compile(rf"углевод[а-я]*[:\s]*{_NUM}\s*г", re.IGNORECASE),
        re.compile(rf"{_NUM}\s*г\s*углевод", re.IGNORECASE),
    ],
    "kcal": [
        re.compile(rf"{_NUM}\s*ккал", re.IGNORECASE),
        re.compile(rf"калорийность[:\s]*{_NUM}", re.IGNORECASE),
    ],
    "kj": [
        re.compile(rf"{_NUM}\s*кдж", re.IGNORECASE),
    ],
}


def _parse_number(raw: str) -> float:
    return float(raw.replace(",", "."))


def extract_nutrition(description: str | None) -> dict[str, float | None]:
    result: dict[str, float | None] = {
        "proteins": None,
        "fats": None,
        "carbohydrates": None,
        "kcal": None,
        "kj": None,
    }

    if not description:
        return result

    for field_name, patterns in _NUTRITION_PATTERNS.items():
        for pattern in patterns:
            match = pattern.search(description)
            if match:
                try:
                    result[field_name] = _parse_number(match.group(1))
                except (ValueError, IndexError):
                    continue
                break

    return result


# Фильтр "продукт питания": БЖУ считается найденным, только если в описании
# нашлись все три компонента — белки, жиры и углеводы. Ккал/кДж намеренно
# не учитываются: калорийность иногда указывают и у не-еды (корма, добавки),
# а частичное совпадение (одни "белки") чаще ложное срабатывание regex.
_BJU_FIELDS = ("proteins", "fats", "carbohydrates")


def has_nutrition(nutrition: dict[str, Any]) -> bool:
    return all(nutrition.get(field_name) is not None for field_name in _BJU_FIELDS)


# --- Штрихкод ----------------------------------------------------------

_BARCODE_RE = re.compile(r"\b\d{8,14}\b")


def extract_barcode(raw_value: str | None) -> str | None:
    """Валидирует и нормализует штрихкод. Товары без штрихкода намеренно
    отбрасываются на уровне pipeline (см. products.py) — таблица products
    в целевой БД требует NOT NULL UNIQUE.
    """
    if not raw_value:
        return None
    match = _BARCODE_RE.search(raw_value)
    return match.group(0) if match else None


# --- Вес/объём -----------------------------------------------------------

_WEIGHT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(г|кг|мл|л)\b", re.IGNORECASE)

_UNIT_NORMALIZATION = {"г": "g", "кг": "kg", "мл": "ml", "л": "l"}


def extract_weight(name_or_text: str | None) -> tuple[float | None, str | None]:
    if not name_or_text:
        return None, None
    match = _WEIGHT_RE.search(name_or_text)
    if not match:
        return None, None
    try:
        value = _parse_number(match.group(1))
    except ValueError:
        return None, None
    unit = _UNIT_NORMALIZATION.get(match.group(2).lower())
    return value, unit


# --- Основная нормализация ------------------------------------------------
#
# ВАЖНО: ключи в page_props ниже (name/price/manufacturer/...) — гипотеза о
# структуре pageProps, основанная на полях, видимых в отрендеренном тексте
# карточки товара. Реальные имена ключей в JSON могут отличаться (например
# camelCase/snake_case, вложенность типа product.characteristics.manufacturer).
# normalize_from_page_props должен быть первым, что проверяется на реальных
# данных: если парсер начнёт получать много None там, где на сайте видно
# значение — это сигнал поправить пути ниже, а не логическую ошибку.

def normalize_from_page_props(page_props: dict[str, Any], *, site_product_id: str, url: str) -> RawProduct:
    product_raw = page_props.get("product", page_props)

    name = product_raw.get("name") or product_raw.get("title") or ""
    description = product_raw.get("description") or product_raw.get("descriptionHtml")

    manufacturer = (
        product_raw.get("manufacturer")
        or product_raw.get("producer")
        or product_raw.get("characteristics", {}).get("manufacturer")
    )

    nutrition = extract_nutrition(description)
    weight_value, weight_unit = extract_weight(product_raw.get("weight") or name)

    images = product_raw.get("images") or []
    image_urls = [img.get("url") if isinstance(img, dict) else img for img in images]
    image_urls = [u for u in image_urls if u]

    return RawProduct(
        site_product_id=site_product_id,
        url=url,
        name=name,
        barcode=extract_barcode(product_raw.get("barcode")),
        price=_safe_float(product_raw.get("price")),
        price_discounted=_safe_float(product_raw.get("discountPrice") or product_raw.get("oldPrice")),
        manufacturer=manufacturer,
        importer=product_raw.get("importer"),
        country=product_raw.get("country"),
        weight_value=weight_value,
        weight_unit=weight_unit,
        description_raw=description,
        image_urls=image_urls,
        attributes={
            **nutrition,
            "ingredients": product_raw.get("ingredients") or description,
        },
    )


def normalize_from_html_selector(raw: dict[str, Any], *, site_product_id: str, url: str) -> RawProduct:
    """Fallback-нормализация из HtmlSelectorStrategy — гораздо более скудный
    набор полей, т.к. селекторы вытаскивают только явно найденные блоки.
    """
    description = raw.get("description")
    nutrition = extract_nutrition(description)
    weight_value, weight_unit = extract_weight(raw.get("name"))

    return RawProduct(
        site_product_id=site_product_id,
        url=url,
        name=raw.get("name") or "",
        barcode=None,  # штрихкод почти всегда живёт в структурированных данных, не в h1/описании
        price=None,
        price_discounted=None,
        manufacturer=None,
        importer=None,
        country=None,
        weight_value=weight_value,
        weight_unit=weight_unit,
        description_raw=description,
        image_urls=[],
        attributes={**nutrition, "ingredients": description},
    )


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
