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
    // round 2: a club room with a pitch, a note, a date and a filing quote; two practice trades; a layout of three screens
    const seen = (e) => e && e.offsetParent;
    const btn = (label, root) => $$((root || '') + ' button').find((b) => seen(b) && b.textContent.trim() === label);
    const field = (label, root) => $$((root || '') + ' input, ' + (root || '') + ' textarea').find((b) => seen(b) && b.getAttribute('aria-label') === label);
    const open = async (h, what) => { window.UI_READY = false; location.hash = h; await until(() => window.UI_READY && location.hash === h, what || h, 60000); };
    const run = async (text, h) => {
      const box = await until(() => $('.td-cmd input'), 'command line');
      type(box, text); if (h) window.UI_READY = false;
      btn('GO', '.td-cmd').click(); if (h) await until(() => window.UI_READY && location.hash.startsWith(h), text, 60000);
    };
    await open('#club');
    type(await until(() => field('Name of the room'), 'new room'), 'Northside Investment Club');
    type($$('.page-club input').filter((b) => seen(b) && b.getAttribute('aria-label') === 'Your name in the room').pop(), 'Sam R');
    btn('Open the room').click();
    await until(() => window.UI_READY && /people$/.test(location.hash) && seen($('.cb-room-grid')), 'room open', 60000);
    const room = location.hash.replace(/\/people$/, '');
    type(field('Symbols for the shared watchlist'), 'KO JPM ASML BTC-USD'); btn('Add', '.cb-aside').click();
    await until(() => $$('.cb-aside .qr').length === 4, 'room watchlist', 60000);
    $$('.cb-tabs button')[0].click(); await until(() => seen($('details.cb-form')), 'pitches tab'); $('details.cb-form').open = true;
    for (const [sym, day, why] of [['KO', '2025-03-12', 'Dull on purpose: sells everywhere, raises prices a little every year, pays us while we wait.'],
      ['ASML', '', 'The only maker of these machines. The orders in the last report cover more than a year.']]) {
      const had = $$('.cb-pitch').filter(seen).length;
      type(field('Symbol', 'details.cb-form'), sym); type(field('Reason', 'details.cb-form'), why); if (day) type($('details.cb-form input[type=date]'), day);
      btn('Log the pitch').click(); await until(() => $$('.cb-pitch').filter(seen).length === had + 1 && !field('Reason', 'details.cb-form').value, 'pitch ' + sym, 60000);
    }
    $$('.cb-tabs button')[1].click();
    const nf = '.cb-note-form'; await until(() => field('Note', nf), 'notes tab');
    type(field('Symbol', nf), 'JPM'); type(field('Note', nf), 'Ask Maya for the comparison of net interest income she made in October.'); btn('Save the note').click();
    await until(() => $$('.cb-main .cb-row').filter(seen).length === 1, 'room note', 60000);
    $$('.cb-tabs button')[3].click(); (await until(() => btn('Pin a quote'), 'filings tab')).click();
    const dq = '.name-prompt'; await until(() => field('Quote', dq), 'filing dialog');
    type(field('Symbol', dq), 'NVDA'); type(field('Which filing', dq), '10-K 2025');
    type(field('Link of the filing', dq), 'https://www.sec.gov/Archives/edgar/data/1045810/000104581025000023/nvda-20250126.htm');
    type(field('Quote', dq), 'Example of a pinned sentence, not a real quote from the filing.'); type(field('Section or page', dq), 'Item 1A, page 14'); btn('Pin it', dq).click();
    await until(() => !$(dq) && $$('.cb-main .anvil-role-cb-quote').length >= 1, 'quote pinned', 60000);
    await open('#earnings');
    for (const d of ['2026-11-18', '2027-02-24']) {
      btn('Add a date').click(); await until(() => field('Symbol', dq), 'date dialog');
      type(field('Symbol', dq), 'NVDA'); type($(dq + ' input[type=date]'), d); btn('Save date', dq).click(); await until(() => !$(dq), 'date saved', 60000); await sleep(600);
    }
    await open('#paper');
    for (const [s, n, why] of [['NVDA', '40', 'Orders for data centres keep growing faster than the price already expects.'],
      ['SPY', '30', 'A yardstick beside the single share, so I see whether picking helped.']]) {
      type(field('Symbol', '.page-paper'), s); btn('Look at the price').click();
      await until(() => field('Shares', '.page-paper') && $('.anvil-role-cb-price').textContent.includes(s + ','), 'price of ' + s, 60000);
      type(field('Shares', '.page-paper'), n); type(field('Your reason', '.page-paper'), why);
      $$('.page-paper button').find((b) => seen(b) && /with practice money at/.test(b.textContent)).click();
      await until(() => !field('Shares', '.page-paper'), 'practice trade ' + s, 60000);
    }
    await open('#chart/NVDA/6M'); await run('SAVE MORNING'); await until(() => document.body.innerText.includes('MORNING has 1 screen.'), 'saved 1 screen', 60000);
    await run('FX', '#markets/fx'); await run('SAVE MORNING'); await until(() => document.body.innerText.includes('MORNING has 2 screens.'), 'saved 2 screens', 60000);
    await run('JPM N', '#news/JPM'); await run('SAVE MORNING'); await until(() => document.body.innerText.includes('MORNING has 3 screens.'), 'saved 3 screens', 60000);
    await run('MORNING', '#layout/MORNING');
    await until(() => $$('.cb-pane').length === 3, 'layout of three', 60000);
    window.SEED = { home: '#markets', compare: '#chart/NVDA/1Y/AMD,INTC,SPY', room: room, roompeople: room + '/people', roomfilings: room + '/filings', roomnotes: room + '/notes' };
    return window.SEED;
  } catch (e) {
    return { error: String(e && e.message || e) };
  }
})();
