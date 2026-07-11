import asyncio
import html
import re
import tempfile
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import FSInputFile, Message

from app.config import PROJECT_ROOT, TELEGRAM_BOT_TOKEN, VISUAL_SEARCH_MAX_DISTANCE
from app.database import (
    close_db,
    connect_db,
    get_product_by_barcode,
    get_products_with_images,
    save_scan_history,
    search_products_by_text,
)
from app.image_search import decode_barcode_from_image, find_similar_products


if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("Не найден TELEGRAM_BOT_TOKEN. Создай .env по примеру .env.example.")


bot = Bot(
    token=TELEGRAM_BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)

dp = Dispatcher()


def safe(value) -> str:
    if value is None or value == "":
        return "—"
    return html.escape(str(value))


def extract_barcode_from_text(text: str) -> str | None:
    """Ищет EAN/UPC-штрихкод в тексте пользователя."""
    match = re.search(r"\b\d{8,14}\b", text or "")
    return match.group(0) if match else None


def value_with_unit(value, unit: str = "") -> str:
    if value is None or value == "":
        return "—"

    text = str(value).rstrip("0").rstrip(".")
    return f"{safe(text)} {safe(unit)}".strip()


def format_product(product: dict, *, visual_note: str | None = None) -> str:
    weight = value_with_unit(product.get("weight_value"), product.get("weight_unit") or "")

    note = ""
    if visual_note:
        note = f"\n\n<i>{safe(visual_note)}</i>"

    return (
        f"<b>{safe(product.get('name'))}</b>\n\n"
        f"<b>Бренд:</b> {safe(product.get('brand'))}\n"
        f"<b>Штрихкод:</b> <code>{safe(product.get('barcode'))}</code>\n"
        f"<b>Масса:</b> {weight}\n\n"
        f"<b>Пищевая ценность:</b>\n"
        f"Белки: {value_with_unit(product.get('proteins'), 'г')}\n"
        f"Жиры: {value_with_unit(product.get('fats'), 'г')}\n"
        f"Углеводы: {value_with_unit(product.get('carbohydrates'), 'г')}\n"
        f"Ккал: {value_with_unit(product.get('kcal'), 'ккал')}\n"
        f"КДж: {value_with_unit(product.get('kj'), 'кДж')}\n\n"
        f"<b>Состав:</b>\n"
        f"{safe(product.get('ingredients'))}"
        f"{note}"
    )


async def send_product(message: Message, product: dict, *, visual_note: str | None = None) -> None:
    text = format_product(product, visual_note=visual_note)
    image_path = product.get("image_path")

    if image_path:
        full_image_path = PROJECT_ROOT / str(image_path)
        if full_image_path.exists():
            await message.answer_photo(FSInputFile(full_image_path))
        else:
            await message.answer(
                f"Фото товара указано в базе, но файл не найден:\n"
                f"<code>{safe(image_path)}</code>"
            )

    await message.answer(text)


async def send_product_by_barcode(message: Message, barcode: str, source: str) -> None:
    product = await get_product_by_barcode(barcode)

    if product is None:
        await save_scan_history(
            telegram_id=message.from_user.id,
            barcode=barcode,
            product_id=None,
            source=source,
            success=False,
        )
        await message.answer(
            f"В локальной базе нет товара со штрихкодом <code>{safe(barcode)}</code>.\n"
            f"Можно добавить его в CSV и заново выполнить импорт."
        )
        return

    await save_scan_history(
        telegram_id=message.from_user.id,
        barcode=barcode,
        product_id=product["id"],
        source=source,
        success=True,
    )
    await send_product(message, product)

from aiogram.filters import Command, CommandStart
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, Message


main_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="Привет"),
            KeyboardButton(text="Помощь"),
        ],
        [
            KeyboardButton(text="Анализ фото"),
        ],
    ],
    resize_keyboard=True,
    input_field_placeholder="Выбери кнопку или отправь фото"
)


@dp.message(CommandStart())
async def start_handler(message: Message):
    await message.answer(
        "Привет! Я помогу найти товар в локальной базе.\n\n"
        "Можно отправить:\n"
        "— штрихкод текстом;\n"
        "— фото штрихкода;\n"
        "— название или бренд товара.",
        reply_markup=main_keyboard
    )


@dp.message(lambda message: message.text and message.text.strip().lower() == "привет")
async def hello_handler(message: Message):
    await message.answer(
        "Привет! Отправь штрихкод, фото штрихкода или название товара.",
        reply_markup=main_keyboard
    )


@dp.message(lambda message: message.text and message.text.strip().lower() == "помощь")
async def help_handler(message: Message):
    await message.answer(
        "Я умею искать товары в локальной базе.\n\n"
        "Доступные варианты:\n"
        "1. Отправь штрихкод текстом.\n"
        "2. Отправь фото штрихкода.\n"
        "3. Отправь название или бренд товара.\n\n"
        "Пример штрихкода из базы: 4011100091108",
        reply_markup=main_keyboard
    )


@dp.message(lambda message: message.text and message.text.strip().lower() == "анализ фото")
async def photo_analysis_handler(message: Message):
    await message.answer(
        "Пришли фото упаковки или штрихкода. "
        "Я попробую распознать штрихкод и найти товар в локальной базе.",
        reply_markup=main_keyboard
    )
    
@dp.message(CommandStart())
async def start_handler(message: Message) -> None:
    await message.answer(
        "Привет, Я работаю с локальной базой товаров.\n\n"
        "Отправь:\n"
        "1. штрихкод цифрами;\n"
        "2. фото штрихкода;\n"
        "3. фото товара для примерного поиска по эталонным изображениям;\n"
        "4. название или бренд для текстового поиска."
    )


@dp.message(F.text)
async def text_handler(message: Message) -> None:
    text = (message.text or "").strip()
    barcode = extract_barcode_from_text(text)

    if barcode:
        await send_product_by_barcode(message, barcode, source="text")
        return

    products = await search_products_by_text(text, limit=5)

    if not products:
        await message.answer(
            "Ничего не нашла в локальной базе.\n"
            "Попробуй отправить штрихкод, фото штрихкода или более точное название."
        )
        return

    await message.answer(f"Нашла вариантов: {len(products)}")

    for product in products:
        await send_product(message, product)


@dp.message(F.photo)
async def photo_handler(message: Message) -> None:
    await message.answer("Смотрю фото: сначала ищу штрихкод, потом пробую визуальное сходство")

    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
        temp_path = Path(tmp.name)

    try:
        await bot.download(message.photo[-1], destination=temp_path)

        barcode = decode_barcode_from_image(temp_path)

        if barcode:
            await message.answer(f"Считала штрихкод: <code>{safe(barcode)}</code>")
            await send_product_by_barcode(message, barcode, source="photo_barcode")
            return

        products = await get_products_with_images()
        matches = find_similar_products(
            user_image_path=temp_path,
            products=products,
            project_root=PROJECT_ROOT,
            limit=3,
        )

        if not matches:
            await save_scan_history(
                telegram_id=message.from_user.id,
                barcode=None,
                product_id=None,
                source="photo_visual",
                success=False,
            )
            await message.answer(
                "Штрихкод не считался, а эталонные изображения для сравнения не найдены.\n"
                "Попробуй отправить цифры штрихкода вручную."
            )
            return

        best = matches[0]

        if best["distance"] <= VISUAL_SEARCH_MAX_DISTANCE:
            await save_scan_history(
                telegram_id=message.from_user.id,
                barcode=best.get("barcode"),
                product_id=best["id"],
                source="photo_visual",
                success=True,
            )
            await send_product(
                message,
                best,
                visual_note=(
                    "Товар найден по визуальному сходству, поэтому результат нужно "
                    "сверить с упаковкой. Надёжнее всего поиск по штрихкоду."
                ),
            )
            return

        await save_scan_history(
            telegram_id=message.from_user.id,
            barcode=None,
            product_id=None,
            source="photo_visual",
            success=False,
        )

        lines = [
            "Штрихкод не считался. По фото есть только слабые совпадения:",
            "",
        ]

        for item in matches:
            similarity_percent = round(float(item["similarity"]) * 100, 1)
            lines.append(
                f"• {safe(item.get('brand'))} — {safe(item.get('name'))} "
                f"({similarity_percent}%)"
            )

        lines.append("")
        lines.append("Лучше сфотографировать штрихкод крупнее или отправить цифры вручную.")
        await message.answer("\n".join(lines))

    finally:
        temp_path.unlink(missing_ok=True)


async def main() -> None:
    await connect_db()

    try:
        await dp.start_polling(bot)
    finally:
        await close_db()


if __name__ == "__main__":
    asyncio.run(main())
