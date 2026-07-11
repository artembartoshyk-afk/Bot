import asyncio
import csv
from decimal import Decimal, InvalidOperation

import asyncpg

from app.config import (
    DATABASE_URL,
    DB_HOST,
    DB_NAME,
    DB_PORT,
    DB_USER,
    PROJECT_ROOT,
    database_connection_settings,
)


CSV_PATH = PROJECT_ROOT / "data" / "bars_clean.csv"
SCHEMA_PATH = PROJECT_ROOT / "schema.sql"


def to_decimal(value: str) -> Decimal | None:
    value = (value or "").strip().replace(",", ".")
    if not value:
        return None

    try:
        return Decimal(value)
    except InvalidOperation:
        return None


async def create_connection() -> asyncpg.Connection:
    if DATABASE_URL:
        return await asyncpg.connect(dsn=DATABASE_URL, ssl=False, timeout=10)

    return await asyncpg.connect(**database_connection_settings())


async def main() -> None:
    print(f"Подключение к PostgreSQL: {DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

    conn = await create_connection()

    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        await conn.execute(schema_sql)

        with CSV_PATH.open("r", encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            rows = list(reader)

        query = """
            INSERT INTO products (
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
                kj
            )
            VALUES (
                $1, $2, $3, $4, $5, $6,
                $7, $8, $9, $10, $11, $12
            )
            ON CONFLICT (barcode)
            DO UPDATE SET
                name = EXCLUDED.name,
                brand = EXCLUDED.brand,
                image_path = EXCLUDED.image_path,
                weight_value = EXCLUDED.weight_value,
                weight_unit = EXCLUDED.weight_unit,
                ingredients = EXCLUDED.ingredients,
                proteins = EXCLUDED.proteins,
                fats = EXCLUDED.fats,
                carbohydrates = EXCLUDED.carbohydrates,
                kcal = EXCLUDED.kcal,
                kj = EXCLUDED.kj,
                updated_at = CURRENT_TIMESTAMP;
        """

        imported = 0

        for row in rows:
            await conn.execute(
                query,
                row["barcode"].strip(),
                row["name"].strip(),
                row["brand"].strip() or None,
                row["image_path"].strip() or None,
                to_decimal(row["weight_value"]),
                row["weight_unit"].strip() or None,
                row["ingredients"].strip() or None,
                to_decimal(row["proteins"]),
                to_decimal(row["fats"]),
                to_decimal(row["carbohydrates"]),
                to_decimal(row["kcal"]),
                to_decimal(row["kj"]),
            )
            imported += 1

        print(f"Импорт завершён. Загружено/обновлено товаров: {imported}")

    finally:
        await conn.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except asyncpg.InvalidPasswordError:
        print("Ошибка: неправильный пароль PostgreSQL. Проверь DB_PASSWORD в .env.")
        raise SystemExit(1)
    except asyncpg.InvalidCatalogNameError:
        print("Ошибка: база bars_db не найдена. Сначала создай её командой createdb.")
        raise SystemExit(1)
    except OSError as exc:
        print("Не удалось подключиться к PostgreSQL.")
        print("Проверь, что служба postgresql-x64-18 запущена, а DB_HOST в .env = 127.0.0.1.")
        print(f"Техническая ошибка: {exc}")
        raise SystemExit(1)
