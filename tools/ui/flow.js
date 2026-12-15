/* The main user journey, run inside the real app (Anvil App Server) by tools/ui_test.py through tools/live/drive.mjs.
   Resolves to {ok, log}. Keep log lines ASCII (the Windows console). ADD THE APP'S OWN JOURNEYS HERE as you build
   features: every page reached, every main button pressed, the result checked on screen. */
(async function () {
  const log = [], t0 = Date.now();
  const say = (m) => log.push(((Date.now() - t0) / 1000).toFixed(1) + 's ' + m);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 20000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const byText = (sel, text) => $$(sel).find((e) => e.textContent.trim().replace(/\s+/g, ' ') === text);
  async function click(sel, text) {
    const el = await until(() => (text ? byText(sel, text) : $(sel)), sel + (text ? ' "' + text + '"' : ''));
    el.scrollIntoView({ block: 'center' });
    el.click();
    return el;
  }
  function type(input, value) {
    input.focus();
    input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  async function page(hash, ready, what) {
    if (location.hash !== hash) window.UI_READY = false;  // the old page stays until the router runs
    location.hash = hash;
    await until(() => window.UI_READY && location.hash === hash && ready(), what || hash, 30000);
    await sleep(300);
  }
  const ok = (cond, msg) => { if (!cond) throw new Error('FAILED: ' + msg); say('ok   ' + msg); };

  try {
    // ---- landing (visitors)
    await page('#landing', () => $('.lp-hero'), 'landing');
    ok($('.lp-hero a[href="#auth/signup"]'), 'landing: hero with a sign-up link');
    ok($('.ui-header .ui-btn.primary'), 'landing: Get started in the header');
    await until(() => $('.hx .hx-chart svg'), 'hero mini-terminal', 20000);
    ok(true, 'landing: the mini-terminal is on the page');

    // ---- the world board, open to visitors
    await page('#markets', () => $$('.mk-group').length >= 5 && $$('.mk-group .qr-link').length >= 20, 'markets board');
    ok(/\d/.test($('.mk-group .anvil-role-qr-last').textContent), 'markets: the board shows prices');
    ok($$('.st').length >= 9, 'markets: sector heat map');
    ok($('.mk-group .qr-spark svg'), 'markets: sparklines drawn');

    // ---- the command line: NVDA <GO> opens the chart
    const cmd = $('input.anvil-role-td-cmd-input') || $('.anvil-role-td-cmd-input input');
    type(cmd, 'nvda');
    await until(() => $$('.sg').length, 'suggestions under the command line');
    ok(/NVDA/.test($('.td-suggest').textContent), 'command line: suggestions while typing');
    window.UI_READY = false;
    await click('.anvil-role-td-go button');
    await until(() => location.hash === '#chart/NVDA' && window.UI_READY && $('.ch-main .td-chart svg'), 'chart opened', 30000);
    ok(/\d/.test($('.anvil-role-ch-last').textContent), 'command line: NVDA + GO opens its chart with the last price');
    await until(() => $$('.kv').length >= 5, 'key numbers', 30000);
    ok(true, 'chart: key numbers in the side panel');

    // ---- studies and ranges
    const rsi = byText('.td-toggle', 'RSI');
    const wasOn = rsi.classList.contains('on');
    rsi.click();
    await until(() => byText('.td-toggle', 'RSI').classList.contains('on') !== wasOn, 'RSI toggled');
    ok(true, 'chart: a study toggles on and off');
    if (!wasOn) byText('.td-toggle', 'RSI').click();
    window.UI_READY = false;
    await click('.ch-ranges button', '5Y');
    await until(() => location.hash === '#chart/NVDA/5Y' && window.UI_READY && $('.ch-main .td-chart svg'), '5Y range', 30000);
    ok(true, 'chart: the 5Y range reloads the chart');

    // ---- compare two symbols from the command line
    const cmd2 = $('input.anvil-role-td-cmd-input') || $('.anvil-role-td-cmd-input input');
    type(cmd2, 'AAPL VS MSFT');
    window.UI_READY = false;
    await click('.anvil-role-td-go button');
    await until(() => location.hash === '#chart/AAPL/1Y/MSFT' && window.UI_READY && $('.ch-main .td-chart svg'), 'comparison', 30000);
    ok(/MSFT/.test($('.anvil-role-ch-period').textContent), 'command line: AAPL VS MSFT compares two symbols');

    // ---- an unknown symbol gets a friendly page
    await page('#chart/ZZZZQX', () => $('.ch-missing') && $('.ch-missing').offsetParent, 'missing symbol');
    ok(true, 'chart: an unknown symbol explains itself and offers a search');

    // ---- headlines, search, help
    await page('#news/AAPL', () => $$('.page-news .nw').length || ($('.page-news .anvil-role-td-hint') && $('.page-news .anvil-role-td-hint').offsetParent), 'news');
    ok($$('.page-news .nw').length > 0, 'news: headlines for AAPL');
    await page('#find/costco', () => $$('.fr').length || /Nothing/.test(document.body.textContent), 'search');
    ok($$('.fr').some((r) => /COST/.test(r.textContent)), 'find: searching "costco" finds COST');
    await page('#help', () => $('.hp-table'));
    ok($$('.hp-table tbody tr').length >= 10, 'help: the command list');

    // ---- a backtest, as a visitor
    await page('#backtest/SPY', () => $$('.cmp').length >= 8 || $('.anvil-notification, [data-notify]'), 'backtest');
    await until(() => $$('.bt-results .td-chart svg').length >= 2, 'backtest charts', 20000);
    ok(/SPY/.test($('.anvil-role-bt-title').textContent), 'backtest: SPY runs on arrival with a comparison table and charts');
    const drop = $('.bt-form select');
    drop.value = Array.from(drop.options).find((o) => /RSI/.test(o.textContent)).value;
    drop.dispatchEvent(new Event('change', { bubbles: true }));
    await until(() => /RSI/.test($('.bt-form').textContent), 'RSI labels');
    await click('.bt-form .anvil-role-btn-primary button');
    await until(() => /RSI mean reversion/.test($('.anvil-role-bt-title').textContent), 'RSI run', 30000);
    ok(true, 'backtest: switching the rule and running again');

    // ---- portfolio risk from a model
    await page('#risk', () => $$('.anvil-role-pc-pick button').length >= 3, 'risk page with models');
    await click('.anvil-role-pc-pick button', 'Classic 60/40');
    await until(() => $$('.rc').length >= 9 && $$('.rk-results .td-chart svg').length >= 3, 'risk results', 40000);
    ok(/\$/.test($$('.rc')[6].textContent), 'risk: a model portfolio gives VaR in dollars, charts and a heat map');
    ok($$('.rh').length >= 3, 'risk: where the risk comes from, per holding');

    // ---- members-only page sends visitors to sign in, then back
    await page('#profile', () => true);
    await until(() => window.UI_READY && $$('.au-card input').length >= 2, 'redirected to sign in');
    ok(true, 'a members-only page asks visitors to sign in');

    // ---- sign up
    await click('.au-card .ui-seg button', 'Create account');
    await until(() => $$('.au-card input[type=password]').length && $$('.au-card input').filter((i) => i.offsetParent).length >= 3, 'sign-up form');
    const inputs = $$('.au-card input[type=text], .au-card input[type=email], .au-card input[type=password]').filter((i) => i.offsetParent);
    type(inputs[0], 'Flow Tester'); type(inputs[1], 'flow' + Date.now() + '@example.com'); type(inputs[2], 'Hb-' + Math.random().toString(36).slice(2) + '-Kq7');
    const tick = $('.au-card input[type=checkbox]');
    if (tick && !tick.checked) tick.click();
    await click('.anvil-role-btn-block button', 'Create account');
    await until(() => location.hash === '#profile' && window.UI_READY && $('.pf-grid'), 'back on the page they wanted', 40000);
    ok(true, 'sign-up: signed in and sent on to the page they asked for');
    ok($('.anvil-role-avatar button') && /FT/.test($('.anvil-role-avatar button').textContent), 'header: account button with initials');

    // ---- watchlist: add two, remove one
    await page('#watch', () => $('.page-watch .td-empty') && $('.page-watch .td-empty').offsetParent, 'empty watchlist');
    type($('.page-watch input'), 'aapl msft');
    await click('.page-watch .anvil-role-btn-primary button');
    await until(() => $$('.page-watch .qr').length === 2, 'two on the watchlist', 30000);
    ok(true, 'watchlist: adding two symbols at once');
    $$('.page-watch .qr')[0].querySelector('.anvil-role-ic-x button').click();
    await until(() => $$('.page-watch .qr').length === 1, 'one removed', 30000);
    ok(true, 'watchlist: Remove takes a symbol off');
    const cmd3 = $('input.anvil-role-td-cmd-input') || $('.anvil-role-td-cmd-input input');
    type(cmd3, 'NVDA W');
    await click('.anvil-role-td-go button');
    await sleep(2500);
    await page('#watch', () => $$('.page-watch .qr').length === 2, 'NVDA W added it');
    ok(/NVDA/.test($('.page-watch').textContent), 'command line: NVDA W adds to the watchlist');

    // ---- save a backtest run
    await page('#backtest/SPY', () => $$('.cmp').length >= 8, 'backtest for saving');
    await click('.bt-results .anvil-role-ic-star button', 'Save run');
    await until(() => $$('.rr').length === 1, 'saved run listed', 20000);
    ok(true, 'backtest: Save run lists it under your saved runs');

    // ---- save a portfolio through the name dialog
    await page('#risk', () => $$('.anvil-role-pc-pick button').length >= 3, 'risk for saving');
    await click('.rk-form .anvil-role-ic-star button', 'Save portfolio');
    const nameBox = await until(() => $('.name-prompt input'), 'name dialog');
    type(nameBox, 'My test mix');
    await click('.name-prompt .anvil-role-btn-primary button', 'Save');
    await until(() => byText('.anvil-role-pc-pick button', 'My test mix'), 'saved portfolio chip', 20000);
    ok(true, 'risk: Save portfolio asks for a name and lists it under your portfolios');

    // ---- profile: change the name
    await page('#profile', () => $('.pf-grid'), 'profile');
    type($('.pf-grid input'), 'Flow Tester Two');
    await click('.pf-grid .anvil-role-btn-primary button', 'Save');
    await until(() => /Flow Tester Two/.test($('.pf-head').textContent), 'name saved');
    ok(true, 'profile: name saved');

    // ---- light / dark switch in the account menu
    await click('.anvil-role-avatar button');
    await click('.ui-menu .ui-seg button', 'Day');
    ok(!document.documentElement.classList.contains('ui-dark'), 'menu: Day switches to the light desk');
    await click('.ui-menu .ui-seg button', 'Night');
    ok(document.documentElement.classList.contains('ui-dark'), 'menu: Night switches back');

    // ---- sign out
    await click('.ui-menu button', 'Sign out');
    await until(() => location.hash === '#landing' && window.UI_READY && $('.ui-header .ui-btn.primary'), 'signed out');
    ok(true, 'sign out: back to the landing page as a visitor');

    say('PASSED');
    return { ok: true, log: log };
  } catch (e) {
    say(String(e && e.message || e));
    return { ok: false, log: log };
  }
})();
