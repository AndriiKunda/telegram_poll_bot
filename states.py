from aiogram.fsm.state import State, StatesGroup


class PollCreation(StatesGroup):
    question = State()
    options = State()
    settings = State()
    groups = State()
    schedule_type = State()
    day_of_week = State()
    time = State()
    confirm = State()


class PollSearch(StatesGroup):
    query = State()


class PollEditor(StatesGroup):
    menu = State()
    question = State()
    options = State()
    day = State()
    time = State()
    groups = State()
