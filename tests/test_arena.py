"""Simulated accounts in a temporary directory, with made-up prices only."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import argus_crawler as crawler
import timing
from paper import __main__ as paper, arena, bots, engine, strategy
from research import event_study, runs


class ArenaTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        folder = root / "paper"
        for obj, changes in [(crawler, dict(ARENA_DIR=folder / "arena", PRICES_FILE=root / "prices.json",
                                          FINDINGS_FILE=root / "findings.json")),
                             (paper, dict(FOLDER=folder, BACKTEST=folder / "backtest")),
                             (event_study, dict(REPLAY=root / "replay.json")), (runs, dict(DATA=root))]:
            mock = patch.multiple(obj, **changes)
            mock.start()
            self.addCleanup(mock.stop)
        self.days = ["2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05"]
        self.store = {"closes": {t: {d: {"o": 100, "c": 100} for d in self.days} for t in ("SPY", "X")}}
        self.findings = [{"ticker": "X", "rule": "first_buy", "strength": "high",
                          "public_at": timing.end_of_day(self.days[0]).isoformat()}]
        crawler.PRICES_FILE.write_text(json.dumps(self.store))
        crawler.FINDINGS_FILE.write_text(json.dumps({"findings": self.findings}))

    def test_registry_order_and_fields(self):
        order = ["original", "first_buyer", "shrinking_shares", "dip_buyer", "momentum", "spy_hold", "random"]
        ids = [b.BOT["id"] for b in bots.ALL]
        self.assertEqual(ids, [i for i in order if i in ids])
        self.assertTrue({"original", "spy_hold", "random"} <= set(ids))
        for bot in bots.ALL:
            self.assertTrue(set("id name blurb kind written results_seen rules settings".split()) <= bot.BOT.keys())
            self.assertIs(bot.BOT["results_seen"], False)
            self.assertIs(bots.get(bot.BOT["id"]), bot)

    def test_original_matches_paper_backtest(self):
        paper.backtest()
        arena.backtest(say=lambda _: None)
        for name in ("trades.jsonl", "equity.jsonl"):
            expected = (paper.BACKTEST / name).read_bytes()
            self.assertTrue(expected)
            self.assertEqual((crawler.ARENA_DIR / "original/backtest" / name).read_bytes(), expected)

    def test_spy_hold_tracks_spy(self):
        spy = self.store["closes"]["SPY"]
        spy[self.days[2]] = {"o": 50, "c": 51, "split": 2, "div": 1}
        spy[self.days[3]] = {"o": 51, "c": 51}
        bot = bots.get("spy_hold")
        settings = engine.Settings.from_strategy(strategy).replace(**bot.BOT["settings"])
        result = engine.simulate(bot.signals([], self.store, self.days), self.store, self.days, settings=settings)
        self.assertAlmostEqual(result["equity"][-1]["equity"] / settings.start_cash, 1.04, delta=.005)

    def test_random_reproducible(self):
        args = self.findings, self.store, self.days
        orders = bots.get("random").signals(*args)
        self.assertEqual(orders, bots.get("random").signals(*args))
        self.assertEqual(len(orders), len(bots.get("original").signals(*args)))
        self.assertEqual(len(orders), 1)

    def test_live_starts_after_first_run(self):
        def run(day):
            arena.live(datetime(2026, 3, day, 17, tzinfo=timing.NY), say=lambda _: None)
        run(2)
        run(5)
        folder = crawler.ARENA_DIR / "random/live"
        self.assertEqual(json.loads((folder / "state.json").read_text())["started"], self.days[1])
        self.assertEqual(paper.read_lines(folder / "trades.jsonl"), [])
        self.assertFalse((crawler.ARENA_DIR / "original/live").exists())
        spy = crawler.ARENA_DIR / "spy_hold/live"
        before = (spy / "trades.jsonl").read_bytes()
        self.assertEqual(paper.read_lines(spy / "trades.jsonl")[-1]["day"], self.days[1])
        run(5)
        self.assertEqual(before, (spy / "trades.jsonl").read_bytes())

    def test_payload_empty_bot(self):
        crawler.FINDINGS_FILE.write_text("{}")
        arena.backtest(say=lambda _: None)
        original = arena.payload()["bots"][0]
        self.assertEqual(original["backtest"]["trades"], [])
        self.assertEqual(original["backtest"]["eq"], [100000] * len(self.days))
        self.assertIsNone(original["live"])

    def test_live_decision_waits_for_next_open(self):
        def run(day):
            arena.live(datetime(2026, 3, day, 17, tzinfo=timing.NY), say=lambda _: None)
        run(2)
        self.findings[0]["public_at"] = timing.end_of_day(self.days[1]).isoformat()
        crawler.FINDINGS_FILE.write_text(json.dumps({"findings": self.findings}))
        run(4)
        path = crawler.ARENA_DIR / "random/live/trades.jsonl"
        decision, = paper.read_lines(path)
        self.assertEqual(decision["kind"], "decided")
        self.store["closes"][decision["ticker"]] = self.store["closes"]["X"]
        crawler.PRICES_FILE.write_text(json.dumps(self.store))
        run(5)
        self.assertEqual(paper.read_lines(path)[1]["day"], self.days[3])
        data = arena.payload()
        self.assertEqual(data["spy"], [1, 1, 1])
        self.assertEqual(data["bots"][-1]["live"]["trades"][0]["kind"], "open")
