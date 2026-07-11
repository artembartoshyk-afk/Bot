from __future__ import annotations

from typing import Any

import asyncpg

# Эта функция задумана как ДОБАВЛЕНИЕ в существующий app/database.py вашего
# бота (тот же _pool, тот же стиль). Здесь — отдельным модулем, чтобы можно
# было явно посмотреть и перенести, не трогая ваш файл автоматически.
#
# Использует переданный pool, а не глобальный _pool отсюда — так модуль
# не завязан на то, где именно живёт подключение (в парсере или в боте).


UPSERT_PRODUCT_QUERY = """
    INSERT INTO products (
        barcode, name, brand, image_path,
        weight_value, weight_unit, ingredients,
        proteins, fats, carbohydrates, kcal, kj,
        updated_at
    )
    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, CURRENT_TIMESTAMP)
    ON CONFLICT (barcode) DO UPDATE SET
        name = EXCLUDED.name,
        brand = COALESCE(EXCLUDED.brand, products.brand),
        image_path = COALESCE(EXCLUDED.image_path, products.image_path),
        weight_value = COALESCE(EXCLUDED.weight_value, products.weight_value),
        weight_unit = COALESCE(EXCLUDED.weight_unit, products.weight_unit),
        ingredients = COALESCE(EXCLUDED.ingredients, products.ingredients),
        proteins = COALESCE(EXCLUDED.proteins, products.proteins),
        fats = COALESCE(EXCLUDED.fats, products.fats),
        carbohydrates = COALESCE(EXCLUDED.carbohydrates, products.carbohydrates),
        kcal = COALESCE(EXCLUDED.kcal, products.kcal),
        kj = COALESCE(EXCLUDED.kj, products.kj),
        updated_at = CURRENT_TIMESTAMP
    RETURNING id;
"""
# COALESCE(new, old) — сознательное решение: если при повторном прогоне
# парсер не смог извлечь какое-то поле (например, БЖУ не нашлось regex'ом
# в этот раз), мы не затираем ранее сохранённое значение пустотой.
# Если нужно строгое перезатирание — заменить на EXCLUDED.<col> напрямую.


async def upsert_product(pool: asyncpg.Pool, row: dict[str, Any]) -> int:
    async with pool.acquire() as conn:
        record = await conn.fetchrow(
            UPSERT_PRODUCT_QUERY,
            row["barcode"],
            row["name"],
            row["brand"],
            row["image_path"],
            row["weight_value"],
            row["weight_unit"],
            row["ingredients"],
            row["proteins"],
            row["fats"],
            row["carbohydrates"],
            row["kcal"],
            row["kj"],
        )
    return record["id"]
