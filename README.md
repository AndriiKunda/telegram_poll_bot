# 📊 Telegram Poll Scheduler Bot

[![Tests](https://github.com/AndriiKunda/telegram_poll_bot/actions/workflows/tests.yml/badge.svg)](https://github.com/AndriiKunda/telegram_poll_bot/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![aiogram 3](https://img.shields.io/badge/aiogram-3-2CA5E0)

🇬🇧 English · 🇺🇦 [Українська](README.uk.md)

A bot that publishes polls to Telegram groups on a schedule, once or weekly.
Everything is managed with buttons in a private chat with the bot.

> The bot's interface is in Ukrainian.

## Features

- **7-step poll creation:** question, options, settings, groups, frequency, day and time.
- **Multiple groups:** one poll can be sent to one, several or all groups.
- **Convenient list:** polls sorted by day and time, 10 per page, with search by question or group name.
- **Editing and copying:** nothing is saved until you press "Save" or "Create".
- **Pause:** a weekly poll can be made inactive for a while.
- **Roles:** the owner invites admins with a one-time link; nobody else has access.
- **Restart-safe:** the schedule is stored in SQLite. If a poll failed to reach a group,
  or a one-off poll was missed while the bot was down, admins get notified.

## Commands

| Command | Action |
|---|---|
| `/start` | Main menu |
| `/new` | New poll |
| `/list` | Scheduled polls |
| `/find word` | Search by question or group name |
| `/groups` | Groups the bot publishes to |
| `/cancel` | Cancel creating, editing or searching |
| `/help` | Help |
| `/invite` | Invite an admin; the link is valid for 24 hours (owner only) |
| `/admins` | List of admins (owner only) |

## Quick start

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Find your Telegram ID, for example via [@userinfobot](https://t.me/userinfobot).
3. Get the code and create the settings file:

   ```bash
   git clone https://github.com/AndriiKunda/telegram_poll_bot.git
   cd telegram_poll_bot
   cp .env.example .env
   ```

4. Fill in `BOT_TOKEN` and `OWNER_IDS` in `.env`.
5. Start the bot in one of the ways below.
6. Send `/start` to the bot and add it to the groups you need: it registers them by itself.
   If the bot was added by someone who isn't an admin, it asks the admins for permission first.

### Docker

```bash
docker compose up -d --build
docker compose logs -f
```

The database lives in `./data/bot.db` and survives container rebuilds.

### Without Docker

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

> [!IMPORTANT]
> Don't run two instances of the bot with the same token: Telegram allows only one connection.
> Create a separate test bot for development.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `BOT_TOKEN` | — | Bot token, required |
| `OWNER_IDS` | — | Comma-separated Telegram IDs of the owners, required |
| `TIMEZONE` | `Europe/Kyiv` | Time zone of the schedule |
| `DB_PATH` | `data/bot.db` | Path to the SQLite database |
| `MISFIRE_GRACE_SECONDS` | `300` | How many seconds after the scheduled time a poll may still be sent |
| `MAX_POLL_OPTIONS` | `12` | Maximum number of answer options |
| `LOG_LEVEL` | `INFO` | Log level |

The `.env` file holds the token, so it is in `.gitignore`. Don't publish it.

## Development

```bash
python -m pytest
```

The tests need no token and send nothing to Telegram. GitHub Actions runs them
on every pull request and after merging into `main`.

```text
bot.py          entry point
config.py       settings from .env
texts.py        all bot texts
handlers/       commands and buttons
keyboards/      keyboards
middlewares/    access checks
services/       scheduling, publishing, formatting, input validation
database/       SQLite: schema, migrations, queries
tests/          tests
```

**Stack:** [aiogram](https://docs.aiogram.dev/) · [APScheduler](https://apscheduler.readthedocs.io/) ·
[aiosqlite](https://aiosqlite.omnilib.dev/) · [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
