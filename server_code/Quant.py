"""The maths behind Backtest and Risk, in plain Python (no numpy needed on Anvil's server).

Conventions:
  - prices are daily adjusted closes (dividends and splits included), dates are ISO strings
  - a strategy's signal is decided at a day's close and held from the NEXT day (no look-ahead)
  - a change of position costs `cost_bps` basis points of the money moved; cash earns nothing
  - a year has 252 trading days; Sharpe and Sortino use a 0% risk-free rate (said on the page)
"""
import math

TRADING_DAYS = 252

STRATEGIES = {
    "sma_cross": {"name": "Moving-average crossover", "a": ("Fast SMA (days)", 50, 2, 250), "b": ("Slow SMA (days)", 200, 5, 400),
                  "rule": "Long while the {a}-day average is above the {b}-day average, in cash otherwise."},
    "rsi_revert": {"name": "RSI mean reversion", "a": ("Buy below RSI", 30, 5, 50), "b": ("Sell above RSI", 70, 50, 95),
                   "rule": "Buy when the 14-day RSI closes below {a}, sell when it closes above {b}."},
    "momentum": {"name": "Time-series momentum", "a": ("Look-back (days)", 126, 10, 400), "b": ("Skip recent (days)", 21, 0, 60),
                 "rule": "Long while the return from {a} to {b} trading days ago is positive, in cash otherwise."},
    "bollinger": {"name": "Bollinger bounce", "a": ("Window (days)", 20, 5, 100), "b": ("Band width (x0.1 sd)", 20, 5, 40),
                  "rule": "Buy on a close below the lower band ({a} days, {b10} standard deviations), sell back at the middle band."},
    "breakout": {"name": "Donchian breakout", "a": ("Entry high (days)", 55, 5, 250), "b": ("Exit low (days)", 20, 3, 120),
                 "rule": "Buy on a close above the {a}-day high, sell on a close below the {b}-day low."},
}


# ------------------------------------------------------------------------------------------------ basics
def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def stdev(xs):
    if len(xs) < 2:
        return 0.0
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def returns(prices):
    return [prices[i] / prices[i - 1] - 1 if prices[i - 1] else 0.0 for i in range(1, len(prices))]


def sma(xs, n):
    out, s = [None] * len(xs), 0.0
    for i, x in enumerate(xs):
        s += x
        if i >= n:
            s -= xs[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def rolling_std(xs, n):
    out = [None] * len(xs)
    for i in range(n - 1, len(xs)):
        out[i] = stdev(xs[i - n + 1:i + 1])
    return out


def rsi(xs, n=14):
    """Wilder's RSI; None until n changes are known."""
    out = [None] * len(xs)
    if len(xs) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        ch = xs[i] - xs[i - 1]
        gains += max(ch, 0)
        losses += max(-ch, 0)
    ag, al = gains / n, losses / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(xs)):
        ch = xs[i] - xs[i - 1]
        ag = (ag * (n - 1) + max(ch, 0)) / n
        al = (al * (n - 1) + max(-ch, 0)) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def drawdowns(equity):
    peak, out = equity[0] if equity else 1.0, []
    for v in equity:
        peak = max(peak, v)
        out.append(v / peak - 1 if peak else 0.0)
    return out


def percentile(xs, p):
    """p in 0..100, linear interpolation (numpy's default)."""
    if not xs:
        return 0.0
    s = sorted(xs)
    k = (len(s) - 1) * p / 100.0
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summary(dates, equity, daily_rets):
    """Headline numbers for an equity curve that starts at 1."""
    if len(equity) < 2:
        return {}
    days = max(1, (_ordinal(dates[-1]) - _ordinal(dates[0])))
    total = equity[-1] / equity[0] - 1
    years = days / 365.25
    cagr = (equity[-1] / equity[0]) ** (1 / years) - 1 if years > 0 and equity[-1] > 0 else None
    vol = stdev(daily_rets) * math.sqrt(TRADING_DAYS)
    down = [r for r in daily_rets if r < 0]
    dvol = math.sqrt(sum(r * r for r in down) / len(daily_rets)) * math.sqrt(TRADING_DAYS) if daily_rets else 0
    ann_mean = mean(daily_rets) * TRADING_DAYS
    dd = drawdowns(equity)
    mdd = min(dd)
    trough = dd.index(mdd)
    peak = max(range(trough + 1), key=lambda i: equity[i])
    return {"total": total, "cagr": cagr, "vol": vol, "sharpe": ann_mean / vol if vol else None,
            "sortino": ann_mean / dvol if dvol else None, "max_dd": mdd, "dd_from": dates[peak], "dd_to": dates[trough],
            "calmar": (cagr / -mdd) if (cagr is not None and mdd < 0) else None,
            "best_day": max(daily_rets) if daily_rets else 0, "worst_day": min(daily_rets) if daily_rets else 0}


def _ordinal(iso):
    y, m, d = (int(x) for x in iso[:10].split("-"))
    # days since 0001-01-01 without importing datetime (fast enough, exact for the Gregorian calendar)
    a = (14 - m) // 12
    yy, mm = y + 4800 - a, m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400


def thin(seq, limit=520):
    """Every k-th point (plus the last) so a chart never gets more than `limit` points."""
    if len(seq) <= limit:
        return list(range(len(seq)))
    step = len(seq) / float(limit)
    idx = sorted({int(i * step) for i in range(limit)} | {len(seq) - 1})
    return idx


# ------------------------------------------------------------------------------------------------ backtest
def check_params(strategy, a, b):
    """Typed numbers are rejected, never defaulted. Returns (a, b) as numbers or an error sentence."""
    spec = STRATEGIES.get(strategy)
    if spec is None:
        return "Pick a strategy from the list."
    vals = []
    for (label, _default, lo, hi), raw in ((spec["a"], a), (spec["b"], b)):
        try:
            v = float(raw)
        except (TypeError, ValueError):
            return "%s must be a number." % label
        if v != v or v < float(lo) or v > float(hi):
            return "%s must be between %s and %s." % (label, lo, hi)
        vals.append(v)
    if strategy == "sma_cross" and vals[0] >= vals[1]:
        return "The fast average must be shorter than the slow one."
    if strategy == "rsi_revert" and vals[0] >= vals[1]:
        return "Buy-below must be lower than sell-above."
    if strategy == "momentum" and vals[1] >= vals[0]:
        return "Skip-recent must be shorter than the look-back."
    return tuple(vals)


def signals(strategy, prices, a, b):
    """1 = want to be long after this close, 0 = cash. Same length as prices."""
    n = len(prices)
    pos, out = 0, [0] * n
    if strategy == "sma_cross":
        f, s = sma(prices, int(a)), sma(prices, int(b))
        for i in range(n):
            if f[i] is not None and s[i] is not None:
                pos = 1 if f[i] > s[i] else 0
            out[i] = pos
    elif strategy == "rsi_revert":
        r = rsi(prices, 14)
        for i in range(n):
            if r[i] is not None:
                if pos == 0 and r[i] < a:
                    pos = 1
                elif pos == 1 and r[i] > b:
                    pos = 0
            out[i] = pos
    elif strategy == "momentum":
        lb, skip = int(a), int(b)
        for i in range(n):
            if i - lb >= 0 and prices[i - lb]:
                pos = 1 if prices[i - skip] / prices[i - lb] - 1 > 0 else 0
            out[i] = pos
    elif strategy == "bollinger":
        w, k = int(a), b / 10.0
        mid, sd = sma(prices, w), rolling_std(prices, w)
        for i in range(n):
            if mid[i] is not None and sd[i] is not None:
                if pos == 0 and prices[i] < mid[i] - k * sd[i]:
                    pos = 1
                elif pos == 1 and prices[i] >= mid[i]:
                    pos = 0
            out[i] = pos
    elif strategy == "breakout":
        ne, nx = int(a), int(b)
        for i in range(n):
            if i >= ne and pos == 0 and prices[i] > max(prices[i - ne:i]):
                pos = 1
            elif i >= nx and pos == 1 and prices[i] < min(prices[i - nx:i]):
                pos = 0
            out[i] = pos
    return out


def under_water(dates, equity):
    """The longest stretch below an earlier high: {"days", "from", "to", "open"} (calendar days; open = not recovered at the end)."""
    best = {"days": 0, "from": "", "to": "", "open": False}
    if not equity:
        return best
    peak, at, wet = equity[0], 0, False
    for i in range(1, len(equity) + 1):
        end = i == len(equity)
        if end or equity[i] >= peak:
            if wet:  # it recovered on this day, or the test ended first
                j = i - 1 if end else i
                n = _ordinal(dates[j]) - _ordinal(dates[at])
                if n > best["days"]:
                    best = {"days": n, "from": dates[at], "to": dates[j], "open": end}
            if end:
                break
            peak, at, wet = equity[i], i, False
        else:
            wet = True
    return best


def backtest(dates, prices, strategy, a, b, cost_bps=5.0, lag=0):
    """Run one strategy. Returns curves (thinned), both summaries, trades and exposure. A signal at a close trades at that same close and
    earns from the next day; lag=1 acts one trading day later (the honesty panel shows both)."""
    sig = signals(strategy, prices, a, b)
    cost = cost_bps / 10000.0
    eq, bh, rets, bh_rets = [1.0], [1.0], [], []
    trades, open_trade, held, moves = [], None, 0, 0
    for i in range(1, len(prices)):
        r = prices[i] / prices[i - 1] - 1 if prices[i - 1] else 0.0
        pos = sig[i - 1 - lag] if i - 1 - lag >= 0 else 0
        prev = sig[i - 2 - lag] if i - 2 - lag >= 0 else 0
        day = pos * r
        if pos != prev:
            day -= cost
            moves += 1
            if pos == 1:
                open_trade = {"in": dates[i - 1], "in_px": prices[i - 1]}
            elif open_trade is not None:
                open_trade.update({"out": dates[i - 1], "out_px": prices[i - 1]})
                trades.append(open_trade)
                open_trade = None
        held += pos
        rets.append(day)
        bh_rets.append(r)
        eq.append(eq[-1] * (1 + day))
        bh.append(bh[-1] * (1 + r))
    if open_trade is not None:
        open_trade.update({"out": dates[-1], "out_px": prices[-1], "open": True})
        trades.append(open_trade)
    for t in trades:
        t["ret"] = t["out_px"] / t["in_px"] - 1 - 2 * cost if t["in_px"] else 0.0
        t["days"] = _ordinal(t["out"]) - _ordinal(t["in"])
    closed = [t for t in trades if not t.get("open")]
    wins = [t for t in closed if t["ret"] > 0]
    s, bs = summary(dates, eq, rets), summary(dates, bh, bh_rets)
    s.update({"trades": len(trades), "win_rate": (len(wins) / len(closed)) if closed else None,
              "avg_trade": mean([t["ret"] for t in closed]) if closed else None,
              "exposure": held / max(1, len(rets))})
    idx = thin(dates)
    dd = drawdowns(eq)
    return {"strategy": s, "bench": bs, "trades": trades, "moves": moves, "water": under_water(dates, eq), "bench_water": under_water(dates, bh),
            "curve": {"d": [dates[i] for i in idx], "s": [round(eq[i], 5) for i in idx], "b": [round(bh[i], 5) for i in idx],
                      "dd": [round(dd[i], 5) for i in idx]},
            "in_market": sig[-1] == 1}


# ------------------------------------------------------------------------------------------------ risk
def align(series):
    """{sym: (dates, prices)} -> (common dates, {sym: prices on those dates}). Weekends of crypto drop out."""
    common = None
    maps = {}
    for sym, (d, p) in series.items():
        maps[sym] = dict(zip(d, p))
        common = set(d) if common is None else common & set(d)
    days = sorted(common or [])
    return days, {sym: [m[x] for x in days] for sym, m in maps.items()}


def cov(x, y):
    mx, my = mean(x), mean(y)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (len(x) - 1) if len(x) > 1 else 0.0


SCENARIOS = [
    ("Covid crash", "2020-02-19", "2020-03-23"),
    ("2022 bear market", "2022-01-03", "2022-10-12"),
    ("2025 tariff shock", "2025-02-19", "2025-04-08"),
    ("2018 Q4 sell-off", "2018-09-20", "2018-12-24"),
]


def risk(series, weights, bench, notional):
    """series: {sym: (dates, prices)} incl. the benchmark; weights: {sym: fraction summing to 1}."""
    days, px = align(series)
    if len(days) < 30:
        return None
    rets = {s: returns(px[s]) for s in px}
    syms = list(weights.keys())
    n = len(days) - 1
    port = [sum(weights[s] * rets[s][i] for s in syms) for i in range(n)]
    bret = rets[bench]
    eq, beq = [1.0], [1.0]
    for i in range(n):
        eq.append(eq[-1] * (1 + port[i]))
        beq.append(beq[-1] * (1 + bret[i]))
    s, bs = summary(days, eq, port), summary(days, beq, bret)
    var_b = cov(bret, bret)
    beta = cov(port, bret) / var_b if var_b else None
    sp, sb = stdev(port), stdev(bret)
    corr_b = cov(port, bret) / (sp * sb) if sp and sb else None
    mu = mean(port)
    var95, var99 = -percentile(port, 5), -percentile(port, 1)
    tail = [r for r in port if r <= -var95]
    cvar95 = -mean(tail) if tail else var95
    pvar95 = 1.6449 * sp - mu
    # covariance matrix, risk contributions, correlations
    cm = [[cov(rets[a], rets[b]) for b in syms] for a in syms]
    w = [weights[x] for x in syms]
    var_p = sum(w[i] * w[j] * cm[i][j] for i in range(len(syms)) for j in range(len(syms)))
    holdings = []
    for i, x in enumerate(syms):
        marg = sum(cm[i][j] * w[j] for j in range(len(syms)))
        rs = summary(days, _growth(rets[x]), rets[x])
        holdings.append({"symbol": x, "weight": w[i], "ann_ret": rs.get("cagr"), "vol": rs.get("vol"),
                         "beta": cov(rets[x], bret) / var_b if var_b else None,
                         "contrib": (w[i] * marg / var_p) if var_p else None, "max_dd": rs.get("max_dd")})
    corr = []
    for i, a in enumerate(syms):
        row = []
        for j, b in enumerate(syms):
            d = math.sqrt(cm[i][i] * cm[j][j])
            row.append(round(cm[i][j] / d, 3) if d else 0.0)
        corr.append(row)
    worst = sorted(range(n), key=lambda i: port[i])[:5]
    scen = []
    for name, a, b in SCENARIOS:
        if days[0] <= a and days[-1] >= b:
            ia = next(i for i, d in enumerate(days) if d >= a)
            ib = max(i for i, d in enumerate(days) if d <= b)
            if ib > ia:
                scen.append({"name": name, "from": days[ia], "to": days[ib], "port": eq[ib] / eq[ia] - 1,
                             "bench": beq[ib] / beq[ia] - 1})
    idx = thin(days)
    dd = drawdowns(eq)
    s.update({"beta": beta, "corr_bench": corr_b, "var95": var95, "var99": var99, "cvar95": cvar95, "pvar95": pvar95,
              "var95_cash": var95 * notional, "var99_cash": var99 * notional, "cvar95_cash": cvar95 * notional})
    return {"port": s, "bench": bs, "holdings": holdings, "corr": corr, "symbols": syms,
            "worst": [{"date": days[i + 1], "port": port[i], "bench": bret[i]} for i in worst],
            "scenarios": scen, "from": days[0], "to": days[-1], "days": len(days),
            "curve": {"d": [days[i] for i in idx], "s": [round(eq[i], 5) for i in idx], "b": [round(beq[i], 5) for i in idx],
                      "dd": [round(dd[i], 5) for i in idx]}}


def _growth(rets):
    eq = [1.0]
    for r in rets:
        eq.append(eq[-1] * (1 + r))
    return eq
