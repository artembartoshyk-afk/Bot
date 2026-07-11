from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter


def decode_barcode_from_image(image_path: str | Path) -> str | None:
    """
    Пытается считать EAN/UPC-штрихкод с изображения.

    Для работы pyzbar на Windows может понадобиться установленная библиотека ZBar.
    Если она отсутствует, функция просто вернёт None, а бот перейдёт к визуальному поиску.
    """
    try:
        from pyzbar.pyzbar import decode
    except Exception:
        return None

    path = Path(image_path)

    try:
        original = Image.open(path)
    except Exception:
        return None

    variants: list[Image.Image] = []

    # 1. Исходное изображение
    variants.append(original.copy())

    # 2. Чёрно-белое
    gray = original.convert("L")
    variants.append(gray)

    # 3. Увеличенное чёрно-белое
    width, height = gray.size
    variants.append(gray.resize((width * 2, height * 2), Image.Resampling.LANCZOS))

    # 4. Повышенная резкость и контраст
    enhanced = ImageEnhance.Contrast(gray).enhance(1.8)
    enhanced = enhanced.filter(ImageFilter.SHARPEN)
    variants.append(enhanced)

    for image in variants:
        try:
            decoded = decode(image)
        except Exception:
            continue

        if decoded:
            value = decoded[0].data.decode("utf-8", errors="ignore").strip()
            if value:
                return value

    return None


def average_hash(image_path: str | Path, hash_size: int = 16) -> int:
    """
    Строит простой average hash изображения.

    Это не нейросеть, а лёгкий способ получить грубое сходство картинки.
    Для дипломного прототипа подходит как резервный метод после неудачного
    считывания штрихкода.
    """
    image = Image.open(image_path).convert("L")
    image = image.resize((hash_size, hash_size), Image.Resampling.LANCZOS)

    pixels = list(image.getdata())
    mean_value = sum(pixels) / len(pixels)

    bits = 0
    for pixel in pixels:
        bits = (bits << 1) | int(pixel >= mean_value)

    return bits


def hamming_distance(left: int, right: int) -> int:
    """Считает количество отличающихся битов между двумя hash-значениями."""
    return (left ^ right).bit_count()


def find_similar_products(
    user_image_path: str | Path,
    products: list[dict[str, Any]],
    project_root: Path,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """
    Сравнивает фото пользователя с эталонными фото товаров.

    Возвращает список товаров с полями:
    - distance: чем меньше, тем больше сходство;
    - similarity: приблизительная оценка от 0 до 1.
    """
    user_hash = average_hash(user_image_path)
    max_distance = 16 * 16

    matches: list[dict[str, Any]] = []

    for product in products:
        image_path = product.get("image_path")
        if not image_path:
            continue

        reference_path = project_root / str(image_path)
        if not reference_path.exists():
            continue

        try:
            ref_hash = average_hash(reference_path)
        except Exception:
            continue

        distance = hamming_distance(user_hash, ref_hash)
        similarity = max(0.0, 1.0 - distance / max_distance)

        item = dict(product)
        item["distance"] = distance
        item["similarity"] = similarity
        matches.append(item)

    matches.sort(key=lambda item: item["distance"])
    return matches[:limit]
