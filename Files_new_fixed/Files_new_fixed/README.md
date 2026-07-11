# Telegram-бот для поиска товаров по локальной базе

Проект адаптирован под локальную базу батончиков из `Bars.xlsx`.

## Что исправлено в этой версии

- `DB_HOST` по умолчанию заменён на `127.0.0.1`, чтобы избежать ошибки Windows/asyncpg с `localhost`.
- В подключение `asyncpg` добавлено `ssl=False`.
- Добавлен единый файл настроек `app/config.py`.
- Добавлен диагностический скрипт `check_db.py`.
- Добавлен PowerShell-скрипт `setup_db.ps1`, который создаёт базу, создаёт таблицы и импортирует товары.
- Реальные токены и пароли не хранятся в проекте: заполни `.env` своими значениями.

## Структура проекта

```text
.
├── app/
│   ├── config.py
│   ├── database.py
│   └── image_search.py
├── data/
│   └── bars_clean.csv
├── images/
│   └── products/
├── bot.py
├── check_db.py
├── import_products.py
├── schema.sql
├── setup_db.ps1
├── requirements.txt
└── .env.example
```

## 1. Настрой `.env`

Открой файл `.env` и заполни:

```env
TELEGRAM_BOT_TOKEN=твой_токен_бота
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=bars_db
DB_USER=postgres
DB_PASSWORD=твой_пароль_postgresql
VISUAL_SEARCH_MAX_DISTANCE=90
```

Важно: на Windows лучше оставить именно `DB_HOST=127.0.0.1`, а не `localhost`.

## 2. Активируй окружение

```powershell
.venv\Scripts\Activate.ps1
```

Команда активирует виртуальное окружение Python из папки `.venv`.

## 3. Установи зависимости

```powershell
pip install -r requirements.txt
```

Команда устанавливает Python-библиотеки из `requirements.txt`.

## 4. Создай базу, таблицы и импортируй товары одной командой

```powershell
.\setup_db.ps1
```

Скрипт делает сразу три действия:

1. создаёт базу `bars_db`, если её ещё нет;
2. выполняет `schema.sql`;
3. запускает `python import_products.py` и загружает товары из `data/bars_clean.csv`.

Если PowerShell не разрешает запуск скрипта, выполни:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup_db.ps1
```

`Set-ExecutionPolicy -Scope Process` меняет политику только для текущего окна PowerShell.

## 5. Проверка подключения

```powershell
python check_db.py
```

Команда проверяет подключение Python к PostgreSQL через те же настройки, что использует бот.

## 6. Запуск бота

```powershell
python bot.py
```

После запуска бот ждёт сообщения в Telegram.

## Ручные команды без `setup_db.ps1`

Если нужно всё выполнить вручную:

```powershell
$env:PGPASSWORD="твой_пароль_postgresql"
& "C:\Program Files\PostgreSQL8in\createdb.exe" -h 127.0.0.1 -p 5432 -U postgres bars_db
& "C:\Program Files\PostgreSQL8in\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d bars_db -f schema.sql
python import_products.py
& "C:\Program Files\PostgreSQL8in\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d bars_db -c "SELECT COUNT(*) FROM products;"
```

## Важное замечание про фото и pyzbar

`pyzbar` использует системную библиотеку ZBar. Если на Windows считывание штрихкодов с фото не работает, можно всё равно тестировать бота, отправляя штрихкод цифрами.

Фотографии товаров лежат в `images/products/`, а в базе хранится только относительный путь к изображению.
