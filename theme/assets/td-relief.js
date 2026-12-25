/* Ticker Desk market relief: a treemap you can read as a landscape (three.js through nd-stage.js).
   TDR.mount(el, json, {label, autoplay})   TDR.destroy(el)
   json (Markets.relief) = {note, tiles: [{s symbol, n name, z size, z_s its text, p today's change, l last price, c currency,
   a price age, r: [[epoch, change], ...]}]}.
   - The ground is the previous close. A tile stands above it by today's gain, or sinks into the ground by today's loss, so the
     direction never depends on colour alone. Tile area = size (square root, so small ones stay readable; sizeless ones are smallest).
   - "Replay the day" moves every tile through its real prices of the day. Before its first trade a tile rests on the ground.
   - Click = the ticker's chart (#chart/SYM). The page always shows the same numbers and links as text beside it; without WebGL
     the flat map (real links) stays. Colours come from the page's tokens and follow light / dark. */
(function () {
  'use strict';
  if (window.TDR) return;
  var TDR = window.TDR = {}, GAP = 0.09;

  function pct(p) { return (p > 0 ? '+' : '') + (p * 100).toFixed(2) + '%'; }
  function el(tag, cls, parent, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  /* squarified treemap: [{v}] into w x h -> x, y, w, h on each */
  function squarify(items, x, y, w, h) {
    items = items.slice().sort(function (a, b) { return b.v - a.v; });
    var total = items.reduce(function (s, t) { return s + t.v; }, 0), k = w * h / total, i = 0;
    while (i < items.length) {
      var side = Math.min(w, h), row = [], sum = 0, best = Infinity;
      while (i < items.length) {
        var v = items[i].v * k, s2 = sum + v, mx = Math.max(row.length ? row[0].v * k : v, v), mn = v;
        var worst = Math.max(side * side * mx / (s2 * s2), s2 * s2 / (side * side * mn));
        if (row.length && worst > best) break;
        row.push(items[i]); sum = s2; best = worst; i++;
      }
      var thick = sum / side, at = 0;
      row.forEach(function (t) {
        var len = t.v * k / thick;
        if (w >= h) { t.x = x; t.y = y + at; t.w = thick; t.h = len; } else { t.x = x + at; t.y = y; t.w = len; t.h = thick; }
        at += len;
      });
      if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
    }
  }
  function at(tile, t) {          // the change at time t (null = the latest one)
    if (t === null) return tile.p;
    var v = 0;
    for (var i = 0; i < tile.r.length && tile.r[i][0] <= t; i++) v = tile.r[i][1];
    return v;
  }
  function heat(p) { return Math.min(1, Math.pow(Math.abs(p) / 0.025, 0.65)); }

  function prepare(data) {
    var max = 0, times = {};
    data.tiles.forEach(function (t) { max = Math.max(max, t.z || 0); });
    data.tiles.forEach(function (t) {
      t.v = max && t.z ? Math.max(0.022, Math.sqrt(t.z / max)) : max ? 0.022 : 1;
      if (max && !t.z) t.v = 0.05;
      t.r.forEach(function (q) { times[q[0]] = 1; });
    });
    var all = Object.keys(times).map(Number).sort(function (a, b) { return a - b; });
    var step = Math.max(1, Math.ceil(all.length / 60));
    data.times = all.filter(function (_t, i) { return i % step === 0; });
    data.top = Math.max(0.02, Math.max.apply(null, data.tiles.map(function (t) {
      return Math.max.apply(null, [Math.abs(t.p)].concat(t.r.map(function (q) { return Math.abs(q[1]); })));
    })));
    return data;
  }

  var clock;
  function when(t) {
    clock = clock || new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false });
    return clock.format(new Date(t * 1000)) + ' New York';
  }

  TDR.mount = function (root, json, opts) {
    var data = prepare(typeof json === 'string' ? JSON.parse(json) : json), st = root.__tdr;
    opts = opts || {};
    if (st && st.data.tiles.map(function (t) { return t.s; }).sort().join() === data.tiles.map(function (t) { return t.s; }).sort().join()) {
      var by = {};                                    // the minute's refresh: same tiles, new numbers, no rebuild
      data.tiles.forEach(function (t) { by[t.s] = t; });
      st.data.tiles.forEach(function (t) { ['p', 'l', 'a', 'r', 'z_s'].forEach(function (k) { t[k] = by[t.s][k]; }); });
      st.data.times = data.times; st.data.top = Math.max(st.data.top, data.top);
      st.slider.max = data.times.length; st.go(st.playing ? st.step : data.times.length); st.flat();
      return;
    }
    if (st) TDR.destroy(root);
    st = root.__tdr = { data: data, root: root, step: data.times.length, playing: 0 };
    root.textContent = '';
    root.setAttribute('role', 'group');
    root.setAttribute('aria-label', opts.label || 'Map of the day\'s changes');
    var stage = el('div', 'rl-stage', root), still = el('div', 'nd-still rl-flat', stage);
    var bar = el('div', 'rl-bar', root), read = el('p', 'rl-read', bar), ctl = el('div', 'rl-ctl', bar);
    var play = el('button', 'rl-play', ctl, 'Replay the day'); play.type = 'button';
    var slider = st.slider = el('input', 'rl-slider', ctl); slider.type = 'range'; slider.min = 0; slider.max = data.times.length;
    slider.value = data.times.length; slider.setAttribute('aria-label', 'Time of day');
    var stamp = el('span', 'rl-time', ctl);
    ctl.hidden = data.times.length < 3;
    st.hint = 'The flat ground is the previous close: gains rise, losses sink. ' + data.note + '. Click a tile for its chart.';

    st.flat = function () {                          // the flat map: links, also the no-WebGL version
      var w = stage.clientWidth || 600, h = stage.clientHeight || 320;
      squarify(data.tiles, 0, 0, w, h);
      still.textContent = '';
      data.tiles.forEach(function (t) {
        var p = at(t, st.time()), a = el('a', 'rl-tile ' + (p > 0.00005 ? 'up' : p < -0.00005 ? 'down' : ''), still);
        a.href = '#chart/' + encodeURIComponent(t.s);
        a.style.cssText = 'left:' + t.x + 'px;top:' + t.y + 'px;width:' + (t.w - 3) + 'px;height:' + (t.h - 3) + 'px;--k:' + Math.round(12 + heat(p) * 34) + '%';
        a.title = t.s + ' ' + t.n + ' ' + pct(p);
        if (t.w > 40 && t.h > 20) el('b', '', a, t.s);
        if (t.w > 52 && t.h > 38) el('span', '', a, pct(p));
      });
    };
    st.time = function () { return st.step >= data.times.length ? null : data.times[st.step]; };
    st.say = function (t) {
      if (!t) { read.textContent = st.hint; return; }
      var p = at(t, st.time());
      read.textContent = '';
      el('b', '', read, t.s); read.appendChild(document.createTextNode(' ' + t.n + '  '));
      el('span', 'rl-num ' + (p > 0 ? 't-up' : p < 0 ? 't-down' : ''), read, (st.time() === null ? t.l + (t.c ? ' ' + t.c : '') + '  ' : '') + pct(p));
      read.appendChild(document.createTextNode((t.z_s ? '  ·  ' + t.z_s : '') + (st.time() === null && t.a ? '  ·  price ' + (/^\d+ \w+,/.test(t.a) ? 'from ' : '') + t.a : '')));
    };
    st.go = function (i) {
      st.step = Math.max(0, Math.min(data.times.length, i));
      slider.value = st.step;
      var t = st.time();
      stamp.textContent = t === null ? 'Latest prices' : when(t);
      slider.setAttribute('aria-valuetext', stamp.textContent);
      if (st.apply) st.apply();
      if (!stage.classList.contains('nd-on')) st.flat();
      st.say(st.hover);
    };
    function stop() { clearInterval(st.playing); st.playing = 0; play.textContent = 'Replay the day'; }
    st.stop = stop;
    st.replay = function () {
      if (st.playing) { stop(); st.go(data.times.length); return; }
      play.textContent = 'Stop';
      st.go(0);
      st.playing = setInterval(function () {
        if (!root.isConnected) return TDR.destroy(root);
        if (st.step >= data.times.length) return stop();
        st.go(st.step + 1);
      }, Math.max(110, 6500 / data.times.length));
    };
    play.addEventListener('click', st.replay);
    slider.addEventListener('input', function () { if (st.playing) stop(); st.go(+slider.value); });
    st.flat(); st.go(data.times.length);
    st.ro = new ResizeObserver(function () { if (!stage.classList.contains('nd-on')) st.flat(); });
    st.ro.observe(stage);
    if (window.ND) scene(st, stage, still, opts);
  };

  TDR.destroy = function (root) {
    var st = root.__tdr;
    if (!st) return;
    root.__tdr = null;
    if (st.stop) st.stop();
    if (st.ro) st.ro.disconnect();
    if (st.mo) st.mo.disconnect();
    if (st.stage) st.stage.dispose();
    root.textContent = '';
  };

  /* ------------------------------------------------------------------------------------------------ the 3D version */
  function scene(st, stage, still, opts) {
    var data = st.data;
    st.stage = ND.stage(stage, { fov: 17, camera: [0, 12, 9], look: [0, 0, 0], build: function (ctx) {
      var T = ctx.THREE, S = ctx.scene, R = ctx.renderer, cam = ctx.camera, tiles = [], pal = {}, dirty = 3, t0 = 0;
      var aspect = Math.max(0.9, Math.min(3.4, stage.clientWidth / Math.max(1, stage.clientHeight)));
      var D = 7, W = D * aspect * 0.9, HIGH = ctx.small ? 0.72 : 0.9, DEEP = HIGH + 0.35;
      R.shadowMap.enabled = true; R.shadowMap.type = T.PCFSoftShadowMap; R.shadowMap.autoUpdate = false;
      S.add(new T.HemisphereLight(0xfff4e2, 0x20242c, 1.15));
      var key = new T.DirectionalLight(0xfff1dc, 2.5); key.position.set(-W * 0.45, 9, -4.5); key.castShadow = true;
      key.shadow.mapSize.set(ctx.small ? 1024 : 2048, ctx.small ? 1024 : 2048);
      var c = key.shadow.camera; c.left = -W * 0.75; c.right = W * 0.75; c.top = D; c.bottom = -D; c.far = 30; key.shadow.normalBias = 0.03; key.shadow.radius = 4;
      S.add(key);
      var fill = new T.DirectionalLight(0xcfe0ff, 0.7); fill.position.set(W * 0.5, 6, 7); S.add(fill);
      var world = new T.Group(); S.add(world);

      function slab(w, d, r, deep, bevel, hole) {   // a rounded plate lying flat, its top at y = 0
        function path(P, w2, d2, rr) {
          var x = -w2 / 2, y = -d2 / 2;
          P.moveTo(x + rr, y); P.lineTo(x + w2 - rr, y); P.quadraticCurveTo(x + w2, y, x + w2, y + rr);
          P.lineTo(x + w2, y + d2 - rr); P.quadraticCurveTo(x + w2, y + d2, x + w2 - rr, y + d2);
          P.lineTo(x + rr, y + d2); P.quadraticCurveTo(x, y + d2, x, y + d2 - rr); P.lineTo(x, y + rr); P.quadraticCurveTo(x, y, x + rr, y);
          return P;
        }
        var shape = path(new T.Shape(), w - bevel * 2, d - bevel * 2, r);
        if (hole) shape.holes.push(path(new T.Path(), hole[0] + bevel * 2, hole[1] + bevel * 2, r));
        var g = new T.ExtrudeGeometry(shape, { depth: deep, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 2, curveSegments: 4 });
        g.rotateX(-Math.PI / 2); g.translate(0, -deep - bevel, 0);
        return g;
      }
      squarify(data.tiles, -W / 2, -D / 2, W, D);
      var lines = [];
      data.tiles.forEach(function (d) {
        var w = Math.max(0.12, d.w - GAP), h = Math.max(0.12, d.h - GAP), g = new T.Group();
        var body = new T.Mesh(slab(w, h, Math.min(0.06, w / 6, h / 6), DEEP + HIGH, Math.min(0.035, w / 8, h / 8)), new T.MeshStandardMaterial({ roughness: 0.62, metalness: 0.08 }));
        body.castShadow = body.receiveShadow = true;
        var cv = document.createElement('canvas'), px = ctx.small ? 90 : 120;
        cv.width = Math.max(16, Math.round(w * px)); cv.height = Math.max(16, Math.round(h * px));
        var tex = new T.CanvasTexture(cv); tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 8; tex.generateMipmaps = false; tex.minFilter = T.LinearFilter;
        var top = new T.Mesh(new T.PlaneGeometry(w - 0.07, h - 0.07), new T.MeshStandardMaterial({ map: tex, transparent: true, roughness: 0.7 }));
        top.rotation.x = -Math.PI / 2; top.position.y = 0.004; top.receiveShadow = true;
        g.add(body, top); g.position.set(d.x + d.w / 2, 0, d.y + d.h / 2);
        world.add(g);
        var o = { d: d, g: g, body: body, cv: cv, tex: tex, y: 0, to: 0, v: 0, p: null, lift: 0 };
        body.userData.o = top.userData.o = o; ctx.pickables.push(body, top); tiles.push(o);
        var x0 = d.x + 0.012, x1 = d.x + d.w - 0.012, z0 = d.y + 0.012, z1 = d.y + d.h - 0.012;
        lines.push(x0, 0, z0, x1, 0, z0, x1, 0, z0, x1, 0, z1, x1, 0, z1, x0, 0, z1, x0, 0, z1, x0, 0, z0);
      });
      var rim = new T.Mesh(slab(W + 0.9, D + 0.9, 0.12, DEEP + 0.3, 0.05, [W + 0.02, D + 0.02]), new T.MeshStandardMaterial({ roughness: 0.8, metalness: 0.15 }));
      rim.castShadow = rim.receiveShadow = true; world.add(rim);
      var lg = new T.BufferGeometry(); lg.setAttribute('position', new T.Float32BufferAttribute(lines, 3));
      var ground = new T.LineSegments(lg, new T.LineBasicMaterial({ transparent: true, opacity: 0.85 })); world.add(ground);

      function colours() {
        ['up:--c-up', 'down:--c-down', 'ink:--c-ink', 'flat:--c-surface-2', 'line:--c-line', 'amber:--c-amber', 'surface:--c-surface'].forEach(function (k) {
          var q = k.split(':'); pal[q[0]] = ctx.color(q[1], '#888');
        });
        pal.dark = pal.surface.getHSL({}).l < 0.4;
        rim.material.color.copy(pal.dark ? pal.flat : pal.line);
        ground.material.color.copy(pal.amber);
        tiles.forEach(function (o) { o.p = null; });
      }
      function paint(o, p) {
        if (o.p !== null && Math.abs(o.p - p) < 0.00005) return;
        o.p = p;
        var flat = Math.abs(p) < 0.00005, base = pal.flat.clone();
        if (!pal.dark) base.lerp(pal.surface, 0.4);
        if (!flat) base.lerp(p > 0 ? pal.up : pal.down, (pal.dark ? 0.16 : 0.3) + heat(p) * (pal.dark ? 0.55 : 0.6));
        o.body.material.color.copy(base);
        var g = o.cv.getContext('2d'), w = o.cv.width, h = o.cv.height;
        g.clearRect(0, 0, w, h);
        g.fillStyle = pal.dark ? '#ffffff' : '#0c0d0f';
        g.textAlign = 'center'; g.textBaseline = 'middle';
        var name = o.d.s, fs = Math.min(w * 0.86 / (name.length * 0.62), h * 0.42, 74), two = h > fs * 2 && w > 70;
        if (!two) fs = Math.min(w * 0.88 / (name.length * 0.62), h * 0.72, 74);
        g.font = '700 ' + fs + 'px "IBM Plex Mono", monospace';
        g.fillText(name, w / 2, two ? h / 2 - fs * 0.34 : h / 2);
        if (two) {
          var ps = pct(p), f2 = Math.min(w * 0.84 / (ps.length * 0.62), fs * 0.66);
          g.font = '600 ' + f2 + 'px "IBM Plex Mono", monospace';
          g.fillText(ps, w / 2, h / 2 + fs * 0.52);
        }
        o.tex.needsUpdate = true;
      }
      st.apply = function () {
        var t = st.time();
        tiles.forEach(function (o) {
          var p = at(o.d, t);
          o.to = Math.max(-1, Math.min(1, p / data.top)) * HIGH;
          paint(o, p);
          if (ctx.still) o.y = o.to;
        });
        dirty = 3;
        if (st.stage) st.stage.redraw();
      };
      function fit() {                                  // the closest camera that shows the whole plate
        var pitch = ctx.small ? 1.22 : 1.14, dir = new T.Vector3(0, Math.sin(pitch), Math.cos(pitch)), lo = 8, hi = 95, v = new T.Vector3();
        var X = W / 2 + 0.5, Z = D / 2 + 0.5;
        for (var i = 0; i < 22; i++) {
          var mid = (lo + hi) / 2, out = false;
          cam.position.copy(dir).multiplyScalar(mid); cam.lookAt(0, -0.05, 0.1); cam.updateMatrixWorld();
          [[-X, 0, -Z], [X, 0, -Z], [-X, 0, Z], [X, 0, Z], [-X + 0.5, HIGH, -Z + 0.5], [X - 0.5, HIGH, -Z + 0.5], [X, -DEEP, Z], [-X, -DEEP, Z]].forEach(function (q) {
            v.set(q[0], q[1], q[2]).project(cam);
            if (Math.abs(v.x) > 0.985 || Math.abs(v.y) > 0.975) out = true;
          });
          if (out) lo = mid; else hi = mid;
        }
        dirty = 3;
      }
      colours(); st.apply();
      if (document.fonts && document.fonts.load) document.fonts.load('700 40px "IBM Plex Mono"').then(function () { tiles.forEach(function (o) { o.p = null; }); st.apply(); }, function () {});
      st.mo = new MutationObserver(function () { setTimeout(function () { colours(); st.apply(); }, 40); });
      st.mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class'] });
      still.setAttribute('inert', '');                  // the canvas takes over; the page's lists hold the same links
      var ray = new T.Raycaster(), over = null;
      function hover(o) {
        if (over === o) return;
        over = o; st.hover = o ? o.d : null; st.say(st.hover);
        stage.style.cursor = o ? 'pointer' : '';
        tiles.forEach(function (x) { x.body.material.emissive.copy(pal.amber); x.body.material.emissiveIntensity = x === o ? 0.22 : 0; });
        if (st.stage) st.stage.redraw();
      }
      function aim(e) {
        var b = stage.getBoundingClientRect();
        ray.setFromCamera(new T.Vector2((e.clientX - b.left) / b.width * 2 - 1, -(e.clientY - b.top) / b.height * 2 + 1), cam);
        var hit = ray.intersectObjects(ctx.pickables, false)[0];
        hover(hit ? hit.object.userData.o : null);
      }
      stage.addEventListener('pointermove', aim);
      stage.addEventListener('pointerleave', function () { hover(null); });
      if (opts.autoplay && !ctx.still && data.times.length > 2) setTimeout(function () { if (st.root.isConnected && !st.playing) st.replay(); }, 700);
      return {
        frame: function (t, dt) {
          if (!t0) t0 = t;
          tiles.forEach(function (o, i) {
            if (!ctx.still && t - t0 < i * 0.012) return;
            var a = (o.to - o.y) * 70 - o.v * 13;       // a well-damped spring
            if (ctx.still) { o.y = o.to; } else { o.v += a * dt; o.y += o.v * dt; }
            if (Math.abs(o.g.position.y - o.y) > 0.0008) { o.g.position.y = o.y; dirty = 2; }
          });
          if (!ctx.still) world.rotation.y = Math.sin((t - t0) * 0.22) * 0.022;
          if (dirty > 0) { R.shadowMap.needsUpdate = true; dirty--; }
        },
        resize: fit,
        pick: function (m) { var o = m.userData.o; if (o) window.location.hash = '#chart/' + encodeURIComponent(o.d.s); }
      };
    } });
  }
})();
