"""Private simulated accounts. Only the existing paper runner writes Original's live files."""
import json
from dataclasses import asdict
from datetime import datetime, timezone

import argus_crawler as crawler
import timing
from paper import __main__ as paper, bots, engine, strategy
from research import event_study, runs


def settings_for(bot):
    return engine.Settings.from_strategy(strategy).replace(**bot.BOT["settings"])


def describe(bot, result, count, label):
    info = bot.BOT
    return {**engine.summary(result, settings_for(bot)), "label": label, "orders": count,
            **{k: info[k] for k in ("id", "rules", "written", "results_seen")}}


def rules(bot):
    return {**paper.paper_rules(), "bot": bot.BOT, "settings": asdict(settings_for(bot))}


def backtest(say=print):
    inputs = {}
    store = runs.load(crawler.PRICES_FILE, inputs)
    days = paper.trading_days(store)
    if not days:
        say("Arena (simulated): no SPY prices saved yet.")
        return []
    current = runs.load(crawler.FINDINGS_FILE, inputs).get("findings", [])
    replay = runs.load(event_study.REPLAY, inputs, strict=True).get("findings", [])
    findings = event_study.merge(current, replay)
    summaries = []
    for bot in bots.ALL:
        bid = bot.BOT["id"]
        kind = "arena-backtest-" + bid
        orders = bot.signals(findings, store, days)
        result = engine.simulate(orders, store, days, settings=settings_for(bot))
        folder = crawler.ARENA_DIR / bid / "backtest"
        folder.mkdir(parents=True, exist_ok=True)
        summary, trades, equity = folder / "summary.json", folder / "trades.jsonl", folder / "equity.jsonl"
        if not runs.preserve(kind, summary, trades, equity):
            continue
        trades.write_text("".join(json.dumps({**t, "simulated": True}) + "\n" for t in result["trades"]))
        equity.write_text("".join(json.dumps(r) + "\n" for r in result["equity"]))
        s = describe(bot, result, len(orders), "Backtest (simulated, past data)")
        made = datetime.now(timezone.utc).isoformat()
        crawler.save_json(summary, {**s, "made": made}, indent=1)
        runs.record(kind, inputs, rules(bot), [summary, trades, equity], paper.CONVENTIONS, result=[result, s])
        s["made"] = made
        summaries.append(s)
        say(f"{bid} (simulated backtest): {len(orders)} orders.")
    return summaries


def live_bot(bot, now, store, days, findings, inputs):
    bid = bot.BOT["id"]
    kind = "arena-live-" + bid
    folder = crawler.ARENA_DIR / bid / "live"
    folder.mkdir(parents=True, exist_ok=True)
    state_file, trades, equity = folder / "state.json", folder / "trades.jsonl", folder / "equity.jsonl"
    prior = {}
    state = runs.load(state_file, prior, strict=True)
    # The next session isn't known until its SPY row arrives. Never guess holidays.
    first = timing.to_ny(state.setdefault("first_run", now.isoformat()))
    start = state.get("started") or timing.earliest_fill(first, days)
    state["started"] = start
    active = [d for d in days if start and d >= start]
    logged = paper.read_lines(trades, prior)
    decided = {r["id"]: r for r in logged if r["kind"] == "decided"}
    candidates = []
    if bot is bots.spy_hold:
        candidates = [bot.standing_order(first, active)]
    elif active:
        eligible = []
        for f in findings:
            public = timing.to_ny(f.get("public_at"))
            if public and start <= public.date().isoformat() and public <= now:
                eligible.append(f)
        candidates = bot.signals(eligible, store, active)
    new = []
    for order in candidates:
        public = timing.to_ny(order["public_at"])
        if order["id"] in decided or not public or public > now:
            continue
        if bot is not bots.spy_hold and public.date().isoformat() < start:
            continue
        # A delayed run cannot use an open it already knows. Freeze even random picks.
        row = {**order, "kind": "decided", "simulated": True, "decided_at": now.isoformat(),
               "fill_day": None}
        new.append(row)
        decided[row["id"]] = row
    if not runs.preserve(kind, state_file):
        return None
    paper.append(trades, new)
    orders = []
    for row in decided.values():
        acted = max(timing.to_ny(row["public_at"]), timing.to_ny(row["decided_at"]))
        orders.append({**row, "fill_day": timing.earliest_fill(acted, active)})
    result = engine.simulate(orders, store, active, settings=settings_for(bot))
    done = {(r["id"], r["kind"], r.get("day")) for r in logged}
    paper.append(trades, [{**t, "simulated": True} for t in result["trades"]
                          if (t["id"], t["kind"], t["day"]) not in done])
    have = {r["day"] for r in paper.read_lines(equity, prior)}
    paper.append(equity, [r for r in result["equity"] if r["day"] not in have])
    s = describe(bot, result, len(orders), "Live (simulated)")
    state.update(summary=s, positions=result["positions"], cash=round(result["cash"], 2), updated=now.isoformat())
    crawler.save_json(state_file, state, indent=1)
    inputs = {**inputs, "start_and_decisions": runs.digest([start, list(decided.values())])}
    runs.record(kind, inputs, rules(bot), [state_file, trades, equity], paper.CONVENTIONS,
                result=[result, s], prior=prior)
    return s


def live(now=None, say=print):
    now = (now or datetime.now(timezone.utc)).astimezone(timing.NY)
    inputs = {}
    store = runs.load(crawler.PRICES_FILE, inputs)
    # Only completed sessions can supply signals or equity marks.
    days = [d for d in paper.trading_days(store) if d < now.date().isoformat()
            or (d == now.date().isoformat() and now.hour >= 16)]
    findings = runs.load(crawler.FINDINGS_FILE, inputs).get("findings", [])
    summaries = []
    for bot in bots.ALL:
        if bot is bots.original:
            s = runs.load(paper.FOLDER / "state.json", {}).get("summary")
        else:
            s = live_bot(bot, now, store, days, findings, inputs)
        if s is not None:
            summaries.append(s)
    say(f"Arena (simulated): {len(summaries)} live accounts.")
    return summaries


def payload():
    """Align saved marks only. Missing sessions stay blank, including before launch."""
    days, stamps, entries = set(), [], []
    benchmarks = []
    for bot in bots.ALL:
        bid = bot.BOT["id"]
        entry = {k: v for k, v in bot.BOT.items() if k != "settings"}
        for mode in ("backtest", "live"):
            folder = crawler.ARENA_DIR / bid / mode
            if mode == "live" and bot is bots.original:
                folder = paper.FOLDER
            live_mode = mode == "live"
            saved = runs.load(folder / ("state.json" if live_mode else "summary.json"), {})
            if live_mode and not saved:
                entry[mode] = None
                continue
            stamp = saved.get("updated" if live_mode else "made")
            if stamp:
                stamps.append(stamp)
            marks, benchmark = {}, {}
            for row in paper.read_lines(folder / "equity.jsonl"):
                day = row["day"]
                days.add(day)
                marks[day] = round(row["equity"])
                if row.get("spy_tr") is not None:
                    benchmark[day] = row["spy_tr"]
            if benchmark:
                benchmarks.append(benchmark)
            trades = [t for t in paper.read_lines(folder / "trades.jsonl") if t["kind"] != "decided"]
            entry[mode] = {"summary": saved.get("summary", {}) if live_mode else saved,
                           "eq": marks, "trades": trades[-60:][::-1]}
        entries.append(entry)
    days = sorted(days)
    # Each live benchmark starts at 1. Join series only where a common mark gives the scale.
    benchmarks.sort(key=min)
    spy = {}
    for series in benchmarks:
        overlap = next((d for d in series if d in spy and series[d]), None)
        if spy and not overlap:
            continue
        scale = spy[overlap] / series[overlap] if overlap else 1
        for day, value in series.items():
            spy.setdefault(day, value * scale)
    for entry in entries:
        for mode in ("backtest", "live"):
            section = entry[mode]
            if section:
                section["eq"] = [section["eq"].get(d) for d in days]
    return {"made": max(stamps, key=timing.to_ny, default=None), "days": days,
            "bots": entries, "spy": [spy.get(d) for d in days]}
