from __future__ import annotations

from typing import Any

from parser.core.interfaces.source_client import RawProduct


class SkippedNoBarcode(Exception):
    """Товар без штрихкода не может попасть в products (barcode NOT NULL UNIQUE)."""


def map_to_products_row(product: RawProduct, *, image_path: str | None) -> dict[str, Any]:
    if not product.barcode:
        raise SkippedNoBarcode(product.url)

    # Решение по brand зафиксировано с пользователем: brand = Производитель.
    brand = product.manufacturer

    return {
        "barcode": product.barcode,
        "name": product.name,
        "brand": brand,
        "image_path": image_path,
        "weight_value": product.weight_value,
        "weight_unit": product.weight_unit,
        "ingredients": product.attributes.get("ingredients"),
        "proteins": product.attributes.get("proteins"),
        "fats": product.attributes.get("fats"),
        "carbohydrates": product.attributes.get("carbohydrates"),
        "kcal": product.attributes.get("kcal"),
        "kj": product.attributes.get("kj"),
    }
