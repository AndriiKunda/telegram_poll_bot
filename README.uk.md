# 📊 Telegram Poll Scheduler Bot

[![Tests](https://github.com/AndriiKunda/telegram_poll_bot/actions/workflows/tests.yml/badge.svg)](https://github.com/AndriiKunda/telegram_poll_bot/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![aiogram 3](https://img.shields.io/badge/aiogram-3-2CA5E0)

🇬🇧 [English](README.md) · 🇺🇦 Українська

Бот, який сам публікує опитування в Telegram-групи за розкладом: одноразово або щотижня.
Усе керування відбувається в особистому чаті з ботом, кнопками.

## Можливості

- **Створення за 7 кроків:** питання, варіанти, налаштування, групи, частота, день і час.
- **Кілька груп:** одне опитування можна надсилати в одну, кілька або всі групи.
- **Зручний список:** опитування за днем і часом, по 10 на сторінку, з пошуком за питанням або назвою групи.
- **Редагування і копіювання:** нічого не зберігається, доки не натиснути «Зберегти» або «Створити».
- **Пауза:** щотижневе опитування можна тимчасово зробити неактивним.
- **Ролі:** власник запрошує адмінів одноразовим посиланням, сторонні доступу не мають.
- **Стійкість до перезапусків:** розклад зберігається в SQLite. Якщо опитування не дійшло в групу
  або одноразове було пропущене, поки бот не працював, адміни отримають повідомлення.

## Команди

| Команда | Дія |
|---|---|
| `/start` | Головне меню |
| `/new` | Нове опитування |
| `/list` | Заплановані опитування |
| `/find слово` | Пошук за питанням або назвою групи |
| `/groups` | Групи, у які публікує бот |
| `/cancel` | Перервати створення, редагування чи пошук |
| `/help` | Довідка |
| `/invite` | Запросити адміна, посилання діє 24 години (лише власник) |
| `/admins` | Список адмінів (лише власник) |

## Швидкий старт

1. Створіть бота в [@BotFather](https://t.me/BotFather) і скопіюйте токен.
2. Дізнайтеся свій Telegram ID, наприклад через [@userinfobot](https://t.me/userinfobot).
3. Завантажте код і створіть файл налаштувань:

   ```bash
   git clone https://github.com/AndriiKunda/telegram_poll_bot.git
   cd telegram_poll_bot
   cp .env.example .env
   ```

4. Заповніть у `.env` значення `BOT_TOKEN` та `OWNER_IDS`.
5. Запустіть бота одним зі способів нижче.
6. Надішліть боту `/start` і додайте його в потрібні групи: він запам'ятає їх сам.
   Якщо бота додав не адмін, бот спершу спитає дозволу в адмінів.

### Docker

```bash
docker compose up -d --build
docker compose logs -f
```

База лежить у `./data/bot.db` і зберігається після перезбірки контейнера.

### Без Docker

Потрібен Python 3.11 або новіший.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

> [!IMPORTANT]
> Не запускайте два екземпляри бота з одним токеном: Telegram дозволяє лише одне з'єднання.
> Для розробки створіть окремого тестового бота.

## Налаштування

| Змінна | За замовчуванням | Опис |
|---|---|---|
| `BOT_TOKEN` | — | Токен бота, обов'язково |
| `OWNER_IDS` | — | Telegram ID власників через кому, обов'язково |
| `TIMEZONE` | `Europe/Kyiv` | Часовий пояс розкладу |
| `DB_PATH` | `data/bot.db` | Шлях до бази SQLite |
| `MISFIRE_GRACE_SECONDS` | `300` | Скільки секунд після запланованого часу ще можна надіслати опитування |
| `MAX_POLL_OPTIONS` | `12` | Найбільша кількість варіантів відповіді |
| `LOG_LEVEL` | `INFO` | Рівень журналу |

Файл `.env` містить токен, тому він у `.gitignore`. Не публікуйте його.

## Розробка

```bash
python -m pytest
```

Тести не потребують токена і нічого не надсилають у Telegram. GitHub Actions запускає їх
на кожен Pull Request і після злиття в `main`.

```text
bot.py          точка входу
config.py       налаштування з .env
texts.py        усі тексти бота
handlers/       команди й кнопки
keyboards/      клавіатури
middlewares/    перевірка доступу
services/       розклад, публікація, форматування, перевірка введення
database/       SQLite: схема, міграції, запити
tests/          тести
```

**Технології:** [aiogram](https://docs.aiogram.dev/) · [APScheduler](https://apscheduler.readthedocs.io/) ·
[aiosqlite](https://aiosqlite.omnilib.dev/) · [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
