# Ticker Desk

A Bloomberg-style market terminal in the browser, free and open to visitors: type a ticker or a short command and
the screen opens (`NVDA` = its chart, `WEI` = world markets, `SPY BT` = a backtest, `PORT` = portfolio risk). For
investors, students and the curious who want a fast, keyboard-first look at markets on free public data (Yahoo
Finance prices, Yahoo Finance + Google News headlines). Built on [Anvil](https://anvil.works) as native Anvil Forms
(Python + HTML templates, a layout, custom components, RepeatingPanels) with one JavaScript SVG chart engine.

- **App repo:** github.com/arkulinskis/ticker-desk (branch `master`). Anvil pulls `master`.
- **Live:** https://tickerdesk.arvioffice.com
- **Anvil editor:** https://anvil.works/build/apps/XSTEZX2HCZZ4UJJP

## What it does

**Command line** (header, every page; start typing anywhere): symbols (`AAPL`, `^GSPC`, `EURUSD=X`, `BTC-USD`,
`SHEL.L`), symbol + function (`NVDA GP/N/BT/W/NOTE`), comparisons of two to six symbols (`AAPL VS MSFT VS GOOGL`,
`COMP AAPL MSFT`), `$W` for a ticker spelled like a command, screens (`WEI`, `MAP`, `HOLD`, `TOP`, `SECF`, `FX`, `CMDTY`, `RATES`, `CRYPTO`, `N`, `W`, `PORT`, `BT`, `CLUB`, `PAPER`, `EARN`, `LAY`, `DRILL`, `HELP`), `NVDA SNAP / FIL / EARN`, `SAVE <name>` and `OPEN <name>` for layouts, `FIND <name>`. A starter list on focus,
the functions of a ticker as soon as it is typed, suggestions while
typing (arrow keys), history of the last 30 commands, amber function keys (WEI GP N BT HOLD PORT W CLUB HELP) and a New York
clock with the session state.

**World markets (#markets, WEI):** board of 38 instruments in 7 groups (Americas, Europe, Asia-Pacific, rates,
currencies, commodities, crypto) with last, change, % and an intraday sparkline; sector heat map (11 SPDR ETFs);
top movers among 40 US large caps; your watchlist; market headlines. Refreshes every minute while open.
On top, the **market relief** (MAP), a 3D treemap of 40 large US companies: tile size = money traded, the flat ground = the
previous close, gains rise and losses sink, a slider replays the day, a click opens the chart. Without WebGL the same
tiles are flat links. Every price on the desk carries its own time ("12 min ago", "24 Dec, 13:00") and the clock knows
the New York holidays and short days.

**Holdings (#holdings, HOLD):** type or import (CSV) your buys and sells; the page works out what they are worth and what
they made, split into price, dividends and exchange rates, with later splits, pence quotes and first-in-first-out sells
handled; worth against the money put in and against the same cash in SPY; dividends by year; export to CSV. Guests see
a labelled example and can keep trades in their browser, then move them to an account.

**Charts (#chart/SYM[/RANGE[/COMPARE]], GP):** 1D to MAX, candles or line, SMA 20/50/200, Bollinger bands, RSI pane,
volume, crosshair readout, comparison of up to six symbols from the first day they all have a price (with dividends and largest
drop in a table); dated notes that keep the price of their day and put a flag on the chart (members);
your own buys and sells from Holdings as arrows on the chart, and in words under it; quote header; key numbers (day range, 52-week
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

**Watchlist (#watch, W, members):** add several symbols at once, live quotes, its own relief, notes, five starters, and
price levels (above / below) that also catch a cross while you were away. Levels are checked when the list is opened
and while it stays open; no email or phone message is sent.

**Club room (#club, CLUB):** a private room for an investment club, opened by link and code. Shared watchlist, notes, results dates
and filing quotes; a pitch log with date, price of that day, reason, and what happened since against the S&P 500 fund. Lead, member
and alumni (read and export) roles that can be handed on, so a room outlives any one account; full export. When two people save the same note, both versions stay.
Only members see anything; the name in a room is chosen by the person, never taken from an email.

**Practice trades (#paper, PAPER, members):** practice money, apart from Holdings. Every trade needs a reason, fills at the newest price in the feed (never one
older than the price shown), and is asked about again after 90 days (on the desk, and through a calendar file).

**Results dates (#earnings, EARN, members):** dates typed or confirmed by a member or a club ("entered by"), never guessed, with how the price moved
around past ones.

**Layouts (#layout, LAY):** put screens side by side with `SAVE MORNING`, open them with `MORNING`. A shared link carries what the
screens show, never holdings, amounts or notes.

**Command trainer (#drill, DRILL):** ten commands on the real command line in two minutes; hints fade as you learn. Progress stays in the browser.

**Picture (NVDA SNAP):** a 1600 x 900 picture of a chart for a slide, made in the browser, always with source, time and "Not investment advice".

**Filing quotes (NVDA FIL):** links to the official filing index, and quotes a member pastes with section or page and an official link. No copy of a document is stored.

**Where a price comes from:** every price names its source and the delay Yahoo states for that exchange, or "delay unknown". Backtests carry a
"Before you believe it" column: costs, number of trades, the index with dividends over the same days, longest time under water, and how many ideas you tried.
Pages link to the matching free lesson in Master Investor.

**Find (#find/QUERY)** symbol search by name; **Commands (#help)** the full command list and data notes.

**Data:** server-side only (Feed.py), cached in `market_cache` (1 min quotes to 1 day searches), the last good copy is
served marked as older when a feed is slow. After a 429 the desk stops asking Yahoo for two minutes and says so. Admin can clear the cache. Nothing here is investment advice.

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

<!-- libraries:start -->
## Libraries and outside services

What this project uses besides its own code. Generated by `APP_MAKER/tools/libraries.py`; to change it, edit `APP_MAKER/libraries/catalog.py` and re-run the script.

| Name | How it gets in | Used here for |
|---|---|---|
| [Stripe Payment Links](https://stripe.com/payments/payment-links) | Outside web service | A ready-made Stripe checkout page for one product or price, shared as a link. |
| [Yahoo Finance (keyless chart, spark and search endpoints)](https://finance.yahoo.com) | Outside web service | Market prices, price history and symbol search for stocks, funds, indices, currencies, futures and crypto. |
| [Yahoo Finance and Google News RSS](https://news.google.com) | Outside web service | Latest headlines for a company or search term as RSS. |
| [Google Fonts](https://fonts.google.com) | Loaded from a CDN | IBM Plex Mono, Schibsted Grotesk |

**Built into the browser:** localStorage.

**Anvil platform:** Anvil, Anvil Data Tables, Anvil JS bridge (anvil.js), Anvil Secrets, Anvil Users, Anvil Email, Anvil Google service, Anvil HTTP, Anvil timezones (anvil.tz).

**Build and test tools (not shipped):** axe-core, Node.js, Headless Chrome (DevTools Protocol), PyYAML.

<!-- libraries:end -->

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
