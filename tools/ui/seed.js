/* For screenshots of member pages: sign up a fresh account and add one item. Resolves to window.SEED.
   Extend it so every member page has something to show (the app's own main objects). */
(async function () {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 30000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  function type(input, value) {
    input.focus(); input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
  }
  try {
    if (location.hash !== '#auth/signup') window.UI_READY = false;
    location.hash = '#auth/signup';
    await until(() => window.UI_READY && $$('.au-card input').length >= 3, 'sign-up');
    const inputs = $$('.au-card input[type=text], .au-card input[type=email], .au-card input[type=password]');
    type(inputs[0], 'Sam Rivera'); type(inputs[1], 'shots' + Date.now() + '@example.com'); type(inputs[2], 'Hb-' + Math.random().toString(36).slice(2) + '-Kq7');
    const tick = $('.au-card input[type=checkbox]'); if (tick && !tick.checked) tick.click();
    $$('.anvil-role-btn-block button').find((b) => /Create account/.test(b.textContent)).click();
    await until(() => location.hash === '#markets' && window.UI_READY, 'markets', 60000);
    // watchlist with the five starters + a saved backtest + a saved portfolio with a very long name
    window.UI_READY = false; location.hash = '#watch';
    await until(() => window.UI_READY && location.hash === '#watch' && $('.page-watch'), 'watch', 60000);
    const starters = await until(() => $$('.page-watch .td-empty button').find((b) => b.offsetParent), 'starters button', 30000);
    starters.click();
    await until(() => $$('.page-watch .qr').length >= 5, 'starters added', 60000);
    window.UI_READY = false; location.hash = '#backtest/NVDA';
    await until(() => window.UI_READY && $$('.cmp').length >= 8, 'backtest', 60000);
    $$('.bt-results .anvil-role-ic-star button').find((b) => /Save run/.test(b.textContent)).click();
    await until(() => $$('.rr').length >= 1, 'run saved', 30000);
    window.UI_READY = false; location.hash = '#risk';
    await until(() => window.UI_READY && $$('.anvil-role-pc-pick button').length >= 3, 'risk', 60000);
    $$('.rk-form .anvil-role-ic-star button').find((b) => /Save portfolio/.test(b.textContent)).click();
    const box = await until(() => $('.name-prompt input'), 'name dialog');
    type(box, 'Retirement core, rebalanced every January (very long name to test wrapping)');
    $$('.name-prompt .anvil-role-btn-primary button')[0].click();
    await until(() => !$('.name-prompt') && $$('.anvil-role-pc-del button').some((b) => b.offsetParent), 'portfolio saved', 30000);
    // the holdings ledger: a CSV through the import dialog (one trade before a split, one in pence)
    window.UI_READY = false; location.hash = '#holdings';
    await until(() => window.UI_READY && $$('.hl').length >= 3, 'holdings example', 60000);
    $$('.anvil-role-ic-inbox button')[0].click();
    const csv = await until(() => $('.imp textarea'), 'import dialog');
    type(csv, 'date,side,symbol,shares,price,fee\n2023-05-15,buy,NVDA,4,289.5,1\n2024-02-20,buy,SHEL.L,200,2520,5\n2024-06-03,buy,SPY,12,,0\n2025-03-12,buy,ASML,3,,2\n2025-11-05,sell,NVDA,10,,1\n2025-01-15,buy,BTC-USD,0.05,,3');
    const press = (label) => $$('.imp button').find((b) => b.offsetParent && b.textContent.trim() === label);
    press('Read the trades').click();
    (await until(() => press('Add them'), 'trades read', 30000)).click();
    await until(() => !$('.imp') && $$('.tl').length === 6 && $$('a.hl').length >= 4, 'ledger saved', 60000);
    window.UI_READY = false; location.hash = '#chart/NVDA';
    await until(() => window.UI_READY && $('.anvil-role-nt-box'), 'chart', 60000);
    type($('.anvil-role-nt-box'), 'Data centre orders are the whole story. Look again if growth drops under 30%.');
    $$('#ch-notes button').find((b) => /Save with/.test(b.textContent)).click();
    await until(() => $$('.nt').length === 1, 'note saved', 30000);
    window.SEED = { home: '#markets', compare: '#chart/NVDA/1Y/AMD,INTC,SPY' };
    return window.SEED;
  } catch (e) {
    return { error: String(e && e.message || e) };
  }
})();
