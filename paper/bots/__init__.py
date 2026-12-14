"""Simulated bots in display order."""
from . import original
# Import first_buyer, shrinking_shares, dip_buyer, momentum here, in that order.
from . import spy_hold, random_bot

ALL = [module for module in globals().values() if hasattr(module, "BOT")]


def get(id):
    for bot in ALL:
        if bot.BOT["id"] == id:
            return bot
    raise KeyError(id)
