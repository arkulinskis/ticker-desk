/* Ticker Desk drawing engine: SVG charts the Python side can't draw quickly.
   Python components call TD.draw(el, kind, dataJson, optsJson) and TD.destroy(el). Kinds:
     price  candles or a line, volume, SMA 20/50/200, Bollinger bands, RSI pane, compare line, crosshair readout
     line   one or more curves over dates (equity "growth of 1", drawdowns, or mode 'money' = amounts), hover readout
     multi  two to six symbols as % change from one shared start, names at the line ends, hover readout
     spark  a tiny intraday line with the previous close dashed
     heat   a correlation matrix
     hero   the landing page's live mini-terminal (typing + the chart drawing itself)
   Colours come from the page's CSS variables, so light / dark switches redraw by themselves. */
(function () {
  'use strict';
  var TD = window.TD = window.TD || {};
  var NS = 'http://www.w3.org/2000/svg';
  var mounted = new Set();
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

  function S(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function T(parent, x, y, text, attrs) {
    var a = attrs || {}; a.x = x; a.y = y;
    var e = S('text', a, parent); e.textContent = text; return e;
  }
  function col(el, name, fallback) {
    var v = getComputedStyle(el).getPropertyValue(name).trim();
    return v || fallback;
  }
  function palette(el) {
    return { up: col(el, '--c-up', '#2fbf71'), down: col(el, '--c-down', '#ff5a52'), brand: col(el, '--c-brand', '#ffa31a'),
      accent: col(el, '--c-accent', '#4fa3ff'), ink: col(el, '--c-ink', '#e9e6df'), muted: col(el, '--c-muted', '#9a978f'),
      line: col(el, '--c-line', '#2a2d33'), surface: col(el, '--c-surface', '#15171b'), warn: col(el, '--c-warn', '#f0b34f'),
      mono: col(el, '--font-mono', 'monospace') };
  }
  function fmt(x, places) {
    if (x === null || x === undefined || isNaN(x)) return '–';
    return x.toLocaleString('en-US', { minimumFractionDigits: places, maximumFractionDigits: places });
  }
  function pct(x, places) {
    if (x === null || x === undefined || isNaN(x)) return '–';
    return (x >= 0 ? '+' : '') + (x * 100).toFixed(places === undefined ? 2 : places) + '%';
  }
  function big(x) {
    var a = Math.abs(x);
    if (a >= 1e9) return (x / 1e9).toFixed(2) + 'B';
    if (a >= 1e6) return (x / 1e6).toFixed(2) + 'M';
    if (a >= 1e3) return (x / 1e3).toFixed(1) + 'K';
    return String(x);
  }
  function niceTicks(lo, hi, count) {
    if (!(hi > lo)) { hi = lo + 1; lo = lo - 1; }
    var span = hi - lo, step = Math.pow(10, Math.floor(Math.log10(span / count)));
    var err = span / count / step;
    if (err >= 7.5) step *= 10; else if (err >= 3.5) step *= 5; else if (err >= 1.5) step *= 2;
    var out = [], v = Math.ceil(lo / step) * step;
    for (; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
    return { ticks: out, step: step };
  }
  function sma(xs, n) {
    var out = new Array(xs.length).fill(null), s = 0;
    for (var i = 0; i < xs.length; i++) {
      s += xs[i]; if (i >= n) s -= xs[i - n];
      if (i >= n - 1) out[i] = s / n;
    }
    return out;
  }
  function bands(xs, n, k) {
    var mid = sma(xs, n), up = new Array(xs.length).fill(null), lo = new Array(xs.length).fill(null);
    for (var i = n - 1; i < xs.length; i++) {
      var m = mid[i], v = 0;
      for (var j = i - n + 1; j <= i; j++) v += (xs[j] - m) * (xs[j] - m);
      var sd = Math.sqrt(v / n); up[i] = m + k * sd; lo[i] = m - k * sd;
    }
    return { mid: mid, up: up, lo: lo };
  }
  function rsi(xs, n) {
    var out = new Array(xs.length).fill(null);
    if (xs.length <= n) return out;
    var g = 0, l = 0;
    for (var i = 1; i <= n; i++) { var ch = xs[i] - xs[i - 1]; g += Math.max(ch, 0); l += Math.max(-ch, 0); }
    var ag = g / n, al = l / n;
    out[n] = al === 0 ? 100 : 100 - 100 / (1 + ag / al);
    for (i = n + 1; i < xs.length; i++) {
      ch = xs[i] - xs[i - 1];
      ag = (ag * (n - 1) + Math.max(ch, 0)) / n; al = (al * (n - 1) + Math.max(-ch, 0)) / n;
      out[i] = al === 0 ? 100 : 100 - 100 / (1 + ag / al);
    }
    return out;
  }
  function pathOf(xs, ys, skipNull) {
    var d = '', pen = false;
    for (var i = 0; i < xs.length; i++) {
      if (ys[i] === null || ys[i] === undefined || isNaN(ys[i])) { pen = false; continue; }
      d += (pen ? 'L' : 'M') + xs[i].toFixed(1) + ' ' + ys[i].toFixed(1);
      pen = true;
    }
    return d;
  }
  function localDate(t, off) { return new Date((t + (off || 0)) * 1000); }
  function timeLabel(t, off, mode) {
    var d = localDate(t, off);
    var hh = String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes()).padStart(2, '0');
    if (mode === '1D') return hh;
    if (mode === '5D') return DAYS[d.getUTCDay()] + ' ' + hh;
    if (mode === '1M') return MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate();
    if (mode === '5Y' || mode === 'MAX') return MONTHS[d.getUTCMonth()] + ' ' + d.getUTCFullYear();
    return MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate() + (mode === '1Y' ? ' ' + String(d.getUTCFullYear()).slice(2) : '');
  }
  function fullTime(t, off, intraday) {
    var d = localDate(t, off);
    var s = DAYS[d.getUTCDay()] + ' ' + d.getUTCDate() + ' ' + MONTHS[d.getUTCMonth()] + ' ' + d.getUTCFullYear();
    if (intraday) s += ' ' + String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes()).padStart(2, '0');
    return s;
  }
  function isoLabel(iso, long) {
    var y = iso.slice(0, 4), m = MONTHS[+iso.slice(5, 7) - 1], d = +iso.slice(8, 10);
    return long ? d + ' ' + m + ' ' + y : m + ' ' + y;
  }

  /* ------------------------------------------------------------------------------------------ mounting */
  TD.draw = function (el, kind, dataJson, optsJson, extraJson) {
    var st = el.__td || (el.__td = { el: el });
    st.kind = kind;
    st.extra = extraJson ? JSON.parse(extraJson) : null;
    st.data = typeof dataJson === 'string' ? JSON.parse(dataJson || 'null') : dataJson;
    st.opts = typeof optsJson === 'string' ? JSON.parse(optsJson || '{}') : (optsJson || {});
    if (!st.ro && window.ResizeObserver) {
      st.w = 0;
      st.ro = new ResizeObserver(function () {
        var w = Math.round(el.clientWidth);
        if (w && w !== st.w) { st.w = w; render(st); }
      });
      st.ro.observe(el);
    }
    mounted.add(st);
    render(st);
  };
  TD.destroy = function (el) {
    var st = el.__td;
    if (!st) return;
    if (st.ro) st.ro.disconnect();
    if (st.timer) clearTimeout(st.timer);
    mounted.delete(st);
    el.__td = null;
    el.textContent = '';
  };
  function render(st) {
    if (!st.el.isConnected && st.el.clientWidth === 0) { st.pending = true; }
    var fn = { price: drawPrice, line: drawLine, multi: drawMulti, spark: drawSpark, heat: drawHeat, hero: drawHero }[st.kind];
    if (!fn || st.data === null || st.data === undefined) { st.el.textContent = ''; return; }
    try { fn(st); } catch (e) { console.error('TD.' + st.kind, e); }
  }
  // light / dark switches: redraw everything that is on screen with the new colours
  function redrawAll() { mounted.forEach(function (st) { if (st.el.isConnected) render(st); else mounted.delete(st); }); }
  new MutationObserver(function () { setTimeout(redrawAll, 30); })
    .observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'data-theme'] });
  if (window.matchMedia) {
    var mq = window.matchMedia('(prefers-color-scheme: dark)');
    if (mq.addEventListener) mq.addEventListener('change', function () { setTimeout(redrawAll, 30); });
  }

  function svgFor(st, w, h, label) {
    st.el.textContent = '';
    var svg = S('svg', { viewBox: '0 0 ' + w + ' ' + h, width: w, height: h, role: 'img', 'aria-label': label || 'Chart',
      class: 'td-svg', preserveAspectRatio: 'xMinYMin meet' }, st.el);
    return svg;
  }

  /* ------------------------------------------------------------------------------------------ price chart */
  function drawPrice(st) {
    var el = st.el, o = st.opts, P = palette(el);
    var d = Object.assign({}, st.data, o.meta || {});
    if (st.extra && st.extra.c) d.compare = Object.assign({ symbol: o.compare_symbol || '' }, st.extra);
    var W = Math.max(280, el.clientWidth || 640), phone = W < 560;
    var n = d.c.length, places = d.places === undefined ? 2 : d.places;
    var showRsi = !!o.rsi, showVol = o.vol !== false && !d.compare;
    var H = o.height || (phone ? 300 : 420), rsiH = showRsi ? (phone ? 74 : 96) : 0;
    var L = 6, R = phone ? 54 : 66, TOP = 34, BOT = 24;
    var plotW = W - L - R, priceH = H - TOP - BOT - rsiH - (showRsi ? 12 : 0);
    var svg = svgFor(st, W, H, o.label);
    if (!n) { T(svg, W / 2, H / 2, 'No prices for this range', { fill: P.muted, 'text-anchor': 'middle', class: 'td-t' }); return; }
    var bw = plotW / n;
    var X = function (i) { return L + (i + 0.5) * bw; };

    // series to show (compare mode = both as % change from the first point)
    var cmp = d.compare && d.compare.c && d.compare.c.length ? d.compare : null;
    var base = d.c[0], main = d.c, hi = d.h, lo = d.l, op = d.o;
    var cmpY = null, isPct = !!cmp;
    if (cmp) {
      main = d.c.map(function (v) { return v / base - 1; });
      // line the comparison up by time: the last known close at or before each bar
      var j = 0, cb = null, out = [];
      for (var i = 0; i < n; i++) {
        while (j < cmp.t.length && cmp.t[j] <= d.t[i]) { cb = cmp.c[j]; j++; }
        out.push(cb);
      }
      var first = out.find(function (v) { return v !== null; });
      cmpY = out.map(function (v) { return v === null ? null : v / first - 1; });
    }
    var studies = [];
    if (!cmp) {
      (o.sma || []).forEach(function (p, k) {
        if (n > p) studies.push({ y: sma(d.c, p), color: [P.accent, P.warn, P.muted][k % 3], name: 'SMA ' + p });
      });
      if (o.bb && n > 20) {
        var b = bands(d.c, 20, 2);
        studies.push({ y: b.up, color: P.muted, dash: '3 3', name: 'BB' }, { y: b.lo, color: P.muted, dash: '3 3' });
      }
    }
    var vals = [];
    if (cmp) vals = main.concat(cmpY.filter(function (v) { return v !== null; }));
    else if (o.style === 'line') vals = d.c.slice();
    else vals = hi.concat(lo);
    studies.forEach(function (s) { s.y.forEach(function (v) { if (v !== null) vals.push(v); }); });
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    var pad = (mx - mn) * 0.06 || Math.abs(mx) * 0.02 || 1; mn -= pad; mx += pad;
    var volTop = TOP + priceH * 0.80;
    var Y = function (v) { return TOP + (mx - v) / (mx - mn) * (showVol ? priceH * 0.80 : priceH); };

    // grid + price axis
    var g = S('g', { class: 'td-grid' }, svg);
    var tk = niceTicks(mn, mx, phone ? 4 : 6);
    tk.ticks.forEach(function (v) {
      var y = Y(v);
      if (y < TOP - 2 || y > TOP + priceH + 2) return;
      S('line', { x1: L, x2: L + plotW, y1: y, y2: y, stroke: P.line, 'stroke-width': 1 }, g);
      T(g, W - R + 8, y + 4, isPct ? pct(v, 1) : fmt(v, tk.step < 1 ? Math.min(4, places) : (v >= 1000 ? 0 : places)),
        { fill: P.muted, class: 'td-t' });
    });
    // time axis
    var labels = phone ? 4 : 7, used = -1e9;
    for (var q = 0; q < labels; q++) {
      var idx = Math.min(n - 1, Math.round((q + 0.5) * n / labels));
      var x = X(idx);
      if (x - used < 70) continue;
      used = x;
      T(g, x, H - 7, timeLabel(d.t[idx], d.gmtoffset, d.range), { fill: P.muted, class: 'td-t', 'text-anchor': 'middle' });
    }
    // volume
    if (showVol) {
      var vmax = Math.max.apply(null, d.v) || 1, vg = S('g', { opacity: 0.38 }, svg), vh = priceH * 0.18;
      for (i = 0; i < n; i++) {
        var hgt = d.v[i] / vmax * vh;
        if (hgt < 0.5) continue;
        S('rect', { x: X(i) - Math.max(0.5, bw * 0.35), y: TOP + priceH - hgt, width: Math.max(1, bw * 0.7), height: hgt,
          fill: d.c[i] >= d.o[i] ? P.up : P.down }, vg);
      }
    }
    // the price itself
    var xs = []; for (i = 0; i < n; i++) xs.push(X(i));
    if (cmp) {
      S('path', { d: pathOf(xs, cmpY.map(function (v) { return v === null ? null : Y(v); })), fill: 'none', stroke: P.accent, 'stroke-width': 1.6 }, svg);
      S('path', { d: pathOf(xs, main.map(Y)), fill: 'none', stroke: P.brand, 'stroke-width': 2 }, svg);
    } else if (o.style === 'line' || bw < 2.2) {
      var area = pathOf(xs, d.c.map(Y)) + 'L' + xs[n - 1].toFixed(1) + ' ' + (TOP + priceH) + 'L' + xs[0].toFixed(1) + ' ' + (TOP + priceH) + 'Z';
      var gid = 'tdg' + Math.random().toString(36).slice(2, 8);
      var grad = S('linearGradient', { id: gid, x1: 0, x2: 0, y1: 0, y2: 1 }, S('defs', {}, svg));
      S('stop', { offset: '0', 'stop-color': P.brand, 'stop-opacity': 0.22 }, grad);
      S('stop', { offset: '1', 'stop-color': P.brand, 'stop-opacity': 0 }, grad);
      S('path', { d: area, fill: 'url(#' + gid + ')' }, svg);
      S('path', { d: pathOf(xs, d.c.map(Y)), fill: 'none', stroke: P.brand, 'stroke-width': 1.8, 'stroke-linejoin': 'round' }, svg);
    } else {
      var cg = S('g', {}, svg), body = Math.max(1, bw * 0.62);
      for (i = 0; i < n; i++) {
        var upc = d.c[i] >= op[i], c = upc ? P.up : P.down;
        S('line', { x1: X(i), x2: X(i), y1: Y(hi[i]), y2: Y(lo[i]), stroke: c, 'stroke-width': 1 }, cg);
        var y1 = Y(Math.max(op[i], d.c[i])), y2 = Y(Math.min(op[i], d.c[i]));
        S('rect', { x: X(i) - body / 2, y: y1, width: body, height: Math.max(1, y2 - y1), fill: c }, cg);
      }
    }
    studies.forEach(function (s) {
      S('path', { d: pathOf(xs, s.y.map(function (v) { return v === null ? null : Y(v); })), fill: 'none', stroke: s.color,
        'stroke-width': 1.3, 'stroke-dasharray': s.dash || null }, svg);
    });
    // last price tag on the axis
    var lastV = cmp ? main[n - 1] : d.c[n - 1], ly = Y(lastV);
    S('line', { x1: L, x2: L + plotW, y1: ly, y2: ly, stroke: P.brand, 'stroke-width': 1, 'stroke-dasharray': '2 3', opacity: 0.7 }, svg);
    S('rect', { x: W - R + 2, y: ly - 10, width: R - 4, height: 20, rx: 2, fill: P.brand }, svg);
    T(svg, W - R + 8, ly + 4, cmp ? pct(lastV, 1) : fmt(lastV, places), { fill: P.surface, class: 'td-t td-strong' });

    // RSI pane
    if (showRsi) {
      var rt = TOP + priceH + 12, rh = rsiH - 4, r = rsi(d.c, 14);
      var RY = function (v) { return rt + (100 - v) / 100 * rh; };
      S('rect', { x: L, y: RY(70), width: plotW, height: RY(30) - RY(70), fill: P.line, opacity: 0.35 }, svg);
      [30, 70].forEach(function (v) {
        S('line', { x1: L, x2: L + plotW, y1: RY(v), y2: RY(v), stroke: P.muted, 'stroke-width': 1, 'stroke-dasharray': '3 3' }, svg);
        T(svg, W - R + 8, RY(v) + 4, String(v), { fill: P.muted, class: 'td-t' });
      });
      S('path', { d: pathOf(xs, r.map(function (v) { return v === null ? null : RY(v); })), fill: 'none', stroke: P.accent, 'stroke-width': 1.3 }, svg);
      T(svg, L + 4, rt + 11, 'RSI 14', { fill: P.muted, class: 'td-t' });
    }
    // the member's notes: a small flag at the day each was written. Trades: an arrow up under the day of a buy, down over a sell
    (o.marks || []).forEach(function (m) {
      if (m[0] < d.t[0] - 86400) return;
      var i = d.t.length - 1;
      while (i > 0 && d.t[i] > m[0]) i--;
      var fg = S('g', { class: 'td-mark' }, svg);
      if (m[2]) {
        var buy = m[2] === 'buy', ty = buy ? Y(cmp ? main[i] : lo[i]) + 6 : Y(cmp ? main[i] : hi[i]) - 6, k = buy ? 1 : -1;
        S('path', { d: 'M' + X(i) + ' ' + ty + 'l6 ' + 10 * k + 'h-12z', fill: P.brand, stroke: P.surface, 'stroke-width': 1.2 }, fg);
        S('title', {}, fg).textContent = m[1];
        return;
      }
      var fy = Math.max(TOP + 12, Y(cmp ? main[i] : hi[i]) - 14);
      S('line', { x1: X(i), x2: X(i), y1: fy, y2: fy + 12, stroke: P.brand, 'stroke-width': 1.4 }, fg);
      S('path', { d: 'M' + X(i) + ' ' + (fy - 7) + 'l9 3.5l-9 3.5z', fill: P.brand }, fg);
      S('title', {}, fg).textContent = m[1];
    });
    // legend
    var lg = S('g', {}, svg), lx = L + 2;
    var leg = cmp ? [{ c: P.brand, t: d.symbol || 'Main' }, { c: P.accent, t: cmp.symbol }] : studies.filter(function (s) { return s.name; }).map(function (s) { return { c: s.color, t: s.name }; });
    leg.forEach(function (it) {
      S('rect', { x: lx, y: TOP - 30 + 22, width: 10, height: 3, fill: it.c }, lg);
      var tx = T(lg, lx + 14, TOP - 30 + 27, it.t, { fill: P.muted, class: 'td-t' });
      lx += 22 + (tx.getComputedTextLength ? tx.getComputedTextLength() : it.t.length * 7);
    });

    // crosshair + readout
    var ro = T(svg, L + 2, 14, '', { fill: P.ink, class: 'td-t td-read' });
    var vline = S('line', { y1: TOP, y2: H - BOT, stroke: P.muted, 'stroke-width': 1, 'stroke-dasharray': '3 3', visibility: 'hidden' }, svg);
    var hline = S('line', { x1: L, x2: L + plotW, stroke: P.muted, 'stroke-width': 1, 'stroke-dasharray': '3 3', visibility: 'hidden' }, svg);
    var dot = S('circle', { r: 3.5, fill: P.brand, stroke: P.surface, 'stroke-width': 1.5, visibility: 'hidden' }, svg);
    function readout(i) {
      var prev = i > 0 ? d.c[i - 1] : null;
      var s = fullTime(d.t[i], d.gmtoffset, d.intraday) + '   ';
      if (cmp) s += (d.symbol || '') + ' ' + pct(main[i]) + '   ' + cmp.symbol + ' ' + pct(cmpY[i]);
      else if (phone) s += 'C ' + fmt(d.c[i], places) + (prev ? '  ' + pct(d.c[i] / prev - 1) : '');
      else s += 'O ' + fmt(op[i], places) + '  H ' + fmt(hi[i], places) + '  L ' + fmt(lo[i], places) + '  C ' + fmt(d.c[i], places) +
        (prev ? '  ' + pct(d.c[i] / prev - 1) : '') + (showVol && d.v[i] ? '  Vol ' + big(d.v[i]) : '');
      ro.textContent = s;
    }
    readout(n - 1);
    var hit = S('rect', { x: L, y: TOP, width: plotW, height: H - TOP - BOT, fill: 'transparent', class: 'td-hit' }, svg);
    function move(ev) {
      var box = svg.getBoundingClientRect(), x = (ev.clientX - box.left) * (W / box.width);
      var i = Math.max(0, Math.min(n - 1, Math.floor((x - L) / bw)));
      var yv = cmp ? main[i] : d.c[i];
      vline.setAttribute('x1', X(i)); vline.setAttribute('x2', X(i));
      hline.setAttribute('y1', Y(yv)); hline.setAttribute('y2', Y(yv));
      dot.setAttribute('cx', X(i)); dot.setAttribute('cy', Y(yv));
      [vline, hline, dot].forEach(function (e) { e.setAttribute('visibility', 'visible'); });
      readout(i);
    }
    function leave() { [vline, hline, dot].forEach(function (e) { e.setAttribute('visibility', 'hidden'); }); readout(n - 1); }
    hit.addEventListener('pointermove', move);
    hit.addEventListener('pointerdown', move);
    hit.addEventListener('pointerleave', leave);
  }

  /* ------------------------------------------------------------------------------------------ line chart */
  function drawLine(st) {
    var el = st.el, d = st.data, o = st.opts, P = palette(el);
    // o.from = [[key, name, role], ...] picks curves out of a {d, s, b, dd} object from the server
    if (!d.series && o.from) {
      var src = d;
      d = { d: src.d, mode: o.mode || '', series: o.from.map(function (f) { return { y: src[f[0]] || [], name: f[1], role: f[2] }; }) };
    }
    var W = Math.max(260, el.clientWidth || 600), phone = W < 560, H = o.height || (phone ? 220 : 280);
    var L = 6, R = phone ? 52 : 60, TOP = 30, BOT = 22, plotW = W - L - R, plotH = H - TOP - BOT;
    var svg = svgFor(st, W, H, o.label), n = d.d.length;
    if (!n) return;
    var dd = d.mode === 'dd', cash = d.mode === 'money';
    var say = function (v, places) { return cash ? (Math.round(v) < 0 ? '-' : '') + (o.sign || '') + (Math.abs(v) >= 1e4 ? big(Math.abs(v)) : fmt(Math.abs(v), 0)) : pct(v, places); };
    var series = d.series.map(function (s) {
      return { name: s.name, color: P[s.role] || P.brand, y: s.y.map(function (v) { return dd || cash ? v : v - 1; }), width: s.role === 'brand' ? 2 : 1.4 };
    }).filter(function (s) { return s.y.length === n; });
    var vals = []; series.forEach(function (s) { vals = vals.concat(s.y); });
    var mn = Math.min.apply(null, vals.concat([0])), mx = Math.max.apply(null, vals.concat([0]));
    var pad = (mx - mn) * 0.06 || 0.01; mn -= pad; if (!dd) mx += pad; else mx = Math.max(mx, 0) + pad * 0.3;
    var X = function (i) { return L + i / Math.max(1, n - 1) * plotW; };
    var Y = function (v) { return TOP + (mx - v) / (mx - mn) * plotH; };
    var tk = niceTicks(mn, mx, phone ? 4 : 5), g = S('g', {}, svg);
    tk.ticks.forEach(function (v) {
      var y = Y(v);
      S('line', { x1: L, x2: L + plotW, y1: y, y2: y, stroke: P.line, 'stroke-width': v === 0 ? 1.4 : 1 }, g);
      T(g, W - R + 8, y + 4, say(v, Math.abs(tk.step) < 0.05 ? 1 : 0).replace('+0%', '0%'), { fill: P.muted, class: 'td-t' });
    });
    var labels = phone ? 3 : 6, used = -1e9;
    for (var q = 0; q < labels; q++) {
      var idx = Math.min(n - 1, Math.round((q + 0.5) * (n - 1) / labels));
      if (X(idx) - used < 70) continue;
      used = X(idx);
      T(g, X(idx), H - 6, isoLabel(d.d[idx]), { fill: P.muted, class: 'td-t', 'text-anchor': 'middle' });
    }
    var xs = []; for (var i = 0; i < n; i++) xs.push(X(i));
    series.slice().reverse().forEach(function (s) {
      if (dd) {
        var area = pathOf(xs, s.y.map(Y)) + 'L' + X(n - 1) + ' ' + Y(0) + 'L' + X(0) + ' ' + Y(0) + 'Z';
        S('path', { d: area, fill: P.down, opacity: 0.18 }, svg);
      }
      S('path', { d: pathOf(xs, s.y.map(Y)), fill: 'none', stroke: dd ? P.down : s.color, 'stroke-width': s.width, 'stroke-linejoin': 'round' }, svg);
    });
    var ro = T(svg, L + 2, 14, '', { fill: P.ink, class: 'td-t td-read' });
    function readout(i) {
      var tight = phone && cash;                      // a phone line has room for the amounts, not for the long name
      ro.textContent = (tight ? '' : isoLabel(d.d[i], true) + '   ') + series.map(function (s) { return (tight ? s.name.replace('Same cash in ', '') : s.name) + ' ' + (cash ? (Math.round(s.y[i]) < 0 ? '-' : '') + (o.sign || '') + fmt(Math.abs(s.y[i]), 0) : pct(s.y[i], 1)); }).join('   ');
    }
    readout(n - 1);
    var vline = S('line', { y1: TOP, y2: TOP + plotH, stroke: P.muted, 'stroke-dasharray': '3 3', visibility: 'hidden' }, svg);
    var hit = S('rect', { x: L, y: TOP, width: plotW, height: plotH, fill: 'transparent', class: 'td-hit' }, svg);
    function move(ev) {
      var box = svg.getBoundingClientRect(), x = (ev.clientX - box.left) * (W / box.width);
      var i2 = Math.max(0, Math.min(n - 1, Math.round((x - L) / plotW * (n - 1))));
      vline.setAttribute('x1', X(i2)); vline.setAttribute('x2', X(i2)); vline.setAttribute('visibility', 'visible');
      readout(i2);
    }
    hit.addEventListener('pointermove', move);
    hit.addEventListener('pointerdown', move);
    hit.addEventListener('pointerleave', function () { vline.setAttribute('visibility', 'hidden'); readout(n - 1); });
  }

  /* ------------------------------------------------------------------------------------------ comparing 2 to 6 symbols */
  function drawMulti(st) {
    var el = st.el, d = st.data, P = palette(el), n = d.t.length;
    var W = Math.max(280, el.clientWidth || 640), phone = W < 560, H = st.opts.height || (phone ? 320 : 420);
    var L = 6, R = phone ? 62 : 92, TOP = 30, BOT = 24, plotW = W - L - R, plotH = H - TOP - BOT;
    var svg = svgFor(st, W, H, st.opts.label);
    var cols = d.s.map(function (_s, i) { return col(el, '--s' + (i + 1), P.brand); });
    var vals = [0].concat.apply([0], d.y), mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals), pad = (mx - mn) * 0.06 || 0.01;
    mn -= pad; mx += pad;
    var X = function (i) { return L + i / Math.max(1, n - 1) * plotW; }, Y = function (v) { return TOP + (mx - v) / (mx - mn) * plotH; };
    var tk = niceTicks(mn, mx, phone ? 4 : 6), g = S('g', {}, svg);
    tk.ticks.forEach(function (v) {
      S('line', { x1: L, x2: L + plotW, y1: Y(v), y2: Y(v), stroke: v === 0 ? P.muted : P.line, 'stroke-width': 1 }, g);
      T(g, L + 2, Y(v) - 4, pct(v, Math.abs(tk.step) < 0.05 ? 1 : 0).replace('+0%', '0%'), { fill: P.muted, class: 'td-t' });
    });
    var labels = phone ? 3 : 6, used = -1e9;
    for (var q = 0; q < labels; q++) {
      var idx = Math.min(n - 1, Math.round((q + 0.5) * (n - 1) / labels));
      if (X(idx) - used < 70) continue;
      used = X(idx);
      T(g, X(idx), H - 7, timeLabel(d.t[idx], d.off, d.range), { fill: P.muted, class: 'td-t', 'text-anchor': 'middle' });
    }
    var xs = d.t.map(function (_t, i) { return X(i); });
    for (var k = d.s.length - 1; k >= 0; k--) {
      S('path', { d: pathOf(xs, d.y[k].map(Y)), fill: 'none', stroke: cols[k], 'stroke-width': k ? 1.6 : 2.4, 'stroke-linejoin': 'round' }, svg);
    }
    // each name sits at the end of its own line; names that would overlap are pushed apart
    var ends = d.s.map(function (s, i) { return { s: s, i: i, y: Y(d.y[i][n - 1]) }; }).sort(function (a, b) { return a.y - b.y; });
    for (var e = 1; e < ends.length; e++) ends[e].y = Math.max(ends[e].y, ends[e - 1].y + 15);
    var over = ends[ends.length - 1].y - (TOP + plotH);
    if (over > 0) for (e = ends.length - 1; e >= 0; e--) ends[e].y = Math.min(ends[e].y, TOP + plotH - (ends.length - 1 - e) * 15);
    ends.forEach(function (x) { T(svg, L + plotW + 7, x.y + 4, x.s.length > 9 ? x.s.slice(0, 8) + '.' : x.s, { fill: cols[x.i], class: 'td-t td-strong' }); });
    var ro = T(svg, L + 2, 14, '', { fill: P.ink, class: 'td-t td-read' });
    var vline = S('line', { y1: TOP, y2: TOP + plotH, stroke: P.muted, 'stroke-dasharray': '3 3', visibility: 'hidden' }, svg);
    var dots = d.s.map(function (_s, i) { return S('circle', { r: 3.2, fill: cols[i], stroke: P.surface, 'stroke-width': 1.2, visibility: 'hidden' }, svg); });
    function readout(i) {
      ro.textContent = '';
      var a = [[fullTime(d.t[i], d.off, d.intraday).replace(/^\w+ /, ''), P.ink]];
      if (!phone || d.s.length < 3) d.s.forEach(function (s, j) { a.push(['  ' + s + ' ' + pct(d.y[j][i], 1), cols[j]]); });
      a.forEach(function (x) { var t = S('tspan', { fill: x[1] }, ro); t.textContent = x[0]; });
    }
    readout(n - 1);
    var hit = S('rect', { x: L, y: TOP, width: plotW, height: plotH, fill: 'transparent', class: 'td-hit' }, svg);
    function show(on) { [vline].concat(dots).forEach(function (m) { m.setAttribute('visibility', on ? 'visible' : 'hidden'); }); }
    function move(ev) {
      var box = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((ev.clientX - box.left) * (W / box.width) - L) / plotW * (n - 1))));
      vline.setAttribute('x1', X(i)); vline.setAttribute('x2', X(i));
      dots.forEach(function (m, j) { m.setAttribute('cx', X(i)); m.setAttribute('cy', Y(d.y[j][i])); });
      show(true); readout(i);
    }
    hit.addEventListener('pointermove', move);
    hit.addEventListener('pointerdown', move);
    hit.addEventListener('pointerleave', function () { show(false); readout(n - 1); });
  }

  /* ------------------------------------------------------------------------------------------ sparkline */
  function drawSpark(st) {
    var el = st.el, d = st.data, P = palette(el), ys = (d.y || []).filter(function (v) { return v !== null; });
    var W = st.opts.width || 92, H = st.opts.height || 26;
    el.textContent = '';
    if (ys.length < 2) return;
    var svg = S('svg', { viewBox: '0 0 ' + W + ' ' + H, width: W, height: H, 'aria-hidden': 'true', class: 'td-spark' }, el);
    var mn = Math.min.apply(null, ys), mx = Math.max.apply(null, ys);
    if (mx === mn) { mx += 1; mn -= 1; }
    var X = function (i) { return 1 + i / (ys.length - 1) * (W - 2); };
    var Y = function (v) { return 2 + (mx - v) / (mx - mn) * (H - 4); };
    S('line', { x1: 0, x2: W, y1: Y(ys[0]), y2: Y(ys[0]), stroke: P.muted, 'stroke-width': 1, 'stroke-dasharray': '2 2', opacity: 0.6 }, svg);
    var xs = ys.map(function (_v, i) { return X(i); });
    var c = d.tone === 'up' ? P.up : d.tone === 'down' ? P.down : P.muted;
    S('path', { d: pathOf(xs, ys.map(Y)), fill: 'none', stroke: c, 'stroke-width': 1.5, 'stroke-linejoin': 'round' }, svg);
  }

  /* ------------------------------------------------------------------------------------------ correlation heat map */
  function mix(a, b, t) {
    function hex(c) { c = c.replace('#', ''); if (c.length === 3) c = c.split('').map(function (x) { return x + x; }).join(''); return [0, 2, 4].map(function (k) { return parseInt(c.substr(k, 2), 16); }); }
    try {
      var A = hex(a), B = hex(b);
      return 'rgb(' + A.map(function (v, k) { return Math.round(v + (B[k] - v) * t); }).join(',') + ')';
    } catch (e) { return b; }
  }
  function lum(rgb) {
    var m = rgb.match(/\d+/g); if (!m) return 0;
    return (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]) / 255;
  }
  function drawHeat(st) {
    var el = st.el, d = st.data, P = palette(el), n = d.labels.length;
    var W = Math.max(240, el.clientWidth || 400), labW = 66, cell = Math.max(26, Math.min(58, (W - labW - 4) / n));
    var H = labW * 0.5 + cell * n + 4, svg = svgFor(st, labW + cell * n + 4, H, st.opts.label);
    svg.setAttribute('width', labW + cell * n + 4);
    var top = labW * 0.5;
    d.labels.forEach(function (lab, i) {
      T(svg, labW + cell * (i + 0.5), top - 8, lab, { fill: P.muted, class: 'td-t', 'text-anchor': 'middle' });
      T(svg, labW - 8, top + cell * (i + 0.5) + 4, lab, { fill: P.muted, class: 'td-t', 'text-anchor': 'end' });
    });
    for (var i = 0; i < n; i++) for (var j = 0; j < n; j++) {
      var v = d.m[i][j], f = v >= 0 ? mix(P.surface, P.brand, Math.min(1, v)) : mix(P.surface, P.accent, Math.min(1, -v));
      S('rect', { x: labW + cell * j + 1, y: top + cell * i + 1, width: cell - 2, height: cell - 2, rx: 2, fill: f }, svg);
      if (cell >= 30) T(svg, labW + cell * (j + 0.5), top + cell * (i + 0.5) + 4, v.toFixed(2),
        { fill: lum(f) > 0.55 ? '#111' : '#f4f2ec', class: 'td-t', 'text-anchor': 'middle' });
    }
  }

  /* ------------------------------------------------------------------------------------------ landing hero */
  function drawHero(st) {
    var el = st.el, d = st.data, P = palette(el);
    var stage = el.querySelector('.hx-chart'), typed = el.querySelector('.hx-typed'), quote = el.querySelector('.hx-quote');
    if (!stage) return;
    var W = Math.max(260, stage.clientWidth || 420), H = Math.max(150, stage.clientHeight || 200);
    stage.textContent = '';
    var ys = d.c || [];
    if (ys.length < 2) return;
    var svg = S('svg', { viewBox: '0 0 ' + W + ' ' + H, width: '100%', height: H, 'aria-hidden': 'true' }, stage);
    var mn = Math.min.apply(null, ys), mx = Math.max.apply(null, ys), pad = (mx - mn) * 0.1;
    mn -= pad; mx += pad;
    var X = function (i) { return i / (ys.length - 1) * (W - 4) + 2; };
    var Y = function (v) { return (mx - v) / (mx - mn) * (H - 8) + 4; };
    for (var k = 1; k < 4; k++) S('line', { x1: 0, x2: W, y1: H * k / 4, y2: H * k / 4, stroke: P.line, 'stroke-width': 1 }, svg);
    var xs = ys.map(function (_v, i) { return X(i); });
    var line = S('path', { d: pathOf(xs, ys.map(Y)), fill: 'none', stroke: P.brand, 'stroke-width': 2.2, 'stroke-linejoin': 'round', class: 'hx-line' }, svg);
    var dot = S('circle', { cx: X(ys.length - 1), cy: Y(ys[ys.length - 1]), r: 4, fill: P.brand, class: 'hx-dot' }, svg);
    if (quote && d.last_s) {
      quote.querySelector('.hx-last').textContent = d.last_s;
      var chg = quote.querySelector('.hx-chg');
      chg.textContent = d.pct_s; chg.className = 'hx-chg ' + (d.tone || '');
    }
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (st.played || reduce) { el.classList.add('hx-done'); return; }
    st.played = true;
    var len = line.getTotalLength ? line.getTotalLength() : 1000;
    line.style.strokeDasharray = len; line.style.strokeDashoffset = len;
    dot.style.opacity = 0;
    el.classList.remove('hx-done');
    var text = (d.symbol || 'NVDA') + ' <GO>', i2 = 0;
    if (typed) typed.textContent = '';
    (function type() {
      if (!el.isConnected) return;
      if (typed && i2 <= text.length) { typed.textContent = text.slice(0, i2++); st.timer = setTimeout(type, i2 < 5 ? 110 : 60); return; }
      el.classList.add('hx-go');
      line.style.transition = 'stroke-dashoffset 800ms cubic-bezier(0.16, 1, 0.3, 1)';
      requestAnimationFrame(function () { line.style.strokeDashoffset = 0; });
      st.timer = setTimeout(function () { dot.style.opacity = 1; el.classList.add('hx-done'); }, 760);
    })();
  }

  /* New York clock for the header: the regular session, with the NYSE's holidays and 13:00 closes (same rules as server Clock.py) */
  function nth(y, m, dow, n) { var f = new Date(Date.UTC(y, m, 1)).getUTCDay(); return 1 + (dow - f + 7) % 7 + 7 * (n - 1); }
  function goodFriday(y) {
    var a = y % 19, b = Math.floor(y / 100), c = y % 100, g = Math.floor((8 * b + 13) / 25), h = (19 * a + b - Math.floor(b / 4) - g + 15) % 30;
    var l = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - c % 4) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451), n = h + l - 7 * m + 114;
    var e = new Date(Date.UTC(y, Math.floor(n / 31) - 1, n % 31 + 1 - 2));
    return [e.getUTCMonth(), e.getUTCDate()];
  }
  TD.nyseDay = function (y, m, d) {                 // m 0-11 -> {shut: name or '', close: minutes}
    var dow = new Date(Date.UTC(y, m, d)).getUTCDay(), why = '';
    if (dow === 0 || dow === 6) return { shut: 'weekend', close: 0 };
    [[0, 1, "New Year's Day"], [5, 19, 'Juneteenth'], [6, 4, 'Independence Day'], [11, 25, 'Christmas Day']].forEach(function (f) {
      var fd = new Date(Date.UTC(y, f[0], f[1])).getUTCDay(), day = f[1] + (fd === 0 ? 1 : fd === 6 && f[0] !== 0 ? -1 : 0);
      if (m === f[0] && d === day) why = f[2];
    });
    if (dow === 1) {
      if (m === 0 && d === nth(y, 0, 1, 3)) why = 'Martin Luther King Jr. Day';
      if (m === 1 && d === nth(y, 1, 1, 3)) why = "Presidents' Day";
      if (m === 4 && d > 24) why = 'Memorial Day';
      if (m === 8 && d < 8) why = 'Labor Day';
    }
    var tg = nth(y, 10, 4, 4), gf = goodFriday(y);
    if (m === 10 && d === tg) why = 'Thanksgiving';
    if (m === gf[0] && d === gf[1]) why = 'Good Friday';
    var early = (m === 11 && d === 24) || (m === 6 && d === 3) || (m === 10 && d === tg + 1);
    return { shut: why, close: early ? 780 : 960 };
  };
  TD.nyClock = function () {
    var p = {};
    try {
      new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour12: false, year: 'numeric', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })
        .formatToParts(new Date()).forEach(function (q) { p[q.type] = q.value; });
    } catch (e) { return { time: '', open: false, label: '' }; }
    var h = +p.hour % 24, m = +p.minute, mins = h * 60 + m, day = TD.nyseDay(+p.year, +p.month - 1, +p.day);
    var open = !day.shut && mins >= 570 && mins < day.close;
    var time = String(h).padStart(2, '0') + ':' + String(m).padStart(2, '0');
    var why = day.shut || (open && day.close === 780 ? 'closes 13:00 today' : '');
    return { time: time, open: open, label: 'New York ' + time + (open ? ', market open' : ', market closed') + (why ? ' (' + why + ')' : '') };
  };

  TD.version = 1;
})();
