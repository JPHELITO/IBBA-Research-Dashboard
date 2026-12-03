/* ═══════════════════════════════════════════════════════════════════════════════
   company-hub.js — peças comuns do Coverage e da página da empresa (window.IBBAHub). Company Hub, etapa 3.

   1. Formatos, logos, gráficos em SVG (sem biblioteca), o quadro padrão: selo de fonte, "What it shows / How to
      read", Copy · Excel · PNG. Veio do protótipo aprovado em 03/12/2026.
   2. Os DADOS (fim do arquivo): login e portão (admin, ou a chave `company_hub`), a camada da casa — só os
      indicadores do Stock Guide, pela MESMA conta da comp table (SG.deriveComps) — e o pacote do regulador de cada
      empresa (/company-data/<co>.json, fato público gerado por _shared/company_spine.py).
   Número de modelo NUNCA mora aqui nem no repositório: vem do banco, com o portão de sempre.
   ═══════════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';
  var P = window.IBBAHub = window.IBBAHub || {};

  P.esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  P.num = function (v, d) { if (v == null || isNaN(v)) return '—'; return v.toLocaleString('en-US', { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }); };
  P.pct = function (v, d) { if (v == null || isNaN(v)) return '—'; if (Math.abs(v) < 0.05) v = 0; return (v > 0 ? '+' : '') + v.toFixed(d == null ? 1 : d) + '%'; };
  P.pp = function (v) { if (v == null || isNaN(v)) return '—'; if (Math.abs(v) < 0.05) v = 0; return (v > 0 ? '+' : '') + v.toFixed(1) + ' p.p.'; };
  P.x = function (v) { return v == null || isNaN(v) ? '—' : v.toFixed(1) + 'x'; };
  P.cls = function (v) { return v > 0.05 ? 'up' : (v < -0.05 ? 'dn' : 'fl'); };
  P.logo = function (tk, full) {
    var a = window.IBBALogo(tk, { full: !!full }), b = window.IBBALogo(tk, { full: !!full, dark: true });
    if (!a) return '<span class="lg"></span>';
    return '<span class="lg"><img class="l" src="' + a + '" alt=""><img class="d" src="' + (b || a) + '" alt=""></span>';
  };
  P.url = function (co, tab, extra) { return '/company.html?c=' + co + (tab ? '&t=' + tab : '') + (extra || ''); };
  P.take = function (t) { return '<span class="tk ' + (t === '+' ? 'p' : (t === '-' ? 'm' : 'e')) + '">' + (t === '-' ? '−' : t) + '</span>'; };

  var tt;
  P.toast = function (m) { var t = document.getElementById('toast'); if (!t) { t = document.createElement('div'); t.id = 'toast'; t.className = 'toast'; document.body.appendChild(t); } t.textContent = m; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(function () { t.classList.remove('on'); }, 1800); };

  P.spark = function (v, h, color) {
    var w = 120, mn = Math.min.apply(null, v), mx = Math.max.apply(null, v), r = (mx - mn) || 1, n = v.length;
    var pts = v.map(function (y, i) { return (i / (n - 1) * (w - 2) + 1).toFixed(1) + ',' + (h - 2 - (y - mn) / r * (h - 4)).toFixed(1); });
    return '<svg viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" style="width:100%;height:' + h + 'px;display:block"><polyline points="' + pts.join(' ') +
      '" fill="none" style="stroke:' + color + '" stroke-width="1.6" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>';
  };

  /* ── gráfico ── o = {labels, series:[{name, kind:'bar'|'line'|'area'|'band'|'hline', values|lo,hi|y, color, colors, dash, fmt}], h, fmt, tick, zero, partial} */
  function nice(min, max, n) {
    var span = (max - min) || 1, raw = span / n, step = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10)), e = raw / step;
    step *= e <= 1 ? 1 : (e <= 2 ? 2 : (e <= 5 ? 5 : 10));
    var lo = Math.floor(min / step + 1e-9) * step, hi = Math.ceil(max / step - 1e-9) * step, t = [];
    for (var v = lo; v <= hi + step * 0.5; v += step) t.push(Math.abs(v) < step * 1e-6 ? 0 : v);
    return t;
  }
  var CHARTS = [];
  P.chart = function (host, o) {
    host.classList.add('chart');
    function draw() {
      var W = Math.max(240, host.clientWidth), H = o.h || 250, m = { l: o.l || 46, r: 14, t: 12, b: 22 }, i;
      var n = o.labels.length, ser = o.series, all = [];
      ser.forEach(function (z) {
        if (z.kind === 'band') all = all.concat(z.lo, z.hi); else if (z.kind === 'hline') all.push(z.y);
        else z.values.forEach(function (v) { if (v != null && !isNaN(v)) all.push(v); });
      });
      var mn = Math.min.apply(null, all), mx = Math.max.apply(null, all);
      var hasBar = ser.some(function (z) { return z.kind === 'bar'; });
      if (hasBar || o.zero) { mn = Math.min(mn, 0); mx = Math.max(mx, 0); }
      var pad = ((mx - mn) || Math.abs(mx) || 1) * 0.07; if (mn !== 0) mn -= pad; if (mx !== 0) mx += pad;
      var T = nice(mn, mx, 4); mn = T[0]; mx = T[T.length - 1];
      var iw = W - m.l - m.r, ih = H - m.t - m.b, bw = iw / n;
      function X(k) { return hasBar ? m.l + bw * (k + 0.5) : m.l + (n === 1 ? iw / 2 : iw * k / (n - 1)); }
      function Y(v) { return m.t + ih * (1 - (v - mn) / ((mx - mn) || 1)); }
      var dec = (mx - mn) < 8 ? 1 : 0, f = o.fmt || function (v) { return P.num(v, dec); }, tick = o.tick || f;
      var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" height="' + H + '">';
      T.forEach(function (t) {
        var y = Y(t).toFixed(1);
        s += '<line x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + y + '" y2="' + y + '" style="stroke:' + (t === 0 ? 'var(--line)' : 'var(--grid)') + '" stroke-width="1"/>' +
          '<text x="' + (m.l - 8) + '" y="' + (+y + 3.5) + '" text-anchor="end">' + tick(t) + '</text>';
      });
      var every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(iw / (o.lw || 50)))));
      for (i = 0; i < n; i++) if ((n - 1 - i) % every === 0) s += '<text x="' + X(i).toFixed(1) + '" y="' + (H - 5) + '" text-anchor="middle">' + P.esc(o.labels[i]) + '</text>';
      var bars = ser.filter(function (z) { return z.kind === 'bar'; }), gw = Math.min(bw * 0.74, 48), each = gw / Math.max(1, bars.length);
      ser.forEach(function (z) {
        var d, v, y;
        if (z.kind === 'band') {
          d = ''; for (i = 0; i < n; i++) d += (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(z.hi[i]).toFixed(1);
          for (i = n - 1; i >= 0; i--) d += 'L' + X(i).toFixed(1) + ' ' + Y(z.lo[i]).toFixed(1);
          s += '<path d="' + d + 'Z" style="fill:' + z.color + '" opacity="' + (z.op || 0.1) + '"/>';
        } else if (z.kind === 'hline') {
          y = Y(z.y).toFixed(1);
          s += '<line x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + y + '" y2="' + y + '" style="stroke:' + z.color + '" stroke-width="1.5" stroke-dasharray="' + (z.dash || '6 4') + '"/>' +
            (z.label ? '<text class="halo" x="' + (W - m.r) + '" y="' + (+y - 6) + '" text-anchor="end" style="fill:' + z.color + ';font-weight:800">' + P.esc(z.label) + '</text>' : '');
        } else if (z.kind === 'bar') {
          var bi = bars.indexOf(z);
          for (i = 0; i < n; i++) {
            v = z.values[i]; if (v == null || isNaN(v)) continue;
            var x = X(i) - gw / 2 + each * bi, y0 = Y(0), y1 = Y(v);
            s += '<rect x="' + (x + 0.5).toFixed(1) + '" y="' + Math.min(y0, y1).toFixed(1) + '" width="' + Math.max(1, each - 1).toFixed(1) + '" height="' + Math.max(1, Math.abs(y1 - y0)).toFixed(1) +
              '" rx="2" style="fill:' + (z.colors ? z.colors[i] : z.color) + '" opacity="' + (o.partial === i ? 0.42 : 1) + '"/>';
          }
        } else {
          d = ''; var on = false, first = null, last = null;
          for (i = 0; i < n; i++) { v = z.values[i]; if (v == null || isNaN(v)) continue; d += (on ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); on = true; if (first === null) first = i; last = i; }
          if (z.kind === 'area' && first !== null) s += '<path d="' + d + 'L' + X(last).toFixed(1) + ' ' + (m.t + ih) + 'L' + X(first).toFixed(1) + ' ' + (m.t + ih) + 'Z" style="fill:' + z.color + '" opacity="0.08"/>';
          s += '<path d="' + d + '" fill="none" style="stroke:' + z.color + '" stroke-width="' + (z.w || 2) + '" stroke-linejoin="round" stroke-linecap="round"' + (z.dash ? ' stroke-dasharray="' + z.dash + '"' : '') + '/>';
        }
      });
      s += '<rect class="hb" x="0" y="' + m.t + '" width="0" height="' + ih + '" rx="4" style="fill:var(--ink)" opacity="0"/><g class="rings"></g></svg><div class="tip"></div>';
      host.innerHTML = s;
      var svg = host.querySelector('svg'), tip = host.querySelector('.tip'), hb = host.querySelector('.hb'), rings = host.querySelector('.rings');
      var shown = ser.filter(function (z) { return z.kind !== 'band' && z.kind !== 'hline'; });
      svg.onmousemove = function (e) {
        var r = svg.getBoundingClientRect(), px = e.clientX - r.left, k = hasBar ? Math.floor((px - m.l) / bw) : Math.round((px - m.l) / (iw || 1) * (n - 1));
        k = Math.max(0, Math.min(n - 1, k));
        var h = '<b>' + P.esc(o.labels[k]) + (o.partial === k ? ' · partial' : '') + '</b>';
        shown.forEach(function (z) { var v = z.values[k]; h += '<div><i style="background:' + (z.colors ? z.colors[k] : z.color) + '"></i>' + P.esc(z.name) + ': ' + (v == null || isNaN(v) ? '—' : (z.fmt || f)(v)) + '</div>'; });
        tip.innerHTML = h; tip.style.opacity = 1;
        var tx = X(k) + 14; if (tx + tip.offsetWidth > W - 4) tx = X(k) - 14 - tip.offsetWidth; tip.style.left = Math.max(2, tx) + 'px'; tip.style.top = (m.t + 6) + 'px';
        if (!hasBar) {   /* linha: faixa suave + anéis; barra: só a dica clássica */
          var bwid = Math.max(16, iw / Math.max(1, n - 1)); hb.setAttribute('x', X(k) - bwid / 2); hb.setAttribute('width', bwid); hb.setAttribute('opacity', 0.05);
          rings.innerHTML = shown.map(function (z) { var v = z.values[k]; return v == null || isNaN(v) ? '' : '<circle cx="' + X(k) + '" cy="' + Y(v) + '" r="4.5" style="fill:var(--card);stroke:' + z.color + '" stroke-width="2"/>'; }).join('');
        }
      };
      svg.onmouseleave = function () { tip.style.opacity = 0; hb.setAttribute('opacity', 0); rings.innerHTML = ''; };
    }
    host._draw = draw; CHARTS.push(host); draw();
  };
  var rz;
  window.addEventListener('resize', function () { clearTimeout(rz); rz = setTimeout(function () { CHARTS = CHARTS.filter(function (h) { return document.body.contains(h); }); CHARTS.forEach(function (h) { h._draw(); }); }, 120); });

  P.legend = function (items) { return '<div class="lgd">' + items.map(function (a) { return '<span><i style="background:' + a[1] + '"></i>' + P.esc(a[0]) + '</span>'; }).join('') + '</div>'; };

  /* ── quadro padrão ── o = {cls, title, seals:[texto | [texto,'or']], how:[shows, read], r2:html, data:{name, cols, rows}|fn, png, body:html|fn(el)} */
  P.blk = function (o) {
    var el = document.createElement('section'); el.className = 'blk ' + (o.cls || '');
    var tools = (o.data ? '<button data-a="copy" title="Copy the table behind this block">Copy</button><button data-a="xls" title="Download the table (opens in Excel)">Excel</button>' : '') + (o.png ? '<button data-a="png" title="Download the chart as an image">PNG</button>' : '');
    el.innerHTML = '<header><div><h3>' + P.esc(o.title) + '</h3><div class="seals">' + (o.seals || []).map(function (t) { return typeof t === 'string' ? '<span class="seal">' + P.esc(t) + '</span>' : '<span class="seal ' + t[1] + '">' + P.esc(t[0]) + '</span>'; }).join('') +
      '</div></div><div class="tools">' + tools + '</div></header><div class="body"></div>' +
      (o.how ? '<div class="how' + (o.r2 ? ' r2' : '') + '"><div><b>What it shows</b>' + o.how[0] + '</div><div><b>How to read</b>' + o.how[1] + '</div>' + (o.r2 || '') + '</div>' : '');
    var body = el.querySelector('.body');
    if (typeof o.body === 'string') body.innerHTML = o.body; else el._after = function () { o.body(body, el); };
    el.querySelector('.tools').onclick = function (e) {
      var a = e.target.getAttribute('data-a'); if (!a) return;
      var d = typeof o.data === 'function' ? o.data() : o.data;
      if (a === 'copy') copy(d); else if (a === 'xls') csv(d, o.title); else png(el, o.title);
    };
    return el;
  };
  P.mount = function (host, els) { els.forEach(function (e) { host.appendChild(e); }); els.forEach(function (e) { if (e._after) e._after(); var k = e.querySelectorAll ? e.querySelectorAll('.blk') : []; for (var i = 0; i < k.length; i++) if (k[i]._after) k[i]._after(); }); };
  /* tabela larga que rola de lado: abre no fim (o período mais novo), que é o que se quer ver primeiro no celular */
  P.toEnd = function (el) { var s = el.querySelectorAll('.scroll-x[data-end]'); for (var i = 0; i < s.length; i++) s[i].scrollLeft = s[i].scrollWidth; };
  P.row = function (cls, kids) { var d = document.createElement('div'); d.className = cls; kids.forEach(function (k) { d.appendChild(k); }); return d; };
  P.html = function (cls, h) { var d = document.createElement('div'); d.className = cls; d.innerHTML = h; return d; };

  function lines(d, sep) { return [d.cols].concat(d.rows).map(function (r) { return r.map(function (c) { c = c == null ? '' : String(c); return sep === ',' && /[",\n]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c; }).join(sep); }).join('\n'); }
  function copy(d) {
    var t = lines(d, '\t');
    function ok() { P.toast('Table copied — paste it into Excel'); }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(ok, fb); else fb();
    function fb() { var a = document.createElement('textarea'); a.value = t; document.body.appendChild(a); a.select(); try { document.execCommand('copy'); ok(); } catch (e) { P.toast('Copy is blocked in this browser'); } a.remove(); }
  }
  function slug(s) { return 'ibba_' + String(s).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''); }
  function save(blob, name) { var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000); }
  function csv(d, title) { save(new Blob(['﻿' + lines(d, ',')], { type: 'text/csv;charset=utf-8' }), slug(title) + '.csv'); P.toast('Table downloaded'); }
  function png(el, title) {
    var svg = el.querySelector('.chart svg'); if (!svg) { P.toast('No chart in this block'); return; }
    var c = svg.cloneNode(true), a = svg.querySelectorAll('*'), b = c.querySelectorAll('*'), i, cs;
    for (i = 0; i < a.length; i++) { cs = getComputedStyle(a[i]); b[i].setAttribute('style', 'fill:' + cs.fill + ';stroke:' + cs.stroke + ';stroke-width:' + cs.strokeWidth + ';paint-order:' + cs.paintOrder + ';font:600 10.5px Arial,sans-serif'); }
    var w = svg.clientWidth, h = svg.clientHeight, bg = getComputedStyle(el).backgroundColor;
    c.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); c.setAttribute('width', w); c.setAttribute('height', h);
    var img = new Image();
    img.onload = function () {
      var cv = document.createElement('canvas'); cv.width = w * 2; cv.height = h * 2; var g = cv.getContext('2d');
      g.fillStyle = (bg && bg !== 'rgba(0, 0, 0, 0)') ? bg : getComputedStyle(document.body).backgroundColor; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(img, 0, 0, cv.width, cv.height);
      cv.toBlob(function (bl) { save(bl, slug(title) + '.png'); P.toast('Chart downloaded'); });
    };
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(c));
  }

  P.csv = csv; P.copyTable = copy;

  /* ══ DADOS ══════════════════════════════════════════════════════════════════════════════════════════════════════
     Três fontes, cada uma com o seu dono:
       · quem é quem .......... company-registry.js (window.IBBACo), o cadastro único das 20;
       · camada da casa ....... Supabase, com o portão de sempre: get_stock_guide_comps / _config + quotes + câmbio,
                                 pela MESMA conta da comp table (SG.deriveComps) — preço, alvo, recomendação, múltiplos;
       · o que a empresa entregou .. /company-data/<co>.json (fato público do regulador; hoje as 9 da CVM).
     Testes e prévia local: `window.__COHUB_TEST__ = {role, flags, comps, config, quotes, fx, daily, index, packs,
     dictionary, search, houseDown}` definido ANTES deste arquivo → nada de rede, os dados entram prontos (`search` faz o papel do
     endereço; `houseDown` simula o Stock Guide fora do ar). */
  var SUPA_URL = 'https://mmhkqkpjrvyxovpihnio.supabase.co', SUPA_KEY = 'sb_publishable__0hsX4N8rRLNl-3DmGwCKw_p9mOkuxA';
  var T = window.__COHUB_TEST__ || null, sb = null, session = null;
  P.FLAG = 'company_hub';
  P.admin = false;
  /* o endereço: lido e reescrito por aqui (num quadro de teste o navegador não deixa trocar o endereço — segue sem) */
  P.query = function () { return new URLSearchParams(T && T.search != null ? T.search : location.search); };
  P.setUrl = function (u) { try { history.replaceState(null, '', u); } catch (e) {} };

  /* os 4 setores da comp table, na ordem dela; cada um junta os tipos do cadastro */
  P.SECTORS = [['mining', 'Mining', ['iron_ore', 'copper', 'gold']], ['rare', 'Rare Earths', ['rare_earths']], ['steel', 'Steel', ['steel']], ['pulp', 'Pulp & Paper', ['pulp_paper']]];
  P.TYPE = { iron_ore: 'Iron ore', copper: 'Copper', gold: 'Gold', steel: 'Steel', pulp_paper: 'Pulp & paper', rare_earths: 'Rare earths' };
  P.REG = { cvm: 'CVM', sec: 'SEC', sedar: 'SEDAR+', cmf: 'CMF', biva: 'BIVA', asx: 'ASX' };
  /* quem tem página no Quarterly (= os modelos trimestrais de quarterly-lib.js; o teste confere a lista). Link para lá só nessas:
     numa empresa que o Quarterly não tem, ele abriria a 1ª da lista — um botão que leva ao lugar errado. */
  P.QUARTERLY = ['vale', 'cmin', 'gmexico', 'scco', 'aura', 'csn', 'gerdau', 'ternium', 'usiminas', 'suzano', 'klabin', 'irani', 'cmpc', 'copec'];
  P.inQuarterly = function (co) { return P.QUARTERLY.indexOf(co) >= 0; };
  var CCY = { BRL: 'R$', USD: 'US$', CAD: 'C$', AUD: 'A$', MXN: 'MX$', CLP: 'CLP', EUR: '€', GBP: '£' };
  P.ccy = function (c) { return CCY[c] || c || ''; };
  P.RT = { OP: 'Outperform', MP: 'Market perform', UP: 'Underperform' };
  /* recomendação: a sigla como o analista gravou; só reconhece OP/MP/UP para a cor */
  P.rating = function (r, long) {
    if (r == null || r === '') return '<span class="rt none">—</span>';
    var k = String(r).trim().toUpperCase(); k = ({ OUTPERFORM: 'OP', 'MARKET PERFORM': 'MP', MARKETPERFORM: 'MP', UNDERPERFORM: 'UP' })[k] || k;
    return '<span class="rt ' + (P.RT[k] ? k : 'none') + '">' + P.esc(long && P.RT[k] ? P.RT[k] : (P.RT[k] ? k : r)) + '</span>';
  };
  P.qlabel = function (q) { var m = /^(\d{4})Q([1-4])$/.exec(q || ''); return m ? m[2] + 'Q' + m[1].slice(2) : (q || ''); };
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  P.date = function (iso) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? (+m[3]) + ' ' + MON[+m[2] - 1] + ' ' + m[1] : (iso || '—'); };
  P.secure = function (u) { return String(u || '').replace(/^http:\/\//i, 'https://'); };

  /* as 20 cobertas, na ordem do cadastro (= a da comp table) */
  P.companies = function () {
    var R = window.IBBACo;
    return R.list({ covered: true }).map(function (c) {
      var g = P.SECTORS.filter(function (s) { return s[2].indexOf(c.sector) >= 0; })[0] || P.SECTORS[0];
      return { co: c.co, name: c.name, tk: R.alias(c.co, 'sg') || c.co.toUpperCase(), group: g[0], sector: g[1], type: c.sector, typeLabel: P.TYPE[c.sector] || c.sector,
        regulator: c.regulator || null, order: c.order || 999 };
    });
  };

  function gate(id) { var g = document.getElementById('gate'), d = document.getElementById('denied'); if (g) g.hidden = true; if (d) d.hidden = id !== 'denied'; }
  function setCookie(s) { document.cookie = 'sb-access-token=' + s.access_token + '; path=/; SameSite=Lax; Secure'; }
  function rpc(name, args) { return sb.rpc(name, args || {}).then(function (r) { if (r.error) throw new Error(name + ': ' + r.error.message); return r.data; }); }
  function restGet(path) {
    return fetch(SUPA_URL + '/rest/v1/' + path, { headers: { apikey: SUPA_KEY, Authorization: 'Bearer ' + (session ? session.access_token : SUPA_KEY) } })
      .then(function (r) { if (!r.ok) throw new Error('REST ' + path.split('?')[0] + ' ' + r.status); return r.json(); });
  }

  /* login + portão. Resolve com true quando a página pode abrir; false quando mandou embora (login) ou negou. */
  P.boot = function () {
    function decide(role, flags) {
      P.admin = role === 'admin';
      var f = (flags || []).filter(function (x) { return x.key === P.FLAG; })[0], on = !!(f && f.enabled);
      try { localStorage.setItem('ibba_cohub_on', on ? '1' : '0'); } catch (e) {}
      try { if (window.__gnavCohub) window.__gnavCohub(P.admin || on); } catch (e) {}   // o item Coverage do menu, sem esperar a próxima página
      if (!P.admin && !on) { gate('denied'); return false; }
      return true;
    }
    if (T) return Promise.resolve(decide(T.role, T.flags));
    window.sbAuth = sb = window.supabase.createClient(SUPA_URL, SUPA_KEY, { auth: { storage: window.sessionStorage } });
    return sb.auth.getSession().then(function (r) {
      session = r.data && r.data.session;
      if (!session) { window.location.replace('/login.html'); return false; }
      setCookie(session);
      sb.auth.onAuthStateChange(function (ev, s) {
        if (s && s.access_token) { session = s; setCookie(s); }
        else if (ev === 'SIGNED_OUT') { document.cookie = 'sb-access-token=; Max-Age=0; Path=/'; window.location.replace('/login.html'); }
      });
      /* papel e áreas ligadas juntos; sem o papel as áreas não contam (regra das outras páginas) */
      return Promise.all([rpc('get_my_role').then(function (v) { return { ok: 1, v: v }; }, function () { return { ok: 0 }; }),
        rpc('get_dashboard_flags').then(function (v) { return { ok: 1, v: v }; }, function () { return { ok: 0 }; })]).then(function (a) {
        try { if (window.IBBACo && window.IBBACo.refresh) window.IBBACo.refresh(sb); } catch (e) {}
        return decide(a[0].ok ? a[0].v : null, a[0].ok && a[1].ok ? a[1].v : []);
      });
    });
  };
  P.open = function () { gate('app'); var a = document.getElementById('app'); if (a) a.hidden = false; };
  P.fail = function (e) {
    var g = document.getElementById('gate'); if (!g) return;
    g.hidden = false; g.innerHTML = '<div style="font-size:30px">⚠️</div><div><b>Failed to load</b></div><div style="max-width:420px">' + P.esc(String(e && e.message || e)) + '</div><a class="hbtn" href="/index.html">← Back to home</a>';
  };

  /* ── camada da casa: só os indicadores do Stock Guide, na conta da comp table ── */
  function fxOf(rows) { var fx = {}; (rows || []).forEach(function (r) { var m = /^USD_([A-Z]{3})$/.exec(r.code || ''), v = window.SG.toNumOrNull(r.value); if (m && v != null && v > 0) fx[m[1]] = v; }); return fx; }
  function tries(r) {
    var out = []; [r.yahoo_symbol, r.is_visible ? r.ticker : null].forEach(function (c) { if (!c) return; out.push(c, window.SG.shortTicker(c)); if (!/\./.test(c)) out.push(c + '.SA'); });
    return out;
  }
  function build(comps, cfg, quotes, fx) {
    var SG = window.SG, n = SG.toNumOrNull, price = {}, chg = {}, raw = {}, upd = null;
    /* Aura: a linha do Stock Guide é a AUGO (Nasdaq, US$), não o BDR — mesma normalização da comp table */
    comps.forEach(function (c) { if (c && (c.ticker === 'AUGO' || c.ticker === 'AURA33')) { c.yahoo_symbol = 'AUGO'; c.trade_ccy = 'USD'; c.base_ccy = 'USD'; c.fx_to_base = 1; c.fx_to_usd = 1; } });
    (quotes || []).forEach(function (r) {
      var p = n(r.price), d = n(r.change_pct), k = SG.shortTicker(r.ticker);
      price[r.ticker] = p; price[k] = p; chg[r.ticker] = d; chg[k] = d; raw[r.ticker] = r.ticker; if (raw[k] == null) raw[k] = r.ticker;
      if (r.updated_at) { var t = Date.parse(r.updated_at); if (!isNaN(t) && (upd == null || t > upd)) upd = t; }
    });
    var by = {};
    SG.deriveComps(comps, price, fx || {}).forEach(function (r) {
      var co = window.IBBACo.of(r.ticker); if (!co) return;
      var ks = tries(r), i, d = null, sym = null;
      for (i = 0; i < ks.length; i++) if (price[ks[i]] != null) { d = chg[ks[i]]; sym = raw[ks[i]]; break; }
      by[co] = { tk: r.ticker, rating: r.recommendation, target: r.target_price, price: r.livePrice, chg: d, sym: sym,
        upside: r.upsidePct == null ? null : r.upsidePct * 100, ccy: P.ccy(r.trade_ccy), base: P.ccy(r.base_ccy || r.trade_ccy), mcapUsd: r.marketCapUsd,
        ev1: r.evEbitdaY1, ev2: r.evEbitdaY2, lev1: r.ndEbitdaY1, lev2: r.ndEbitdaY2, pce1: r.pceY1, pce2: r.pceY2, dy1: r.divYieldY1, dy2: r.divYieldY2,
        updated: r.last_update || null, model: r.model_url || null };
    });
    return { ok: true, by: by, y1: (cfg && cfg.y1_label) || 'Y1', y2: (cfg && cfg.y2_label) || 'Y2', quotesAt: upd };
  }
  var _house = null;
  P.house = function () {
    if (_house) return _house;
    if (T) return (_house = Promise.resolve(T.houseDown ? { ok: false, by: {}, y1: 'Y1', y2: 'Y2', quotesAt: null, error: 'test' } : build(T.comps || [], T.config || null, T.quotes || [], T.fx || {})));
    _house = Promise.all([rpc('get_stock_guide_comps'), rpc('get_stock_guide_config').catch(function () { return null; })]).then(function (a) {
      var comps = a[0] || [], cfg = (a[1] && a[1][0]) || null, cand = {};
      comps.forEach(function (c) { if (c && (c.ticker === 'AUGO' || c.ticker === 'AURA33')) c.yahoo_symbol = 'AUGO'; var s = c.yahoo_symbol || (c.is_visible ? c.ticker : null); if (!s) return; cand[s] = 1; if (!/\./.test(s)) cand[s + '.SA'] = 1; });
      var syms = Object.keys(cand);
      return Promise.all([
        syms.length ? restGet('quotes?select=ticker,price,change_pct,updated_at&ticker=in.(' + syms.map(function (s) { return '"' + s + '"'; }).join(',') + ')').catch(function () { return []; }) : [],
        restGet('macro_indicators?select=code,value&code=like.USD_*').catch(function () { return []; })
      ]).then(function (b) { return build(comps, cfg, b[0], fxOf(b[1])); });
    }).catch(function (e) { if (window.console) console.warn('stock guide layer', e); return { ok: false, by: {}, y1: 'Y1', y2: 'Y2', quotesAt: null, error: String(e && e.message || e) }; });
    return _house;
  };

  /* preço dos últimos 12 meses (a série leve da tabela de cotações, ~4 KB por papel): um pedido só para os papéis
     que faltam, e a resposta fica guardada por 1 hora nesta aba — trocar de empresa não baixa de novo */
  function cleanDaily(d) {
    if (!Array.isArray(d) || !d.length || !d[0]) return [];
    var ms = d[0][0] > 1e11 ? 1 : 1000, ini = Date.now() - 366 * 86400000;
    return d.filter(function (p) { return p && isFinite(p[1]) && p[1] > 0 && p[0] * ms >= ini; }).map(function (p) { return [p[0] * ms, +p[1]]; });
  }
  P.dailyMany = function (syms) {
    var out = {}, miss = [];
    (syms || []).forEach(function (s) {
      if (!s || out[s] || miss.indexOf(s) >= 0) return;
      if (T) { out[s] = cleanDaily((T.daily || {})[s]); return; }
      try { var c = JSON.parse(sessionStorage.getItem('cohub_px_' + s) || 'null'); if (c && Date.now() - c.t < 3600000) { out[s] = c.d; return; } } catch (e) {}
      miss.push(s);
    });
    if (!miss.length) return Promise.resolve(out);
    return restGet('quotes?select=ticker,daily&ticker=in.(' + miss.map(function (s) { return '"' + s + '"'; }).join(',') + ')').then(function (rows) {
      (rows || []).forEach(function (r) {
        var d = cleanDaily(r.daily); out[r.ticker] = d;
        try { sessionStorage.setItem('cohub_px_' + r.ticker, JSON.stringify({ t: Date.now(), d: d })); } catch (e) {}
      });
      return out;
    }).catch(function () { return out; });
  };
  P.daily = function (sym) { return P.dailyMany([sym]).then(function (m) { return m[sym] || []; }); };

  /* ── o que a empresa entregou ao regulador: arquivos estáticos, um por empresa ── */
  var _files = {};
  function file(name) {
    if (!_files[name]) _files[name] = fetch('/company-data/' + name + '.json', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    return _files[name];
  }
  P.index = function () { return T ? Promise.resolve(T.index || { companies: {} }) : file('index').then(function (x) { return x || { companies: {} }; }); };
  P.pack = function (co) { return T ? Promise.resolve((T.packs || {})[co] || null) : file(co); };
  P.dictionary = function () { return T ? Promise.resolve(T.dictionary || []) : file('dictionary').then(function (x) { return x || []; }); };
})();
