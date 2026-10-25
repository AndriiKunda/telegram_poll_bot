# Telegram Poll Scheduler Bot

Бот для планування опитувань у Telegram-групі. Специфікація: `C:\Users\PaulK\dev-plans\telegram_poll_bot\plan.md`.

## Підготовка

1. Створіть бота в @BotFather, візьміть токен.
2. Додайте бота в цільову групу (достатньо права надсилати повідомлення).
3. Дізнайтеся свій user id (наприклад, через @userinfobot) і id групи (починається з `-100`).
4. `cp .env.example .env` і заповніть значення.

## Локальний запуск

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Linux/macOS: .venv/bin/pip
.venv/Scripts/python bot.py
```

## Тести

```bash
.venv/Scripts/python -m pytest
```

## Деплой (VPS)

```bash
docker compose up -d --build
docker compose logs -f
```

БД лежить у `./data/bot.db` і переживає перезбірку контейнера.
