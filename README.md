# Ticker Desk

A Bloomberg-style market terminal in the browser, free and open to visitors: type a ticker or a short command and
the screen opens (`NVDA` = its chart, `WEI` = world markets, `SPY BT` = a backtest, `PORT` = portfolio risk). For
investors, students and the curious who want a fast, keyboard-first look at markets on free public data (Yahoo
Finance prices, Yahoo Finance + Google News headlines). Built on [Anvil](https://anvil.works) as native Anvil Forms
(Python + HTML templates, a layout, custom components, RepeatingPanels) with one JavaScript SVG chart engine.

- **App repo:** github.com/arkulinskis/ticker-desk (branch `master`). Anvil pulls `master`.
- **Live:** not published yet (planned `https://tickerdesk.anvil.app`)

## What it does

**Command line** (header, every page; start typing anywhere): symbols (`AAPL`, `^GSPC`, `EURUSD=X`, `BTC-USD`,
`SHEL.L`), symbol + function (`NVDA GP/N/BT/W`), comparisons (`AAPL VS MSFT`, `COMP AAPL MSFT`), screens (`WEI`,
`TOP`, `SECF`, `FX`, `CMDTY`, `RATES`, `CRYPTO`, `N`, `W`, `PORT`, `BT`, `HELP`), `FIND <name>`. Suggestions while
typing (arrow keys), history of the last 30 commands, amber function keys (WEI GP N BT PORT W HELP) and a New York
clock with the session state.

**World markets (#markets, WEI):** board of ~60 instruments in 7 groups (Americas, Europe, Asia-Pacific, rates,
currencies, commodities, crypto) with last, change, % and an intraday sparkline; sector heat map (11 SPDR ETFs);
top movers among 40 US large caps; your watchlist; market headlines. Refreshes every minute while open.

**Charts (#chart/SYM[/RANGE[/COMPARE]], GP):** 1D to MAX, candles or line, SMA 20/50/200, Bollinger bands, RSI pane,
volume, crosshair readout, comparison with a second symbol as % change; quote header; key numbers (day range, 52-week
range, volume, 1-year and YTD return, volatility, beta to the S&P 500, max drawdown, Sharpe, RSI); latest headlines;
Watch button. Chart settings remembered per browser. Unknown symbols get a friendly page with a search link.

**Headlines (#news[/SYM], N):** Yahoo Finance + Google News RSS, merged, deduplicated, newest first.

**Backtests (#backtest/SYM, BT):** five rules (SMA crossover, RSI mean reversion, time-series momentum, Bollinger
bounce, Donchian breakout) with two settings each, 1/3/5/10 years or MAX, trading costs in basis points; rule vs buy
and hold table (return, CAGR, volatility, Sharpe, Sortino, max drawdown, Calmar, worst day, trades, win rate, time in
market), growth-of-1 and drawdown charts, the last 60 trades. Members save runs and run them again on fresh prices.

**Portfolio risk (#risk, PORT):** up to 12 holdings with weights, 1/3/5 years, portfolio value; yearly return,
volatility, Sharpe, max drawdown, beta and correlation to the S&P 500, 1-day historical VaR 95/99 and expected
shortfall in dollars; growth and drawdown charts; per-holding return, volatility, beta and share of risk; correlation
heat map; stress tests (2018 Q4, Covid crash, 2022 bear market, 2025 tariff shock) and the five worst days. Six model
portfolios for everyone; members save their own.

**Watchlist (#watch, W, members):** add several symbols at once, live quotes, remove, five starters.

**Find (#find/QUERY)** symbol search by name; **Commands (#help)** the full command list and data notes.

**Data:** server-side only (Feed.py), cached in `market_cache` (1 min quotes to 1 day searches), the last good copy is
served marked as older when a feed is slow. Admin can clear the cache. Nothing here is investment advice.

## Setting it up in Anvil (once)

1. Anvil editor: **Create app → Clone from GitHub**, paste `https://github.com/arkulinskis/ticker-desk`.
2. Check the **Users** service (email + password, Continue with Google, sign-up on).
3. Accept the **Schema Mismatch** alert with **"The schema of the source code is correct"**.
4. **App Secrets**: create `admin_emails` = your email (never written in the code). Run it, sign in with **Continue with
   Google** using that email (it becomes the admin), then **Publish**.
5. Admin status report (users, rows, errors): `/_/api/admin/status` while signed in as an admin.
6. Lifetime access ($34, optional): everything stays free until you add the App Secret `stripe_secret_key`.
   Gate a paid feature with `lifetime.gate("Name")` (client) and `Lifetime.unlocked(user)` (server); review buyers
   in Admin → Lifetime sales. Steps: `APP_MAKER/money/lifetime/STRIPE_SETUP.md`.

## Working on it

See `.claude/skills/tickerdesk/SKILL.md`. In short:

```
python tools/check.py                    # Anvil's validator, JS syntax, asset hashes, server tests -> ALL CHECKS PASSED
python -I tools/ui_test.py               # the real app in the Anvil App Server (Docker) driven by headless Chrome
python -I tools/ui_test.py --shots DIR   # + screenshots of every page (desktop/phone, light/dark, guest/member)
git push origin master                   # deploy
```

## Project layout

```
client_code/    startup.py, router.py, state.py, auth.py, legal.py; Layouts/Shell, Pages/*, Components/*, Items/*, Dialogs/*
server_code/    Feed.py (Yahoo + news feeds, cache), Quant.py (maths), Markets.py (terminal callables), Desk.py (watchlist,
                portfolios, saved runs), common.py, Accounts.py, Admin.py, DemoData.py, Feedback.py, SchemaCheck.py, legal_server.py
theme/assets/   td-engine.js (SVG charts), app.css, icons.css (generated), app-kit.js, theme.css (spinner), icon.svg + PNGs
tools/          check.py, assets.py, build_icons.py, make_icons.py, ui_test.py + ui/, live/drive.mjs, testing/
```
