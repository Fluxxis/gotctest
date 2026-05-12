"""FSM states for deal creation flow."""
from aiogram.fsm.state import State, StatesGroup


class DealCreate(StatesGroup):
    title = State()
    description = State()
    amount = State()
    currency = State()
    confirm = State()


class DisputeOpen(StatesGroup):
    reason = State()
