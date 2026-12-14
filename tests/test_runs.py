"""Private run records, using only made-up inputs and temporary output folders."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import argus_crawler as crawler
from paper import __main__ as paper
from research import event_study, replay, runs


class RunTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / "data"
        self.data.mkdir()
        self.log = self.data / "runs.jsonl"
        self.prices = self.data / "prices.json"
        self.study = self.data / "event_study.json"
        self.replayed = self.data / "replay_findings.json"
        folder = self.data / "paper"
        self.enter_patch(patch.object(runs, "DATA", self.data))
        self.enter_patch(patch.multiple(crawler, DATA=self.data, PRICES_FILE=self.prices,
                                        DATA_FILE=self.data / "filings.json", FINDINGS_FILE=self.data / "findings.json",
                                        INSIDER_HISTORY_FILE=self.data / "insider_history.json",
                                        LOCK_FILE=self.data / "crawler.lock"))
        self.enter_patch(patch.multiple(paper, FOLDER=folder, BACKTEST=folder / "backtest"))
        self.enter_patch(patch.multiple(event_study, OUT=self.study, REPLAY=self.replayed))
        self.enter_patch(patch.object(replay, "OUT", self.replayed))
        self.console = self.enter_patch(patch("sys.stdout", new_callable=io.StringIO))
        crawler.save_json(self.prices, {"closes": {"SPY": {"2026-03-02": {"o": 100, "c": 100}}}})
        crawler.save_json(crawler.FINDINGS_FILE, {"findings": []})

    def enter_patch(self, change):
        self.addCleanup(change.stop)
        return change.start()

    def test_append_and_compare(self):
        crawler.save_json(self.study, {"n": 1})
        saved = self.study.read_bytes()
        args = ("event-study", [self.prices], {"window": 1}, [self.study])
        self.assertIsNone(runs.previous("event-study"))
        first = runs.record(*args)
        original = self.log.read_bytes()
        self.assertEqual(first["inputs"]["data/prices.json"], hashlib.sha256(self.prices.read_bytes()).hexdigest())
        self.assertEqual(first["outputs"]["data/event_study.json"], hashlib.sha256(saved).hexdigest())
        self.assertEqual(datetime.fromisoformat(first["time"]).tzinfo, timezone.utc)
        same = runs.record(*args)
        self.assertFalse(same["changed"])
        runs.record("replay", [], {}, [])
        self.assertEqual(runs.previous("event-study"), same)
        self.assertTrue(runs.preserve("event-study", self.study))
        crawler.save_json(self.study, {"n": 2})
        changed = runs.record(*args)
        self.assertTrue(changed["changed"])
        self.assertEqual(changed["successor_of"], same["time"])
        self.assertEqual(self.console.getvalue().count("results changed"), 1)
        self.assertEqual((self.data / "runs/event-study" / (same["time"] + ".json")).read_bytes(), saved)
        self.assertTrue(self.log.read_bytes().startswith(original))
        self.assertEqual([json.loads(line) for line in self.log.read_text().splitlines() if "event-study" in line],
                         [first, same, changed])

    def test_input_or_rule_change_is_not_a_correction(self):
        for price, window, n in [(100, 1, 1), (101, 1, 2), (101, 5, 3)]:
            crawler.save_json(self.prices, {"price": price})
            crawler.save_json(self.study, {"n": n})
            row = runs.record("event-study", [self.prices], {"window": window}, [self.study])
            self.assertFalse(row["changed"])

    def test_no_git(self):
        with patch.object(runs.subprocess, "check_output", side_effect=FileNotFoundError):
            runs.record("replay", [self.prices], {}, [])
        row = runs.previous("replay")
        self.assertIsNone(row["commit"])
        self.assertIsNone(row["dirty"])

    def test_interrupted_log_append_keeps_both_good_records(self):
        first = runs.record("replay", [], {}, [])
        with self.log.open("ab") as out:
            out.write(b'{"kind":')
        original = self.log.read_bytes()
        second = runs.record("event-study", [], {}, [])
        self.assertTrue(self.log.read_bytes().startswith(original))
        self.assertEqual(runs.previous("replay"), first)
        self.assertEqual(runs.previous("event-study"), second)

    def test_archive_failure_keeps_unrecorded_output(self):
        crawler.save_json(self.replayed, {"findings": [], "made": "2025-02-03"})
        original = self.replayed.read_bytes()
        (self.data / "runs").touch()  # the archive folder cannot be created
        with patch.object(sys, "argv", ["replay.py"]):
            replay.main()
        self.assertEqual(self.replayed.read_bytes(), original)
        self.assertIn("Couldn't archive", self.console.getvalue())
        self.assertIsNone(runs.previous("replay"))

    def test_live_detects_recomputed_equity_even_if_logs_stay_the_same(self):
        paper.live(datetime(2026, 3, 2, 14, tzinfo=timezone.utc))
        state = (paper.FOLDER / "state.json").read_bytes()
        equity = (paper.FOLDER / "equity.jsonl").read_bytes()
        paper.live(datetime(2026, 3, 2, 15, tzinfo=timezone.utc))
        old = runs.previous("paper-live")
        self.assertFalse(old["changed"])  # only the update time changed
        self.assertEqual(old["prior_outputs"]["data/paper/state.json"], hashlib.sha256(state).hexdigest())
        simulate = paper.engine.simulate

        def revised(*args, **kwargs):
            result = simulate(*args, **kwargs)
            result["equity"][0]["equity"] += 1
            return result

        with patch.object(paper.engine, "simulate", revised):
            paper.live(datetime(2026, 3, 2, 16, tzinfo=timezone.utc))
        self.assertEqual(runs.previous("paper-live")["successor_of"], old["time"])
        self.assertEqual((paper.FOLDER / "equity.jsonl").read_bytes(), equity)

    def test_backtest_preserves_all_files(self):
        crawler.save_json(self.prices, {"closes": {"SPY": {"2026-03-02": {"c": 100}, "2026-03-03": {"c": 100}}}})
        with patch.object(sys, "argv", ["paper", "--backtest"]):
            paper.main()
        self.assertIn("Sharpe unavailable", self.console.getvalue())
        first = runs.previous("paper-backtest")
        saved = {p.name: p.read_bytes() for p in paper.BACKTEST.iterdir()}
        paper.backtest()
        self.assertFalse(runs.previous("paper-backtest")["changed"])
        for name, data in saved.items():
            suffix = ".json" if name == "summary.json" else "." + name
            self.assertEqual((self.data / "runs/paper-backtest" / (first["time"] + suffix)).read_bytes(), data)

    def test_replay_and_study_share_inputs_and_keep_held_out_guard(self):
        crawler.save_json(crawler.DATA_FILE, {"filings": []})
        with patch.object(sys, "argv", ["replay.py"]):
            replay.main()
        with patch.object(sys, "argv", ["event_study.py", "--held-out"]):
            event_study.main()
            held = runs.previous("event-study-held-out")
            saved = self.study.read_bytes()
            with self.assertRaisesRegex(SystemExit, "Refusing"):
                event_study.main()
            self.assertEqual(runs.previous("event-study-held-out"), held)
        with patch.object(sys, "argv", ["event_study.py"]):
            event_study.main()
        archived = self.data / "runs/event-study-held-out" / (held["time"] + ".json")
        self.assertEqual(archived.read_bytes(), saved)
        self.assertIn("held_out", json.loads(self.study.read_text()))
        dev = runs.previous("event-study")
        self.assertNotIn("data/filings.json", dev["inputs"])
        self.assertEqual(dev["inputs"]["data/replay_findings.json"],
                         runs.previous("replay")["outputs"]["data/replay_findings.json"])
        with patch.object(sys, "argv", ["event_study.py", "--held-out", "--force-held-out"]):
            event_study.main()
        self.assertFalse(runs.previous("event-study-held-out")["changed"])
        self.assertEqual(len(self.log.read_text().splitlines()), 4)

    def test_accounting_replay_fingerprints_fetched_facts(self):
        crawler.save_json(crawler.DATA_FILE, {"companies": {"X": {"cik": "0000000001"}}, "filings": []})
        facts = {"cik": 1, "facts": {"us-gaap": {}}}
        with patch.object(sys, "argv", ["replay.py", "--accounting"]), \
                patch.object(crawler, "SECTOR_OF", {"X": "Tech"}), patch.object(crawler, "get") as get:
            get.return_value.json.return_value = facts
            replay.main()
            first = runs.previous("replay")
            self.assertEqual(first["inputs"]["companyfacts/X"], runs.digest(facts))
            facts["cik"] = 2
            replay.main()
            self.assertNotEqual(first["inputs"], runs.previous("replay")["inputs"])
