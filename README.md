# Telegram Poll Scheduler Bot

Бот для планування опитувань у Telegram-групі. Специфікація: `C:\Users\PaulK\dev-plans\telegram_poll_bot\plan.md`.

## Підготовка

1. Створіть бота в @BotFather, візьміть токен.
2. Дізнайтеся свій user id (наприклад, через @userinfobot).
3. `cp .env.example .env` і заповніть `BOT_TOKEN` та `OWNER_IDS`.
4. Запустіть бота і додайте його в потрібні групи як учасника: бот сам запам'ятає кожну групу і напише вам.

## Керування в Telegram

- `/groups` — групи, у які бот публікує; там же можна прибрати групу.
  Якщо бота в групу додав не адмін, бот спитає адмінів, чи використовувати її.
- `/invite` (власник) — одноразове посилання для нового адміна, діє 24 години.
- `/admins` (власник) — список адмінів з кнопкою «Видалити».
- При створенні опитування вибираються групи, у які воно піде (одна, кілька або всі).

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
