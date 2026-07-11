from __future__ import annotations

import logging
from pathlib import Path

import asyncpg
import httpx

from parser.database.mapper import SkippedNoBarcode, map_to_products_row
from parser.database.repository import upsert_product
from parser.images.downloader import download_product_image
from parser.sources.green_dostavka.client import GreenDostavkaClient
from parser.sources.green_dostavka.normalizer import has_nutrition

logger = logging.getLogger("parser.pipeline")


class RunStats:
    def __init__(self) -> None:
        self.processed = 0
        self.saved = 0
        self.skipped_no_barcode = 0
        self.skipped_no_nutrition = 0
        self.failed = 0

    def summary(self) -> str:
        return (
            f"Обработано: {self.processed}, сохранено: {self.saved}, "
            f"пропущено (нет БЖУ): {self.skipped_no_nutrition}, "
            f"пропущено (нет штрихкода): {self.skipped_no_barcode}, ошибок: {self.failed}"
        )


async def run_full_import(*, pool: asyncpg.Pool, project_root: Path) -> RunStats:
    stats = RunStats()
    client = GreenDostavkaClient()
    skipped_log_path = project_root / "logs" / "skipped_no_barcode.log"
    skipped_nutrition_log_path = project_root / "logs" / "skipped_no_nutrition.log"
    skipped_log_path.parent.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(follow_redirects=True) as image_http:
        try:
            categories = await client.fetch_categories()
            logger.info("Найдено категорий: %s", len(categories))

            with (
                skipped_log_path.open("a", encoding="utf-8") as skipped_log,
                skipped_nutrition_log_path.open("a", encoding="utf-8") as skipped_nutrition_log,
            ):
                for category in categories:
                    async for ref in client.fetch_product_refs(category):
                        stats.processed += 1
                        try:
                            product = await client.fetch_product(ref)
                        except Exception:
                            logger.exception("Ошибка при получении товара %s", ref.url)
                            stats.failed += 1
                            continue

                        if product is None:
                            stats.failed += 1
                            continue

                        # Фильтр "только продукты питания": без БЖУ в описании
                        # товар не интересен — пропускаем до скачивания картинки.
                        if not has_nutrition(product.attributes):
                            stats.skipped_no_nutrition += 1
                            skipped_nutrition_log.write(f"{product.url}\t{product.name}\n")
                            continue

                        image_path = None
                        if product.barcode and product.image_urls:
                            image_path = await download_product_image(
                                image_http,
                                image_url=product.image_urls[0],
                                barcode=product.barcode,
                                project_root=project_root,
                            )

                        try:
                            row = map_to_products_row(product, image_path=image_path)
                        except SkippedNoBarcode:
                            stats.skipped_no_barcode += 1
                            skipped_log.write(f"{product.url}\t{product.name}\n")
                            continue

                        await upsert_product(pool, row)
                        stats.saved += 1

                        if stats.processed % 50 == 0:
                            logger.info("Промежуточно: %s", stats.summary())
        finally:
            await client.aclose()

    logger.info("Готово. %s", stats.summary())
    return stats
