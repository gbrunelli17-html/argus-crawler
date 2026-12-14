"""
python3 -m paper              live paper: act on new findings, fill at the next open, mark today's equity
python3 -m paper --backtest   the same rules on past findings (live + replayed), into data/paper/backtest/

SIMULATED RESEARCH ONLY: fake money, no brokerage, no real orders, ever (CLAUDE.md, owner's decision 2026-12-11).
Live paper and the backtest are kept apart: different folders, labels and colours on the Paper page.

Live paper's files in data/paper/ (git-ignored, never published):
  trades.jsonl  append-only: one line when a finding is first acted on ("decided", with the time and why), then one
                when it fills and one when it closes. Old lines are never changed.
  equity.jsonl  append-only: each trading day's simulated equity, cash and SPY's close
  state.json    rewritten each run: when live paper started, cash, positions and the headline numbers
A decision made at time T fills at the first open after both the finding's public_at and T, so a fill never uses a
price that was already known when it was decided.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argus_crawler   # noqa: E402
import timing   # noqa: E402
from findings import log   # noqa: E402
from paper import engine, strategy   # noqa: E402
from research import event_study, runs   # noqa: E402

SETTINGS = engine.Settings.from_strategy(strategy)
FOLDER = argus_crawler.DATA / "paper"
BACKTEST = FOLDER / "backtest"
CONVENTIONS = ("Simulated, next trading day open, splits before exits, dividends to prior-close holders, "
               "SPY total return from the first close.")


def paper_rules():
    constants = {k: v for k, v in vars(strategy).items() if k.isupper()}
    return {"strategy": constants, "finding_versions": log.RULE_VERSIONS}


def read_lines(path, prior=None):
    if not path.exists():
        return []
    out = []
    text = runs.read(path, prior) if prior is not None else path.read_text()
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue   # a half-written line (a crash mid-write) is skipped, never "fixed"
    return out


def append(path, rows):
    with path.open("a") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def trading_days(store):
    return sorted(((store.get("closes") or {}).get("SPY") or {}))


def live(now=None, say=print, on_fills=None):
    """One live run. Returns the summary. on_fills(new fills and closes) is called when there are any (the daily
    run uses it for a Mac notification)."""
    now = now or datetime.now(timezone.utc)
    FOLDER.mkdir(parents=True, exist_ok=True)
    inputs, prior = {}, {}
    store = runs.load(argus_crawler.PRICES_FILE, inputs)
    days = trading_days(store)
    if not days:
        say("Paper (simulated): no SPY prices saved yet, so nothing can be marked; skipped.")
        return None
    state_file, trades_file, equity_file = FOLDER / "state.json", FOLDER / "trades.jsonl", FOLDER / "equity.jsonl"
    state = runs.load(state_file, prior, strict=True)
    if not state.get("started"):
        state["started"] = now.astimezone(timing.NY).isoformat()   # only findings public from here on are acted on
    started = timing.to_ny(state["started"])
    logged = read_lines(trades_file, prior)
    decided = {r["id"]: r for r in logged if r["kind"] == "decided"}
    findings = (runs.load(argus_crawler.FINDINGS_FILE, inputs) or {}).get("findings", [])
    new = []
    for f in findings:
        fid = engine.finding_id(f)
        when = timing.to_ny(f.get("public_at"))
        if fid in decided or not strategy.rule_for(f) or not when or when < started:
            continue
        acted = max(when, now.astimezone(timing.NY))   # the later of "public" and "seen by this run"
        row = {"kind": "decided", "id": fid, "decided_at": now.astimezone(timing.NY).isoformat(),
               "ticker": f["ticker"], "sector": f.get("sector", "Other"), "rule": f["rule"], "strength": f.get("strength"),
               "text": f.get("text", ""), "link": f.get("link", ""), "public_at": acted.isoformat(),
               "finding_public_at": f.get("public_at"), "why": strategy.rule_for(f)["why"]}
        new.append(row)
        decided[fid] = row
    # Only the start and decisions feed the simulation. Old marks and the update time don't.
    inputs["start_and_decisions"] = runs.digest([state["started"], list(decided.values())])
    if not runs.preserve("paper-live", state_file):
        return None
    append(trades_file, new)
    orders = engine.plan_orders(list(decided.values()), days)
    result = engine.simulate(orders, store, days, start=started.date().isoformat(), settings=SETTINGS)
    done = {(r["kind"], r["id"], r.get("day")) for r in logged}
    fills = [{**t, "simulated": True} for t in result["trades"] if (t["kind"], t["id"], t["day"]) not in done]
    append(trades_file, fills)
    if fills and on_fills:
        on_fills(fills)
    have = {r["day"] for r in read_lines(equity_file, prior)}
    append(equity_file, [r for r in result["equity"] if r["day"] not in have])
    summ = engine.summary(result, SETTINGS)
    state.update({"cash": round(result["cash"], 2), "positions": result["positions"], "summary": summ,
                  "updated": now.isoformat(), "label": "Live paper (simulated)"})
    argus_crawler.save_json(state_file, state, indent=1)
    runs.record("paper-live", inputs, paper_rules(), [state_file, trades_file, equity_file], CONVENTIONS,
                result=[result, summ], prior=prior)
    say(f"Paper (simulated): {len(new)} new decisions, {len(fills)} new fills/closes, "
        f"simulated equity ${result['equity'][-1]['equity']:,.0f}" if result["equity"] else
        f"Paper (simulated): {len(new)} new decisions; no trading day since it started yet.")
    return summ


def backtest(say=print):
    """The same rules on past findings (live + replayed). Rewritten each run: it's a study, not a log."""
    inputs = {}
    store = runs.load(argus_crawler.PRICES_FILE, inputs)
    days = trading_days(store)
    if not days:
        say("Backtest (simulated, past data): no SPY prices saved yet.")
        return None
    live_f = (runs.load(argus_crawler.FINDINGS_FILE, inputs) or {}).get("findings", [])
    replay = runs.load(event_study.REPLAY, inputs, strict=True).get("findings", [])
    orders = engine.plan_orders(event_study.merge(live_f, replay), days)
    result = engine.simulate(orders, store, days, settings=SETTINGS)
    BACKTEST.mkdir(parents=True, exist_ok=True)
    summary, trades, equity = BACKTEST / "summary.json", BACKTEST / "trades.jsonl", BACKTEST / "equity.jsonl"
    if not runs.preserve("paper-backtest", summary, trades, equity):
        return None
    trades.write_text("".join(json.dumps({**t, "simulated": True}) + "\n" for t in result["trades"]))
    equity.write_text("".join(json.dumps(r) + "\n" for r in result["equity"]))
    summ = {**engine.summary(result, SETTINGS), "label": "Backtest (simulated, past data)", "orders": len(orders),
            "made": datetime.now(timezone.utc).isoformat(), "rules": strategy.RULES}
    argus_crawler.save_json(summary, summ, indent=1)
    runs.record("paper-backtest", inputs, paper_rules(), [summary, trades, equity], CONVENTIONS,
                result=[result, {k: v for k, v in summ.items() if k != "made"}])
    return summ


def daily(say=print):
    """The daily routine's paper step (argus_crawler.py --daily, after the check): live paper, the week's summary in
    data/paper/weekly/, and a notification for any new simulated fills. Each part catches its own failure."""
    from findings import alerts
    from paper import weekly
    def tell(fills):
        lines = weekly.fill_lines(fills)
        if lines:
            alerts.notify("Paper trading (simulated)", "; ".join(lines[:3]) + (f" and {len(lines) - 3} more" if len(lines) > 3 else ""))
    try:
        live(say=say, on_fills=tell)
    except Exception as e:
        say(f"Paper (simulated) didn't run: {str(e)[:150]}")
    try:
        from paper import arena
        arena.live(say=say)
    except Exception as e:
        say(f"Arena (simulated) didn't run: {str(e)[:150]}")
    try:
        state_file = FOLDER / "state.json"
        if state_file.exists():
            path = weekly.write_week(FOLDER, read_lines(FOLDER / "trades.jsonl"), read_lines(FOLDER / "equity.jsonl"),
                                     json.loads(state_file.read_text()))
            say(f"Paper (simulated): this week's summary in {path.relative_to(argus_crawler.HERE)}.")
    except Exception as e:
        say(f"Couldn't write the paper week's summary: {str(e)[:150]}")


def main():
    ap = argparse.ArgumentParser(description="Simulated paper trading (fake money, no brokerage, no real orders).")
    ap.add_argument("--backtest", action="store_true", help="run the rules on past findings into data/paper/backtest/")
    ap.add_argument("--arena", action="store_true", help="backtest all simulated arena bots")
    args = ap.parse_args()
    if args.arena:
        from paper import arena
        arena.backtest()
        return
    if args.backtest:
        s = backtest()
        if s and s.get("days", 0) >= 2:
            sharpe = f"{s['sharpe']:.2f}" if s["sharpe"] is not None else "unavailable"
            spy = f"{s['spy_return'] * 100:+.1f}%" if s["spy_return"] is not None else "unavailable"
            print(f"Backtest (simulated, past data), {s['first']} to {s['last']}: {s['opened']} simulated positions opened, "
                  f"{s['skipped']} skipped; simulated return {s['return'] * 100:+.1f}% vs SPY {spy}; "
                  f"Sharpe {sharpe} (0% rate); max drawdown {s['drawdown']['drawdown'] * 100:.1f}%.")
    else:
        live()


if __name__ == "__main__":
    main()
