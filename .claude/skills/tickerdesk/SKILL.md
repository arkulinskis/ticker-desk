---
name: tickerdesk
description: Context, workflow and recipes for Ticker Desk (folder ticker-desk), the user's Anvil app built as native Anvil Forms (Python + HTML templates, a layout, custom components, RepeatingPanels). A free Bloomberg-style market terminal: a command line (NVDA, WEI, SPY BT, PORT) opens world markets, charts with studies, headlines, backtests and portfolio risk on Yahoo Finance data. Load this before any feature request, bug fix, restyle, content change or deploy for this app.
---

# Ticker Desk: working on the app

**What it is:** a market terminal in the browser for investors, students and curious people, open to visitors. Core loop: type a ticker or command in the header's command line -> the screen opens. Areas: world markets board (WEI), charts with studies (GP), headlines (N), backtests (BT), portfolio risk (PORT), holdings ledger (HOLD), market relief in 3D (MAP), watchlist with price levels and notes (W, members), club rooms (CLUB), practice trades (PAPER), results dates (EARN), saved layouts (LAY), command trainer (DRILL), find, commands. Built 2026-12-15 from a LinkedIn post (someone's Claude-built "Bloomberg terminal").

**Where it lives:**
- Folder `C:\Users\arkvi\Documents\CLAUDE\ticker-desk\` = the git clone of **github.com/arkulinskis/ticker-desk**, branch `master`.
  "git" layout: the folder *is* the Anvil app. Anvil pulls master; pushing is the deploy. Live: https://tickerdesk.arvioffice.com (Anvil editor https://anvil.works/build/apps/XSTEZX2HCZZ4UJJP).
- Made from `C:\Users\arkvi\Documents\CLAUDE\APP_MAKER\template-forms` (native Anvil Forms, Nov 2026). Anvil's own agent
  skills describe the same model: `client-forms`, `data-models`, `server-code`, `client-modules`, `anvil-yaml`
  (github.com/anvil-works/anvil-agent-references; see APP_MAKER/ANVIL_NOTES.md, "Native Anvil Forms").
- **README.md** lists every feature. Keep it up to date.

**What the user wants:** the "Amber desk" direction: a night desk by default (#0c0d0f, surface #15171b, ink #e9e6df), warm day desk (#f4f3ef), amber #ffa31a for function keys / primary / active, blue #4fa3ff accent, up #2fbf71 / down #ff5a52; Schibsted Grotesk (UI) + IBM Plex Mono (all numbers, symbols, keys); 2px corners, 1px hairlines, no shadows inside the app. Landing's authored moment = the live mini-terminal (HeroTerminal) typing NVDA <GO> and drawing the real 6-month chart. Claude assumes
details and builds; Claude deploys. Mobile-first: every page must fit 390 px. Light and dark.

## Workflow for any change

1. `git pull --ff-only` (Anvil commits "Edited ..." when the user changes something in the IDE; read those commits).
2. Edit: a page's template and Python side by side (`client_code/Pages/X/form_template.html` + `__init__.py`).
3. `python tools/check.py` (no -I) -> **ALL CHECKS PASSED**: Anvil's validator (`anvil validate`, type-checks every
   template and Python file against Anvil's API), JS syntax, asset hashes (`tools/assets.py`), server tests.
   Needs the Anvil CLI once: `npm install -g @anvil-works/anvil-cli`.
4. `python -I tools/ui_test.py` (Docker Desktop running) -> **ALL UI TESTS PASSED**: the folder runs as-is in the
   open-source Anvil App Server (container `tickerdesk-dev`) and headless Chrome walks tools/ui/flow.js, phone.js
   (true 390 px, no sideways scroll), admin.js and a11y.js (axe-core WCAG 2.2 AA on every page, light + dark, plus
   keyboard checks). Client edits show on reload; server edits need `--restart`. `--only a11y.js` runs one script.
   `--shots DIR` = screenshots of every page, desktop + phone, light + dark, guest + member: Read them.
5. Commit only your files as arkulinskis with the Co-Authored-By line; `git push origin master`.
   New tables/columns: tell the user to accept the **Schema Mismatch** alert ("The schema of the source code is correct").

## Architecture

```
anvil.yaml                 startup: module `startup`; db_schema; services; head_html (fonts, Prepsto, theme assets with ?v=)
client_code/
  startup.py               get_me, Privacy & Terms kit, router.start()
  session_guard.py         expired server session -> quiet reload at the same address (start() first in startup.py);
                           server_code/KeepAlive.py session_ping; test: python -I tools/session_test.py
  router.py                PAGES (who may open each page), NAV (main menu), _form (page -> Form), go/href/replace
  state.py                 me(), call() (expected {"ok": False} -> toast + None), toast(), store, set_attr, dates
  auth.py                  sign in / up / reset / Continue with Google / sign out
  legal.py                 Privacy & Terms (installed from APP_MAKER/legal-kit; don't edit here)
  Layouts/Shell            header + account menu + footer + phone tab bar; slot "content"; refresh(page)
  terminal.py              the command grammar: parse() -> (page, args), suggest(), UNIVERSE of ~90 symbols, history,
                           last symbol (browser storage)
  td.py                    thin wrapper over window.TD (td-engine.js): draw/destroy/ny_clock
  Layouts/Shell            header with the command line (+ suggestions, type-anywhere), nav, account menu, the
                           function-key strip + NY clock, footer (data delay + not-advice line), phone tab bar (everyone)
  Pages/                   Landing, Markets, Chart, News, Backtest, Risk, Holdings, Watch (members), Club, Paper, Earnings, Layout, Drill, Find, Help, Auth, Profile, Admin
  Components/              Chart (any TD chart: price, line, multi, spark, heat), Relief (3D treemap, td-relief.js), HeroTerminal
  drill.py, screens.py, learn.py   trainer logic; layout panes (address, pack/unpack); Master Investor lesson per page and command
  Items/                   QuoteRow, BoardGroup, SectorTile, NewsRow, StatRow, Suggestion, CompareRow, TradeRow, RunRow,
                           HoldingRow, PortfolioChip, RiskCard, RiskHolding, ScenarioRow, SearchRow, NavLink, FeedbackRow, UserRow
  Dialogs/                 NamePrompt (name for a saved portfolio), LevelDialog, ImportDialog (CSV) + the template's lifetime/plan dialogs
server_code/               Feed (Yahoo chart/spark/search + RSS, market_cache with TTLs, stale fallback), Quant (pure-Python
                           maths: indicators, backtest, risk), Clock (NYSE holidays, price age, day words), Money (pence,
                           currencies, rates), Ledger (holdings: FIFO, splits, dividends, currency, CSV), Markets (public terminal callables), Club (rooms), Paper, Dates (results), Filings, ScreenSets
                           (layouts), Since (what a price did since a day, against SPY), Desk (watchlist,
                           portfolios, saved backtests), common.py (C.*), Accounts, Admin, DemoData (model portfolios), Feedback, SchemaCheck
theme/assets/td-engine.js  the SVG chart engine (TD.draw(el, kind, dataJson, opts, extraJson)); redraws on resize + theme
theme/assets/td-relief.js  the 3D market relief on the New Dawn kit (nd-stage.js + nd-three.min.js, loaded only when seen)
theme/assets/td-snap.js    the picture for a slide (window.TDS: draw, save, copy)
theme/assets/              app.css (tokens + pages + the role layer), icons.css (generated), app-kit.js, theme.css
                           (loading spinner), icon.svg + PNGs (tools/make_icons.py)
tools/                     check.py, assets.py, build_icons.py, make_icons.py, ui_test.py + ui/, live/drive.mjs, testing/
```

## How things are done here

- **Page** = `client_code/Pages/X/` with `<anvil-form layout="Ticker_Desk.Layouts.Shell"><anvil-block slot="content">`
  and `class X(XTemplate)` taking `args=()` (the URL parts after `#x/`). Register it in router.py: `PAGES`, `_form`,
  and `NAV` if it belongs in the menu (max 4). Add its address to tools/ui/phone.js and its journey to flow.js.
- **The layout is reused between pages** (open_form keeps the Shell when the layout matches): anything in the Shell
  that depends on the user or the page goes in `Shell.refresh(page)`.
- **Navigation** = plain `<a href="#page">`; in code `router.go("page", arg)`; build links with `router.href`.
- **Static copy** = plain HTML in the template. **Text that changes** = a `Label` (role for the look).
- **Actions** = Anvil `Button` + `@handle("name", "click")`, roles `["btn", "btn-primary", "ic-plus"]`. Button roles
  are aliases of `.ui-btn` in app.css: `btn-primary`, `btn-ghost`, `btn-danger` + `btn-solid`, `btn-sm`, `btn-lg`,
  `btn-icon`, `btn-block`. Icons: role `ic-<name>` on Buttons/Links, `<i class="ic ic-<name>">` in HTML
  (names in app-kit.js `UI.ICONS`; add one there and run tools/build_icons.py).
- **Inputs** = TextBox / TextArea / DropDown / CheckBox (styled by app.css through `.ui input`, `.ui textarea`).
  Read `.text` / `.selected_value` / `.checked`; `pressed_enter` for Enter.
- **Plain HTML that changes** = `anvil:name="x"`, then `self.x.visible`, `self.x.classes["on"] = ...`,
  `self.x.style[...]`; attributes with `state.set_attr(self.x, "href", ...)`. Native clicks:
  `anvil:on-dom:click="self.x_click"` + `def x_click(self, event)`.
- **Lists** = `RepeatingPanel` + an `Items/` Form; never build repeated HTML strings. Bind fields in the item template
  (`bind:text="self.item['title']"`). Grid/flex CSS goes on the panel's items container: `.anvil-role-<role> > div`.
  Item -> page: `self.parent.raise_event("x-something", ...)` + `panel.add_event_handler("x-something", ...)`.
  Role `contents` lets a panel's items join the surrounding grid.
- **Dialogs** = a Form in `Dialogs/`, `alert(Form(...), buttons=[], role="app-dialog")`; it closes itself with
  `self.raise_event("x-close-alert", value=...)`. Yes/no: `confirm(text, title=..., buttons=[("Cancel", False), ("Delete", True)])`.
- **Toasts** = `state.toast(msg, "ok" | "error")` (Anvil Notification with roles).
- **Server calls** = `state.call("fn", ...)` for normal flows (expected `{"ok": False, "error"}` -> toast, returns None);
  a page that shows a friendly state instead (not found, private) calls `anvil.server.call` and checks `ok` itself.
  Server functions: `@anvil.server.callable(require_user=True)`, `C.require_user()` / `C.require_admin()`, ownership
  checks, return plain dicts (`C.ok(...)` / `C.fail("...")`), never other people's emails. Tables are `client: none`.
- **JavaScript** only for engines Python is too slow for (canvas, SVG drawing, WebGL, audio, maps, PDF): put it in
  `theme/assets/<name>.js`, load it in head_html (then `python tools/assets.py`), wrap it in one Python module
  (`from anvil.js import window`) and/or a `Components/` custom component. Little Hero Books is the worked example.

- **Accessibility (WCAG 2.2 AA, the legal bar; 2026-11-04)**: tools/ui/a11y.js runs axe-core on every page (light +
  dark, guest + member) and fails on serious problems; add new pages to its PUBLIC/MEMBER lists. The rules:
  - Text colours reach 4.5:1 on every surface: check new tokens (`--c-faint`, `--c-accent` used as text, status
    colours on their `-soft` fills). Text on good/bad/warn fills is `var(--c-on-status)` (white light, ink dark).
  - Every field has a name: wrap it in `<label class="ui-field"><span>Caption</span>...</label>`, or
    `state.set_control_attr(box, "aria-label", "...")` when the caption isn't a label (set it AFTER `.items` on a
    DropDown: Anvil rebuilds the select). Name/email/phone/password get `autocomplete` (set_control_attr).
  - The page's title Label is a heading: `state.heading(label, 1)` (one per page; Labels render as divs).
  - Toggle buttons say they're on: `.ui-seg` buttons get aria-pressed from the "on" class automatically (app-kit.js);
    elsewhere `state.set_control_attr(btn, "aria-pressed", ...)`. Never `role="tablist"` without real tabs.
  - Messages that appear are read out: roles msg-error/msg-note get role alert/status automatically; other changing
    Labels: `state.live(label)`. Hidden text just for screen readers: Label role `sr`.
  - When a click redraws a RepeatingPanel, keep the keyboard's place: give the item's button a `data-key` and call
    `state.refocus(panel, key)` after the event (PlanPlate's Items/Chip). Buttons have no `.focus()`: `state.focus(btn)`.
  - Images: content images get real alt text (photos: their caption); decorative ones `alt=""`; a Button icon image
    is set to alt="" automatically. Hidden anti-spam fields: `tabindex=-1`, `autocomplete=off`.

- **Design kit (2026-11-05)**: `APP_MAKER/design/README.md` is the bar for every visual change (craft floor, the
  "AI-made" tells, motion rules, worst-case data). app.css carries its CSS between `design-kit:start/end` (easing and
  duration tokens, browser surfaces, text wrapping, press feedback, gentle reduced motion): every transition uses
  `--ease-*` / `--dur-*`, no `ease-in`, no `transition: all`, no eyebrow labels, no gradient text. Checks:
  `python -I APP_MAKER/tools/design_check.py tickerdesk` (source; check.py prints its summary) and tools/ui/design.js
  (rendered, desktop + phone, inside ui_test.py; add new pages to its PUBLIC/MEMBER). Deliberate exceptions:
  `design-ok: <rule>` comment on the line.

## Recipes

- **New table or column:** `db_schema` in anvil.yaml (same shape as the existing tables, `client: none`), then add it
  to server tests. Deploy, then the Schema Mismatch step. Personal data -> the legal kit (below).
- **New server function:** in a server module + tests in tools/testing/test_server.py (happy path, bad input,
  someone not allowed; public ones in `PUBLIC`).
- **Demo content:** DemoData.py (`is_demo=True`, `DEMO_TABLES`, children first).
- **Restyle:** tokens at the top of app.css (light and dark blocks), fonts in head_html, the spinner in theme.css
  (`python -I APP_MAKER/tools/loaders.py apply tickerdesk <preset>`), `LEGAL_THEME` in startup.py.
- **Icon:** edit theme/assets/icon.svg, `python -I tools/make_icons.py`, then `python tools/assets.py`.

## App recipes

- **New command:** terminal.py (`SECTIONS`/`PAGES`/`FUNCS`/`COMMANDS`), then the Help page table and flow.js.
- **New instrument on the board:** Markets.BOARD (symbol + short name). Yahoo's spark endpoint takes at most 20
  symbols per call; Feed.spark batches them.
- **New backtest rule:** Quant.STRATEGIES (+ `signals()`), mirror its labels/defaults in Pages/Backtest STRATEGIES,
  add tests. Rules trade at the close the day after the signal; costs in bps on every change of position.
- **New chart kind:** a `drawX(st)` in td-engine.js registered in `render()`, then use Components.Chart with `kind`.
  Big series travel as JSON strings (`series_json`, `curve_json`) so Skulpt never walks them; line charts pick curves
  with `options={"from": [[key, name, role], ...], "mode": "dd"}`.
- **Feed trouble:** Feed.FeedDown -> callables answer `C.fail(FEED_DOWN)` unless a cached copy exists (then `stale`).
  Admin -> Clear market cache drops every cached answer.

- **Price source and delay:** Clock.delay / Clock.stamp turn what Yahoo states per exchange into words ("Yahoo, 15 min delay", "Yahoo, delay
  unknown"). Never print a price without that label; client: `td.price_options`.
- **Club rooms:** every callable in Club.py goes through one membership check that answers the same sentence for "not a member" and "no such room".
  Notes carry a version number: saving over a newer version keeps both. A room always keeps at least one lead.
- **Practice trades:** when the feed has a newer price than the member was shown, or only an old copy, nothing is traded and the new price is shown first.
- **Lessons:** learn.py holds the lesson addresses of Master Investor. Test an address before adding it.
- **Layout links** (`screens.pack`) carry only public screens and symbols. Never add holdings, amounts or notes.
- **Holdings maths:** Ledger.report(). Yahoo closes are split-adjusted, so typed shares are multiplied by later splits and
  typed prices divided. Money paid is converted once, at the rate of its day; the value uses the latest rate; the
  difference is the currency line. Value - paid + dividends must equal the three parts (tested).
- **Relief:** `Markets.relief([(quote row, spark, size)], note)` gives the JSON; put `Ticker_Desk.Components.Relief` on a page and
  set `.json`. Always keep the same numbers as text beside it.
- **Free app:** no price, no locked feature (the licence for reselling Yahoo data is unclear). No buy or sell advice.

## Gotchas

- Two visitors at once can create the same row twice, and `table.get()` then fails for ever. Read cache and settings with
  `Feed._row` / `C._setting` (they heal duplicates) and load seed data in a transaction (DemoData._load_once).
- Say `Clock.day_words(...)`, never a hard "today": on a holiday the newest prices are from another day.
- Anvil Labels: text sits in `.anvil-label-text` with 7px padding (removed inside `.td-wrap`) and `.anvil-align-left` beats a
  role's `text-align`; the number roles use `!important`.
- Headless Chrome pages have no document focus, so `el.focus()` fires no focus event: dispatch it in tests.

- Yahoo's keyless endpoints (query1.finance.yahoo.com /v8/finance/chart, /v7/finance/spark, /v1/finance/search) need a
  browser-like User-Agent; spark refuses more than 20 symbols (400). SEC EDGAR and Stooq refuse plain server requests.
- `UI.store.get` returns JS proxies: use `state.load_json`/`save_json` for real lists and dicts.
- Pages wait for the server inside `__init__`, so a slow page can finish after a newer one: router.show() counts turns and drops the late one.
- Pages with timers (Markets refreshes every minute) define `leave()`; router.show() calls it on the old page.
- Theme default is the night desk (`UI.theme()` defaults to 'dark' in app-kit.js); Day/Auto in the account menu.

- The local App Server (1.18) lags hosted Anvil: no `HtmlComponent.attrs` (use state.set_attr), `Notification(role=)`
  raises (state.toast falls back), notifications are `.anvil-alert[data-notify]`, components are wrapped in
  `<anvil-dropzone>` (app.css: `display: contents`). app.css styles both. Test on hosted Anvil too for big changes.
- Anvil's alert() without `large=True` is a 300 px modal: our role `app-dialog` widens it.
- Headless Chrome: Anvil's service worker breaks reused profiles (drive.mjs bypasses it); phone width needs device
  emulation (`MOBILE=390,844`), windows can't go below ~500 px.
- `require_secure_passwords` rejects leaked passwords: tests use random ones.
- Heredocs in the Bash tool mangle quotes: write files with the Write tool.
- A script's `el.focus()` doesn't always match `:focus-visible`, so tests check focus rings through the CSS rules,
  not computed styles. Never put `outline: none` on `input:focus` without `:not([type=checkbox]):not([type=radio])`.
- Never write Anvil's theme-colour token pattern (percent, `color:`, name, percent) in theme.css.

## Privacy & Terms (legal kit)

From `C:/Users/arkvi/Documents/CLAUDE/APP_MAKER/legal-kit`: change `apps/tickerdesk.json`, then there
`python -I build.py tickerdesk && python -I install.py tickerdesk` (writes theme/assets/legal-kit.js,
client_code/legal.py, server_code/legal_server.py and the head_html tag), then `python tools/assets.py` and deploy.
Sign-up keeps the tick box (`legal.consent_field()` in Pages/Auth). Feedback = Prepsto only ("Submit feedback").
- Client and server modules share ONE Python package: a server module can't have the same name as a client
  package or module (server `Items.py` + client `Items/` = "Cannot resolve imported module"). The template's example
  server module is `ExampleItems.py` for that reason.
