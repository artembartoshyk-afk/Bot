import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    """Читает переменную окружения и убирает случайные пробелы."""
    return os.getenv(name, default).strip()


TELEGRAM_BOT_TOKEN = _env("TELEGRAM_BOT_TOKEN")

# Можно задать одной строкой:
# DATABASE_URL=postgresql://postgres:password@127.0.0.1:5432/bars_db
DATABASE_URL = _env("DATABASE_URL")

DB_HOST = _env("DB_HOST", "127.0.0.1")
# На Windows asyncpg иногда нестабильно работает через localhost/IPv6.
# Поэтому для локального PostgreSQL принудительно используем IPv4.
if DB_HOST.lower() == "localhost":
    DB_HOST = "127.0.0.1"

DB_PORT = int(_env("DB_PORT", "5432"))
DB_NAME = _env("DB_NAME", "bars_db")
DB_USER = _env("DB_USER", "postgres")
DB_PASSWORD = _env("DB_PASSWORD")

# Максимальная дистанция для простого визуального поиска.
# Чем меньше число, тем строже совпадение. Для 16x16 average hash максимум = 256.
VISUAL_SEARCH_MAX_DISTANCE = int(_env("VISUAL_SEARCH_MAX_DISTANCE", "90"))


def database_connection_settings() -> dict:
    """Единые настройки подключения к PostgreSQL для asyncpg."""
    return {
        "host": DB_HOST,
        "port": DB_PORT,
        "database": DB_NAME,
        "user": DB_USER,
        "password": DB_PASSWORD,
        "ssl": False,
        "timeout": 10,
    }
