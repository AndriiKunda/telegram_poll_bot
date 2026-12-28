
WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]
WEEKDAYS_FULL = ["понеділок", "вівторок", "середа", "четвер", "п'ятниця", "субота", "неділя"]

NO_ACCESS = "⛔ У вас немає доступу до цього бота."
STALE_BUTTON = "Ця кнопка вже не активна."
UNKNOWN_INPUT = "Не розумію. Скористайтеся меню або командою /help."
USE_BUTTONS = "Будь ласка, скористайтеся кнопками під повідомленням вище."
TEXT_EXPECTED = "Будь ласка, надішліть текстове повідомлення."

START = "Привіт! Я публікую опитування в групи за розкладом.\n\nОберіть дію:"
HELP = (
    "Команди:\n"
    "/new — створити нове опитування\n"
    "/list — заплановані опитування\n"
    "/find — пошук, наприклад: /find зустріч\n"
    "/cancel — перервати створення чи редагування\n"
    "/groups — групи, у які я публікую\n"
    "/help — ця довідка\n\n"
    "Щоб додати групу, додайте мене в неї як учасника."
)
HELP_OWNER = "\n\nДля власника:\n/invite — посилання-запрошення для нового адміна\n/admins — список адмінів"

BTN_NEW = "➕ Нове опитування"
BTN_LIST = "📋 Заплановані"

COMMANDS = {
    "start": "Головне меню",
    "new": "Нове опитування",
    "list": "Заплановані опитування",
    "find": "Пошук опитування",
    "cancel": "Перервати створення чи редагування",
    "groups": "Групи",
    "help": "Довідка",
}
OWNER_COMMANDS = {
    "invite": "Запросити адміна",
    "admins": "Адміни",
}

ASK_QUESTION = "Крок 1/7. Надішліть текст питання (до 300 символів).\n\n/cancel — перервати."
ASK_OPTIONS = (
    "Крок 2/7. Надішліть варіанти відповідей одним повідомленням, кожен з нового рядка.\n"
    "Від 2 до {max_options} варіантів, кожен до 100 символів."
)
ASK_SETTINGS = "Крок 3/7. Налаштування опитування. Натискайте, щоб перемкнути, потім «Далі»."
BTN_ANON = "Анонімне: {value}"
BTN_MULTI = "Кілька відповідей: {value}"
BTN_NEXT = "Далі ➡️"
YES = "так"
NO = "ні"
SETTINGS_CHOSEN = "Налаштування: анонімне — {anon}, кілька відповідей — {multi}."

ASK_GROUPS = "Крок 4/7. У які групи публікувати? Позначте одну або кілька, потім «Далі»."
BTN_GROUP_ON = "✅ {title}"
BTN_GROUP_OFF = "▫️ {title}"
BTN_ALL_GROUPS = "Усі групи"
GROUPS_CHOSEN = "Групи: {groups}."
ERR_NO_GROUP_SELECTED = "Оберіть хоча б одну групу."
ERR_GROUPS_GONE = "Вибрані групи вже недоступні. Почніть заново: /new"
NO_GROUPS_YET = (
    "Поки немає жодної групи. Додайте мене в групу як учасника, "
    "і вона з'явиться тут автоматично. Потім знову /new."
)

ASK_SCHEDULE_TYPE = "Крок 5/7. Як часто публікувати?"
BTN_ONCE = "Одноразово"
BTN_WEEKLY = "Щотижня"
SCHEDULE_TYPE_CHOSEN = "Розклад: {value}."

ASK_DAY = "Крок 6/7. Оберіть день тижня."
DAY_CHOSEN = "День: {day}."

ASK_TIME = "Крок 7/7. Надішліть час у форматі ГГ:ХХ (24-годинний), наприклад 18:30."

CONFIRM_HEADER = "Перевірте опитування:"
BTN_CREATE = "✅ Створити"
BTN_ABORT = "❌ Скасувати"

POLL_CREATED = "✅ Опитування #{poll_id} заплановано: {schedule}.\nГрупи: {groups}.\nНаступна відправка: {next_run}."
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
    "Групи: {groups}\n"
    "Розклад: {schedule}"
)
OPTION_LINE = "  {index}. {option}"
SCHEDULE_ONCE = "одноразово, {date}"
SCHEDULE_WEEKLY = "щотижня, {day} о {time}"
POLL_CARD = "#{poll_id} · {question}\n{schedule}\nГрупи: {groups}"

NEXT_RUN = "Наступна відправка: {date}"
POLL_PAUSED = "⏸ Неактивне: не надсилається"
BTN_DETAILS = "🔎 Детальніше"
BTN_BRIEF = "🔼 Згорнути"
BTN_PAUSE = "✅ Активне"
BTN_RESUME = "⏸ Неактивне"
TOAST_PAUSED = "Опитування тепер неактивне й не надсилатиметься."
TOAST_RESUMED = "Опитування знову активне. Наступна відправка: {date}"

LIST_HEADER = "📋 Заплановані опитування: {count}\nНатисніть на опитування, щоб відкрити його."
BTN_BACK_TO_LIST = "⬅️ До списку"
BTN_SEARCH = "🔍 Пошук"
BTN_SEARCH_RESET = "✖️ Показати всі"
ASK_SEARCH = "Надішліть слово з питання або назву групи.\n\n/cancel — вийти з пошуку."
SEARCH_HEADER = "🔍 «{query}», знайдено: {count}"
SEARCH_EMPTY = "🔍 За запитом «{query}» нічого не знайдено."
SEARCH_CANCELLED = "Пошук скасовано."
FINISH_CREATION_FIRST = "Спершу завершіть створення або редагування опитування чи перервіть його: /cancel"

BTN_EDIT = "✏️ Редагувати"
BTN_COPY = "📄 Копіювати"
EDIT_HEADER = "✏️ Редагування #{poll_id}. Оберіть, що змінити, потім «Зберегти»."
COPY_HEADER = "📄 Копія #{poll_id}. Змініть потрібне, потім «Створити»."
BTN_EDIT_QUESTION = "Питання"
BTN_EDIT_OPTIONS = "Варіанти"
BTN_EDIT_DAY = "День"
BTN_EDIT_TIME = "Час"
BTN_FREQUENCY = "Частота: {value}"
BTN_EDIT_GROUPS = "Групи"
BTN_SAVE = "💾 Зберегти"
BTN_DISCARD = "✖️ Не зберігати"
BTN_CREATE_COPY = "✅ Створити"
BTN_DISCARD_COPY = "✖️ Не створювати"
BTN_BACK = "⬅️ Назад"
BTN_DONE = "Готово"
EDIT_QUESTION = "Надішліть новий текст питання (до 300 символів). Зараз:\n\n{current}"
EDIT_OPTIONS = (
    "Надішліть усі варіанти одним повідомленням, кожен з нового рядка (від 2 до {max_options}). "
    "Новий список замінить старий. Зараз:\n\n{current}"
)
EDIT_TIME = "Надішліть новий час у форматі ГГ:ХХ. Зараз: {current}"
EDIT_DAY = "Оберіть новий день тижня."
EDIT_GROUPS = "Позначте групи, потім «Готово»."
POLL_SAVED = "💾 Зміни збережено."
COPY_CREATED = "✅ Створено опитування #{poll_id}."
EDIT_DISCARDED = "Зміни не збережено."

NO_ACTIVE_POLLS = "Запланованих опитувань немає."
BTN_CANCEL_POLL = "🗑 Видалити"
BTN_CANCEL_YES = "Так, видалити"
BTN_CANCEL_NO = "Ні"
POLL_CANCELLED = "🗑 Видалено."
POLL_NOT_ACTIVE = "Цього опитування вже немає серед запланованих."

ADMIN_SEND_ERROR = "⚠️ Опитування #{poll_id} «{question}» не дійшло в деякі групи:\n{error}"
SEND_FAILURE_LINE = "• {group}: {error}"
GROUP_UNAVAILABLE = "група неактивна (бота видалено або групу прибрано)"
ADMIN_MISSED = "⚠️ Опитування #{poll_id} пропущено: бот був офлайн у запланований час ({date})."

GROUP_UNKNOWN = "Група {chat_id}"
GROUP_ADDED = "✅ Групу «{title}» додано. Тепер її можна обирати при створенні опитування."
GROUP_PENDING = "Мене додав у групу «{title}» користувач {user}, який не є адміном. Публікувати в цю групу?"
GROUP_REMOVED = "⚠️ Мене видалили з групи «{title}». Опитування туди більше не публікуватимуться."
BTN_GROUP_APPROVE = "✅ Додати"
BTN_GROUP_REJECT = "❌ Відхилити"
GROUP_APPROVED = "✅ Групу «{title}» додано."
GROUP_REJECTED = "Групу «{title}» відхилено, я з неї вийшов."
GROUP_ALREADY_HANDLED = "Цю групу вже оброблено."
NO_GROUPS = "Груп поки немає. Додайте мене в групу як учасника."
GROUP_CARD = "{title}\nСтатус: {status}"
GROUP_STATUS_ACTIVE = "активна"
GROUP_STATUS_PENDING = "чекає підтвердження"
BTN_GROUP_REMOVE = "🗑 Прибрати"
BTN_GROUP_REMOVE_YES = "Так, прибрати"
BTN_GROUP_REMOVE_NO = "Ні"
GROUP_REMOVED_BY_ADMIN = "🚫 Групу прибрано, я з неї вийшов."

OWNER_ONLY = "Ця команда доступна тільки власнику бота."
INVITE_CREATED = (
    "Посилання для нового адміна (одноразове, діє {hours} год):\n{link}\n\n"
    "Перешліть його людині. Щойно вона відкриє посилання, вона стане адміном."
)
INVITE_INVALID = "Це запрошення недійсне: його вже використали або минув термін дії."
INVITE_ACCEPTED = "Вітаю! Тепер ви адмін бота."
ALREADY_ADMIN = "Ви вже маєте доступ до бота."
ADMIN_JOINED = "👤 {name} прийняв(-ла) запрошення і тепер адмін."
ADMINS_HEADER = "Власники: {owners}\n\nАдміни:"
NO_ADMINS = "Адмінів поки немає. Запросіть через /invite."
ADMIN_CARD = "{name} (id {user_id})"
BTN_ADMIN_REMOVE = "🗑 Видалити"
BTN_ADMIN_REMOVE_YES = "Так, видалити"
BTN_ADMIN_REMOVE_NO = "Ні"
ADMIN_REMOVED = "🚫 Адміна видалено."
ADMIN_NOT_FOUND = "Цього адміна вже немає."
