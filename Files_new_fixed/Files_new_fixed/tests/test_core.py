import os

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-token")

from bot import extract_barcode_from_text, value_with_unit
from app.image_search import hamming_distance


def test_extract_barcode_from_text():
    assert extract_barcode_from_text("код 4011100091108") == "4011100091108"
    assert extract_barcode_from_text("нет кода") is None


def test_value_with_unit():
    assert value_with_unit("50.00", "г") == "50 г"
    assert value_with_unit(None, "г") == "—"


def test_hamming_distance():
    assert hamming_distance(0b1010, 0b1000) == 1
    assert hamming_distance(0b1111, 0b0000) == 4
