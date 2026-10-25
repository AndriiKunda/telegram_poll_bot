
WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]
WEEKDAYS_FULL = ["понеділок", "вівторок", "середа", "четвер", "п'ятниця", "субота", "неділя"]

NO_ACCESS = "⛔ У вас немає доступу до цього бота."
STALE_BUTTON = "Ця кнопка вже не активна."
UNKNOWN_INPUT = "Не розумію. Скористайтеся меню або командою /help."
USE_BUTTONS = "Будь ласка, скористайтеся кнопками під повідомленням вище."
TEXT_EXPECTED = "Будь ласка, надішліть текстове повідомлення."

START = "Привіт! Я публікую опитування в групу за розкладом.\n\nОберіть дію:"
HELP = (
    "Команди:\n"
    "/new — створити нове опитування\n"
    "/list — заплановані опитування\n"
    "/cancel — перервати створення опитування\n"
    "/help — ця довідка"
)

BTN_NEW = "➕ Нове опитування"
BTN_LIST = "📋 Заплановані"

COMMANDS = {
    "start": "Головне меню",
    "new": "Нове опитування",
    "list": "Заплановані опитування",
    "cancel": "Перервати створення",
    "help": "Довідка",
}

ASK_QUESTION = "Крок 1/6. Надішліть текст питання (до 300 символів).\n\n/cancel — перервати."
ASK_OPTIONS = (
    "Крок 2/6. Надішліть варіанти відповідей одним повідомленням, кожен з нового рядка.\n"
    "Від 2 до {max_options} варіантів, кожен до 100 символів."
)
ASK_SETTINGS = "Крок 3/6. Налаштування опитування. Натискайте, щоб перемкнути, потім «Далі»."
BTN_ANON = "Анонімне: {value}"
BTN_MULTI = "Кілька відповідей: {value}"
BTN_NEXT = "Далі ➡️"
YES = "так"
NO = "ні"
SETTINGS_CHOSEN = "Налаштування: анонімне — {anon}, кілька відповідей — {multi}."

ASK_SCHEDULE_TYPE = "Крок 4/6. Як часто публікувати?"
BTN_ONCE = "Одноразово"
BTN_WEEKLY = "Щотижня"
SCHEDULE_TYPE_CHOSEN = "Розклад: {value}."

ASK_DAY = "Крок 5/6. Оберіть день тижня."
DAY_CHOSEN = "День: {day}."

ASK_TIME = "Крок 6/6. Надішліть час у форматі ГГ:ХХ (24-годинний), наприклад 18:30."

CONFIRM_HEADER = "Перевірте опитування:"
BTN_CREATE = "✅ Створити"
BTN_ABORT = "❌ Скасувати"

POLL_CREATED = "✅ Опитування #{poll_id} заплановано: {schedule}.\nНаступна відправка: {next_run}."
CREATION_CANCELLED = "Створення опитування скасовано."
NOTHING_TO_CANCEL = "Зараз нічого не створюється."

ERR_QUESTION_EMPTY = "Питання не може бути порожнім."
ERR_QUESTION_TOO_LONG = "Питання задовге: {length} символів, максимум {max_length}."
ERR_OPTIONS_TOO_FEW = "Потрібно щонайменше {min_options} варіанти, а надіслано {count}."
ERR_OPTIONS_TOO_MANY = "Забагато варіантів: {count}, максимум {max_options}."
ERR_OPTION_TOO_LONG = "Варіант №{index} задовгий: {length} символів, максимум {max_length}."
ERR_OPTION_DUPLICATE = "Варіант «{option}» повторюється."
ERR_TIME_FORMAT = "Не вдалося розпізнати час. Формат ГГ:ХХ, години 0–23, хвилини 0–59. Наприклад: 9:05 або 18:30."

SUMMARY = (
    "Питання: {question}\n\n"
    "Варіанти:\n{options}\n\n"
    "Анонімне: {anon}\n"
    "Кілька відповідей: {multi}\n"
    "Розклад: {schedule}"
)
OPTION_LINE = "  {index}. {option}"
SCHEDULE_ONCE = "одноразово, {date}"
SCHEDULE_WEEKLY = "щотижня, {day} о {time}"
POLL_CARD = "#{poll_id} · {question}\n{schedule}"

NO_ACTIVE_POLLS = "Запланованих опитувань немає."
BTN_CANCEL_POLL = "🗑 Скасувати"
BTN_CANCEL_YES = "Так, скасувати"
BTN_CANCEL_NO = "Ні"
POLL_CANCELLED = "🚫 Скасовано."
POLL_NOT_ACTIVE = "Опитування вже неактивне."

ADMIN_SEND_ERROR = "⚠️ Не вдалося відправити опитування #{poll_id}.\nПомилка: {error}"
ADMIN_MISSED = "⚠️ Опитування #{poll_id} пропущено: бот був офлайн у запланований час ({date})."
