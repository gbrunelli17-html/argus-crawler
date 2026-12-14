/* dashboard/static/routes.js: company tab list, research groups, and old-address redirects as plain data.
   Kept separate from site.js so node can test every rule directly (see tests/test_routes.py).

   Routes.companyTabs(isPrivate) -> Array<[key, label]>
   Routes.GROUPS                 -> { past: { title, private, subs }, live: { title, private, subs } }
   Routes.INNER                  -> { subKey: existingPageName }
   Routes.redirect(hash)         -> newHash | null */
const Routes = (() => {
  // Each company tab: [key, label, privateOnly]. Keeping private flags here lets the public copy drop
  // private-only tabs (price and risk, short selling and simulated paper) in one place.
  const COMPANY_TABS = [
    ["overview", "Overview", false],
    ["income", "Income", false],
    ["balance", "Balance and cash", false],
    ["peers", "Against its peers", false],
    ["risk", "Price and risk", true],
    ["insiders", "Insiders", false],
    ["owners", "Funds", false],
    ["shorts", "Short selling", true],
    ["findings", "Findings", false],
    ["news", "News", false],
    ["filings", "Filings", false],
    ["paper", "Paper (simulated)", true],
    ["ahead", "Ahead", false],
    ["memo", "Memo", false],
  ];

  // Two research groups: past-data rules (historical and hypothetical) kept apart from live simulated runs.
  const GROUPS = {
    past: {
      title: "Past-data research",
      private: false,
      subs: [["study", "Event study"], ["backtest", "Backtest"], ["replay", "Replay"]],
    },
    live: {
      title: "Live simulated",
      private: true,
      subs: [["paper", "Paper account"], ["predictions", "Predictions"], ["arena", "Arena"]],
    },
  };

  // Existing page(...) registrations shown inside each research sub-tab, so their rendering code stays intact.
  const INNER = {
    study: "study",
    backtest: "backtest",
    replay: "sim/replay",
    paper: "sim/paper",
    predictions: "league",
    arena: "sim/arena",
  };

  // Old bookmarks kept alive by redirecting to the new grouped paths (keeping any trailing /arg).
  const REDIRECTS = [
    ["#study", "#research/past/study"],
    ["#backtest", "#research/past/backtest"],
    ["#sim/replay", "#research/past/replay"],
    ["#sim/paper", "#research/live/paper"],
    ["#league", "#research/live/predictions"],
  ];

  function companyTabs(isPrivate) {
    return COMPANY_TABS.filter(([, , priv]) => isPrivate || !priv).map(([k, label]) => [k, label]);
  }

  function redirect(hash) {
    const h = String(hash || "");
    for (const [oldPrefix, newPrefix] of REDIRECTS) {
      if (h === oldPrefix) return newPrefix;
      if (h.startsWith(oldPrefix + "/")) return newPrefix + h.slice(oldPrefix.length);
    }
    return null;
  }

  return { companyTabs, GROUPS, INNER, redirect };
})();
if (typeof module !== "undefined") module.exports = Routes;   // lets the tests load it in node
