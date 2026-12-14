import unittest

from paper import engine, strategy


class SettingsTest(unittest.TestCase):
    def test_default_settings_match_strategy(self):
        settings = engine.Settings.from_strategy(strategy)
        self.assertEqual(settings, engine.Settings(strategy.START_CASH, strategy.SIZE, strategy.MAX_POSITION,
                                                   strategy.MAX_SECTOR, strategy.HOLD_DAYS, strategy.STOP,
                                                   strategy.COMMISSION, strategy.SLIPPAGE_BPS, strategy.SPREAD_BPS))
