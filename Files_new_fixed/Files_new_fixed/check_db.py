import asyncio

import asyncpg

from app.config import DB_HOST, DB_NAME, DB_PORT, DB_USER, database_connection_settings


async def main() -> None:
    print(f"Проверяю PostgreSQL: {DB_USER}@{DB_HOST}:{DB_PORT}/{DB_NAME}")
    conn = await asyncpg.connect(**database_connection_settings())
    try:
        version = await conn.fetchval("SELECT version();")
        print("Подключение успешно.")
        print(version)
    finally:
        await conn.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print("Подключение не удалось.")
        print(type(exc).__name__, exc)
        raise SystemExit(1)
