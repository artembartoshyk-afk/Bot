from __future__ import annotations

from typing import Any

import asyncpg

from app.config import DATABASE_URL, database_connection_settings


_pool: asyncpg.Pool | None = None


async def connect_db() -> None:
    """Создаёт пул подключений к PostgreSQL."""
    global _pool

    if _pool is not None:
        return

    if DATABASE_URL:
        _pool = await asyncpg.create_pool(
            dsn=DATABASE_URL,
            ssl=False,
            min_size=1,
            max_size=5,
            timeout=10,
        )
    else:
        _pool = await asyncpg.create_pool(
            **database_connection_settings(),
            min_size=1,
            max_size=5,
        )


async def close_db() -> None:
    """Закрывает пул подключений."""
    global _pool

    if _pool is not None:
        await _pool.close()
        _pool = None


def _require_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("База данных не подключена. Сначала вызови connect_db().")
    return _pool


def row_to_dict(row: asyncpg.Record | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


async def get_product_by_barcode(barcode: str) -> dict[str, Any] | None:
    """Ищет товар по точному штрихкоду."""
    pool = _require_pool()
    clean_barcode = barcode.strip()

    query = """
        SELECT
            id,
            barcode,
            name,
            brand,
            image_path,
            weight_value,
            weight_unit,
            ingredients,
            proteins,
            fats,
            carbohydrates,
            kcal,
            kj,
            created_at,
            updated_at
        FROM products
        WHERE barcode = $1
        LIMIT 1;
    """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, clean_barcode)

    return row_to_dict(row)


async def search_products_by_text(text: str, limit: int = 5) -> list[dict[str, Any]]:
    """Ищет товары по названию, бренду или составу."""
    pool = _require_pool()
    pattern = f"%{text.strip()}%"

    query = """
        SELECT
            id,
            barcode,
            name,
            brand,
            image_path,
            weight_value,
            weight_unit,
            ingredients,
            proteins,
            fats,
            carbohydrates,
            kcal,
            kj,
            created_at,
            updated_at
        FROM products
        WHERE
            name ILIKE $1
            OR brand ILIKE $1
            OR ingredients ILIKE $1
        ORDER BY
            CASE
                WHEN barcode = $2 THEN 0
                WHEN brand ILIKE $1 THEN 1
                WHEN name ILIKE $1 THEN 2
                ELSE 3
            END,
            brand,
            name
        LIMIT $3;
    """

    async with pool.acquire() as conn:
        rows = await conn.fetch(query, pattern, text.strip(), limit)

    return [dict(row) for row in rows]


async def get_products_with_images() -> list[dict[str, Any]]:
    """Возвращает товары, у которых есть эталонное фото."""
    pool = _require_pool()

    query = """
        SELECT
            id,
            barcode,
            name,
            brand,
            image_path,
            weight_value,
            weight_unit,
            ingredients,
            proteins,
            fats,
            carbohydrates,
            kcal,
            kj,
            created_at,
            updated_at
        FROM products
        WHERE image_path IS NOT NULL AND image_path <> ''
        ORDER BY brand, name;
    """

    async with pool.acquire() as conn:
        rows = await conn.fetch(query)

    return [dict(row) for row in rows]


async def save_scan_history(
    telegram_id: int,
    barcode: str | None,
    product_id: int | None,
    source: str,
    success: bool,
) -> None:
    """Сохраняет историю поиска. Ошибка истории не должна ломать бота."""
    pool = _require_pool()

    query = """
        INSERT INTO scan_history (
            telegram_id,
            barcode,
            product_id,
            source,
            success
        )
        VALUES ($1, $2, $3, $4, $5);
    """

    async with pool.acquire() as conn:
        await conn.execute(query, telegram_id, barcode, product_id, source, success)
