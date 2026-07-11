from __future__ import annotations

import asyncio
import logging

import asyncpg

# Переиспользуем ТЕ ЖЕ настройки подключения, что и бот, а не дублируем их.
from app.config import DATABASE_URL, PROJECT_ROOT, database_connection_settings

from parser.pipeline import run_full_import

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main() -> None:
    if DATABASE_URL:
        pool = await asyncpg.create_pool(dsn=DATABASE_URL, ssl=False, min_size=1, max_size=5)
    else:
        pool = await asyncpg.create_pool(**database_connection_settings(), min_size=1, max_size=5)

    try:
        stats = await run_full_import(pool=pool, project_root=PROJECT_ROOT)
        print(stats.summary())
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
