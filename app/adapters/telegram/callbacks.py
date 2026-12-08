from aiogram.filters.callback_data import CallbackData


class MenuCb(CallbackData, prefix="menu"):
    action: str  # main / roles / version


class RoleCb(CallbackData, prefix="role"):
    role: str


class AgentCb(CallbackData, prefix="agent"):
    uuid: str
    view: str    # card / abilities / lore / stats


class AbilityCb(CallbackData, prefix="ab"):
    uuid: str
    idx: int