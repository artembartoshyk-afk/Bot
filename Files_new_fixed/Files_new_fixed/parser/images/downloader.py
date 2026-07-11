from __future__ import annotations

import logging
from pathlib import Path

import httpx

logger = logging.getLogger("parser.images")

IMAGES_SUBDIR = "images"  # PROJECT_ROOT / images / {barcode}.jpg — так бот найдёт файл


async def download_product_image(
    client: httpx.AsyncClient,
    *,
    image_url: str,
    barcode: str,
    project_root: Path,
) -> str | None:
    """Скачивает изображение и возвращает image_path ОТНОСИТЕЛЬНО project_root —
    именно в таком виде его ожидает bot.py (`PROJECT_ROOT / str(image_path)`).

    Берётся первое/самое крупное изображение с карточки — это то, что видит
    find_similar_products() как эталон, так что важно не размытая миниатюра.
    """

    try:
        response = await client.get(image_url, timeout=15.0)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Не удалось скачать изображение %s: %s", image_url, exc)
        return None

    suffix = Path(image_url.split("?")[0]).suffix or ".jpg"
    relative_path = Path(IMAGES_SUBDIR) / f"{barcode}{suffix}"
    full_path = project_root / relative_path
    full_path.parent.mkdir(parents=True, exist_ok=True)

    full_path.write_bytes(response.content)
    return str(relative_path)
