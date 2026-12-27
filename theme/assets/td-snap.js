/* A chart and a comment as one 1600 x 900 picture for a slide, drawn on a <canvas> in the visitor's browser (Dialogs/SnapDialog).
     TDS.draw(canvas, dataJson, jobJson)   dataJson = the chart's series {t,o,h,l,c,v}, or {t, y: [[..]], s: [names]} for a comparison
     TDS.save(canvas, name) · TDS.copy(canvas) -> a promise
   Every picture carries the source with its delay, the time of the price, the moment it was made and "Not investment advice". */
(function () {
  'use strict';
  var W = 1600, H = 900, M = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var LOOK = {
    light: { bg: '#ffffff', ink: '#16171a', muted: '#54565c', line: '#dedbd3', brand: '#9a5400', up: '#0b7d44', down: '#c42f28', s: ['#9a5400', '#1f6fd1', '#7a3fc0', '#0c7d78', '#b8336a', '#54565c'] },
    dark: { bg: '#0c0d0f', ink: '#e9e6df', muted: '#a6a39b', line: '#2a2d33', brand: '#ffa31a', up: '#2fbf71', down: '#ff5a52', s: ['#ffa31a', '#4fa3ff', '#c58bff', '#3fd0c9', '#ff86b0', '#cfcabd'] }
  };
  var SANS = '"Schibsted Grotesk", system-ui, "Segoe UI", sans-serif', MONO = '"IBM Plex Mono", ui-monospace, Consolas, monospace';

  function wrap(g, text, width, most) {
    var out = [];
    String(text).split('\n').forEach(function (para) {
      var line = '';
      para.split(/\s+/).forEach(function (w) {
        while (g.measureText(w).width > width) {               // one endless word: cut it
          var n = w.length; while (n > 1 && g.measureText(w.slice(0, n)).width > width) n--;
          if (line) { out.push(line); line = ''; }
          out.push(w.slice(0, n)); w = w.slice(n);
        }
        var next = line ? line + ' ' + w : w;
        if (g.measureText(next).width > width) { out.push(line); line = w; } else line = next;
      });
      out.push(line);
    });
    if (out.length > most) { out = out.slice(0, most); out[most - 1] = out[most - 1].replace(/.{0,2}$/, '') + '…'; }
    return out;
  }
  function fit(g, text, width, weight, size, family) {
    while (size > 18) { g.font = weight + ' ' + size + 'px ' + family; if (g.measureText(text).width <= width) break; size -= 2; }
    return size;
  }
  function day(t, off, job) {
    var d = new Date((t + (off || 0)) * 1000), hm = String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes()).padStart(2, '0');
    if (job.range === '1D') return hm;
    if (job.range === '5Y' || job.range === 'MAX') return M[d.getUTCMonth()] + ' ' + d.getUTCFullYear();
    return d.getUTCDate() + ' ' + M[d.getUTCMonth()] + (job.range === '1Y' ? ' ' + d.getUTCFullYear() : '');
  }
  function sma(xs, n) { var o = [], s = 0; for (var i = 0; i < xs.length; i++) { s += xs[i]; if (i >= n) s -= xs[i - n]; o.push(i >= n - 1 ? s / n : null); } return o; }
  function ticks(lo, hi) {
    var span = hi - lo, st = Math.pow(10, Math.floor(Math.log10(span / 5))), e = span / 5 / st, out = [];
    st *= e >= 7.5 ? 10 : e >= 3.5 ? 5 : e >= 1.5 ? 2 : 1;
    for (var v = Math.ceil(lo / st) * st; v <= hi; v += st) out.push(v);
    return { v: out, st: st };
  }
  function line(g, xs, ys, color, width) {
    g.strokeStyle = color; g.lineWidth = width; g.lineJoin = 'round'; g.beginPath();
    var pen = false;
    for (var i = 0; i < xs.length; i++) { if (ys[i] === null || ys[i] === undefined || isNaN(ys[i])) { pen = false; continue; } if (pen) g.lineTo(xs[i], ys[i]); else g.moveTo(xs[i], ys[i]); pen = true; }
    g.stroke();
  }

  function draw(canvas, dataJson, jobJson) {
    var d = JSON.parse(dataJson), job = JSON.parse(jobJson), P = LOOK[job.look] || LOOK.light, g = canvas.getContext('2d');
    canvas.width = W; canvas.height = H;
    if (d.off !== undefined) job.gmtoffset = d.off;
    var multi = job.kind === 'multi', X0 = 70, X1 = W - 70;
    g.fillStyle = P.bg; g.fillRect(0, 0, W, H); g.fillStyle = P.brand; g.fillRect(0, 0, W, 10);
    g.textBaseline = 'alphabetic'; g.textAlign = 'left';
    // head
    var right = multi ? 0 : 560;
    g.fillStyle = P.ink; fit(g, job.title, X1 - X0 - right, 700, 68, MONO); g.fillText(job.title, X0, 96);
    g.fillStyle = P.muted; fit(g, job.sub, X1 - X0 - right, 500, 28, SANS); g.fillText(job.sub, X0, 138);
    if (!multi) {
      g.textAlign = 'right';
      g.fillStyle = P.ink; fit(g, job.last, 540, 600, 56, MONO); g.fillText(job.last, X1, 92);
      g.fillStyle = P[job.tone] || P.muted; fit(g, job.move, 540, 600, 30, MONO); g.fillText(job.move, X1, 136);
      g.textAlign = 'left';
    }
    // comment, from below
    var comment = [], bottom = H - 104;
    if (job.comment) { g.font = '600 34px ' + SANS; comment = wrap(g, job.comment, X1 - X0, 4); }
    var top = multi ? 190 : 180, chartB = bottom - (comment.length ? comment.length * 44 + 26 : 0) - 44;
    // chart
    var R = multi ? 170 : 120, L = X0, plotR = X1 - R, n = d.t.length, vals = [], ys;
    if (multi) { ys = d.y; ys.forEach(function (y) { vals = vals.concat(y.filter(function (v) { return v !== null; })); }); }
    else vals = job.style === 'line' ? d.c.slice() : d.h.concat(d.l);
    var means = multi ? [] : (job.sma || []).filter(function (p) { return n > p; }).map(function (p) { return { p: p, y: sma(d.c, p) }; });
    means.forEach(function (m) { m.y.forEach(function (v) { if (v !== null) vals.push(v); }); });
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), pad = (hi - lo) * 0.05 || Math.abs(hi) * 0.02 || 1; lo -= pad; hi += pad;
    var X = function (i) { return L + (i + 0.5) / n * (plotR - L); }, Y = function (v) { return top + (hi - v) / (hi - lo) * (chartB - top); };
    var tk = ticks(lo, hi), places = tk.st >= 1 ? 0 : Math.min(4, Math.max(job.places || 2, 2));
    g.font = '500 22px ' + MONO;
    tk.v.forEach(function (v) {
      g.strokeStyle = P.line; g.lineWidth = 1.5; g.beginPath(); g.moveTo(L, Y(v)); g.lineTo(plotR, Y(v)); g.stroke();
      g.fillStyle = P.muted;
      if (!multi || !(d.y.some(function (y) { return Math.abs(Y(y[n - 1]) - Y(v)) < 26; }))) g.fillText(multi ? (v > 0 ? '+' : '') + (v * 100).toFixed(tk.st < 0.01 ? 1 : 0) + '%' : v.toLocaleString('en-US', { minimumFractionDigits: places, maximumFractionDigits: places }), plotR + 14, Y(v) + 8);
    });
    g.textAlign = 'center';
    for (var q = 0; q < 6; q++) { var k = Math.min(n - 1, Math.round((q + 0.5) * n / 6)); g.fillStyle = P.muted; g.fillText(day(d.t[k], job.gmtoffset, job), X(k), chartB + 34); if (n < 6) break; }
    g.textAlign = 'left';
    var xs = []; for (var i = 0; i < n; i++) xs.push(X(i));
    if (multi) {
      ys.forEach(function (y, j) { line(g, xs, y.map(function (v) { return v === null ? null : Y(v); }), P.s[j % 6], 4); });
      var ends = ys.map(function (y, j) { return { y: Y(y[n - 1]), j: j }; }).sort(function (a, b) { return a.y - b.y; });
      for (i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 30) ends[i].y = ends[i - 1].y + 30;
      ends.forEach(function (e) { var r = (job.rows || []).filter(function (x) { return x[0] === d.s[e.j]; })[0]; g.fillStyle = P.s[e.j % 6]; var t = d.s[e.j] + (r ? ' ' + r[1] : ''); fit(g, t, R - 14, 700, 24, MONO); g.fillText(t, plotR + 14, e.y + 8); });
    } else {
      var bw = (plotR - L) / n;
      if (job.style === 'line' || bw < 3) line(g, xs, d.c.map(Y), P.brand, 4);
      else for (i = 0; i < n; i++) {
        g.fillStyle = g.strokeStyle = d.c[i] >= d.o[i] ? P.up : P.down; g.lineWidth = 1.6;
        g.beginPath(); g.moveTo(xs[i], Y(d.h[i])); g.lineTo(xs[i], Y(d.l[i])); g.stroke();
        var a = Y(Math.max(d.o[i], d.c[i])), b = Y(Math.min(d.o[i], d.c[i])); g.fillRect(xs[i] - bw * 0.32, a, Math.max(1.5, bw * 0.64), Math.max(1.5, b - a));
      }
      var lx = L;
      means.forEach(function (m, j) { var c = [P.s[1], P.s[2], P.s[3]][j % 3]; line(g, xs, m.y.map(function (v) { return v === null ? null : Y(v); }), c, 3); g.font = '600 22px ' + SANS; g.fillStyle = c; var t = m.p + '-day average'; g.fillText(t, lx, top - 8); lx += g.measureText(t).width + 28; });
      if (job.period) { g.font = '600 22px ' + SANS; g.fillStyle = P.muted; g.textAlign = 'right'; g.fillText(job.period, plotR, top - 8); g.textAlign = 'left'; }
    }
    // comment
    g.font = '600 34px ' + SANS; g.fillStyle = P.ink;
    comment.forEach(function (t, j) { g.fillText(t, X0, bottom - (comment.length - 1 - j) * 44); });
    // the foot: source, time, not advice
    g.strokeStyle = P.line; g.lineWidth = 2; g.beginPath(); g.moveTo(X0, H - 78); g.lineTo(X1, H - 78); g.stroke();
    var now = new Date(), made = 'Picture made ' + now.getDate() + ' ' + M[now.getMonth()] + ' ' + now.getFullYear() + ', ' + String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0') + ' with Ticker Desk. Not investment advice.';
    g.fillStyle = P.muted; fit(g, job.source, X1 - X0, 500, 21, SANS); g.fillText(job.source, X0, H - 48);
    g.font = '600 21px ' + SANS; g.fillText(made, X0, H - 20);
    canvas.setAttribute('aria-label', 'Preview: ' + job.title + '. ' + (job.comment || 'No comment yet') + '. ' + job.source + ' ' + made);
  }
  function blob(canvas) { return new Promise(function (ok, no) { canvas.toBlob(function (b) { if (b) ok(b); else no(new Error('no picture')); }, 'image/png'); }); }

  window.TDS = {
    draw: function (c, data, job) { draw(c, data, job); if (document.fonts && document.fonts.status !== 'loaded') document.fonts.ready.then(function () { if (c.isConnected) draw(c, data, job); }); },
    save: function (c, name) { return blob(c).then(function (b) { var a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000); }); },
    copy: function (c) { return navigator.clipboard.write([new ClipboardItem({ 'image/png': blob(c) })]); }
  };
})();
