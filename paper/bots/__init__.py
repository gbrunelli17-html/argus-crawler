"""Simulated bots, in the order the Arena shows them. SIMULATED ONLY: fake money, no real orders, ever.

Each bot is one small file with its written rules (BOT) and a signals() function. To add a bot, import it here
and put it in ALL. The two baselines (SPY and Random) go last: they're the yardsticks the others are measured by."""
from . import original, first_buyer, shrinking_shares, dip_buyer, momentum, spy_hold, random_bot

# Written out by hand (not worked out from the imports) so the order is easy to see and change on purpose.
ALL = [original, first_buyer, shrinking_shares, dip_buyer, momentum, spy_hold, random_bot]


def get(id):
    """The bot module with this id, e.g. get("momentum")."""
    for bot in ALL:
        if bot.BOT["id"] == id:
            return bot
    raise KeyError(id)
