/* ═══════════════════════════════════════════════════════════════════════════════
   company-page.js — ANDAR 2 do Company Hub: a página de UMA empresa (company.html?c=vale&t=results).
   Etapa 3 (v1, só admin). O que é de verdade aqui:
     · cabeçalho, Overview e Valuation ... a camada da casa: preço, alvo, upside, recomendação e os múltiplos do
       Stock Guide, pela conta da comp table (company-hub.js → SG.deriveComps);
     · Results ............................ o que a empresa entregou ao regulador, nas MESMAS linhas para todas
       (/company-data/<co>.json; hoje as 9 brasileiras, CVM 2010→). EBITDA = EBIT + D&A, a conta contábil.
   O que ainda mora nas páginas de hoje (Operations, Sensitivity, Market, News & events) abre um quadro que diz o
   que vai ser e leva, com link de verdade, para onde o conteúdo está agora. Empresa sem leitor de regulador ainda
   (as 11 de fora) = vazio honesto em Results. Nenhum número de modelo além dos indicadores do Stock Guide.
   ═══════════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';
  var P = window.IBBAHub, app = document.getElementById('app'), q = P.query();
  var ALL = [], c = null, H = { ok: false, by: {} }, h = {}, IX = { companies: {} }, pk = null, DICT = {};
  var Q = [], L = -1, M = {}, U = '', REGN = '', REG = '', FILED = '';
  var TABS = [['overview', 'Overview', 'Where do we stand?', 'The company on one screen.'],
    ['results', 'Results', 'What did the company deliver?', 'The statements as filed with the regulator — the same lines for every company.'],
    ['operations', 'Operations', 'What moves the number?', 'Volumes, realized prices and unit costs behind the margin.'],
    ['valuation', 'Valuation', 'Is it cheap?', 'Our Stock Guide indicators at today\'s price.'],
    ['sensitivity', 'Sensitivity', 'What if the commodity moves?', 'The sensitivity tables of the Stock Guide.'],
    ['market', 'Market', 'How did the stock do and who trades it?', 'Price against the home index, liquidity and positioning.'],
    ['news', 'News & events', 'What came out and what comes next?', 'Headlines with our take, the calendar and the filings.']];
  var st = { t: q.get('t') || 'overview', m: q.get('m') || 'rev', per: 'q', ch: 'bar', stmt: 'is', rng: '5' };
  var MET = [['rev', 'Revenue'], ['ebitda', 'EBITDA'], ['mg', 'EBITDA margin'], ['ni', 'Net income'], ['cfo', 'Operating cash flow'], ['capex', 'Capex'], ['fcf', 'Free cash flow'], ['nd', 'Net debt'], ['lev', 'Net debt / EBITDA']];
  var KEY = { rev: 'net_revenue', ebitda: 'ebitda', ni: 'net_income', cfo: 'ocf', capex: 'capex', fcf: 'fcf', nd: 'net_debt' };
  var DA = { ebitda: 1, mg: 1, lev: 1 };   // linhas que dependem da depreciação (a nota da Aura aparece nelas)

  function yr(l) { return String(l || '').replace(/^20(\d\d)/, '$1'); }
  function mname(k) { for (var i = 0; i < MET.length; i++) if (MET[i][0] === k) return MET[i][1]; return k; }
  function kind(k) { return k === 'mg' ? 'pct' : (k === 'lev' ? 'x' : (k === 'nd' ? 'stock' : 'flow')); }
  function money(k) { var kd = kind(k); return kd === 'flow' || kd === 'stock'; }
  function fmt(k, v) { if (v == null || isNaN(v)) return '—'; return k === 'mg' ? v.toFixed(1) + '%' : (k === 'lev' ? v.toFixed(1) + 'x' : P.num(v)); }
  function unit(k) { return k === 'mg' ? '%' : (k === 'lev' ? 'x' : U); }

  /* ── as séries, direto do pacote do regulador (valores do arquivo em milhares → a tela em milhões) ── */
  function g(key, i) { var a = M[key], v = a && i >= 0 ? a[i] : null; return v == null ? null : v / 1000; }
  function qi(s) { return +s.slice(0, 4) * 4 + (+s.slice(5) - 1); }
  function run4(i) { return i >= 3 && qi(Q[i]) - qi(Q[i - 3]) === 3; }                       // quatro trimestres seguidos
  function sum(key, idx) { var s = 0; for (var j = 0; j < idx.length; j++) { var v = g(key, idx[j]); if (v == null) return null; s += v; } return s; }
  function sum4(key, i) { return run4(i) ? sum(key, [i - 3, i - 2, i - 1, i]) : null; }
  function ratio(i) { var v = M.nd_ebitda && i >= 0 ? M.nd_ebitda[i] : null; return v == null ? null : v; }
  function qv(k, i) {
    if (i < 0 || i > L) return null;
    if (k === 'mg') { var r = g('net_revenue', i), e = g('ebitda', i); return r > 0 && e != null ? e / r * 100 : null; }
    return k === 'lev' ? ratio(i) : g(KEY[k], i);
  }
  function lv(k, i) {
    if (i < 0 || i > L) return null;
    if (k === 'mg') { var e = sum4('ebitda', i), r = sum4('net_revenue', i); return e != null && r > 0 ? e / r * 100 : null; }
    if (k === 'lev') return ratio(i);
    return k === 'nd' ? g('net_debt', i) : sum4(KEY[k], i);
  }
  function years() { var ys = []; Q.forEach(function (s) { var y = +s.slice(0, 4); if (ys.indexOf(y) < 0) ys.push(y); }); return ys; }
  function yidx(y) { var out = []; for (var i = 0; i <= L; i++) if (+Q[i].slice(0, 4) === y) out.push(i); return out; }
  function av(k, idx) {
    var e = idx[idx.length - 1];
    if (k === 'nd') return g('net_debt', e);
    if (k === 'lev') return ratio(e);
    if (k === 'mg') { var a = sum('ebitda', idx), b = sum('net_revenue', idx); return a != null && b > 0 ? a / b * 100 : null; }
    return sum(KEY[k], idx);
  }
  /* as colunas do período escolhido: trimestres (ou os 12 meses até cada um) ou anos; o ano em andamento vem marcado */
  function cols(per, rng) {
    var out = [], i;
    if (per !== 'a') { var n = rng === 'all' ? L + 1 : Math.min(L + 1, +rng * 4); for (i = L - n + 1; i <= L; i++) out.push({ label: P.qlabel(Q[i]), idx: [i], i: i }); return out; }
    var ys = years(), ny = rng === 'all' ? ys.length : Math.min(ys.length, +rng + 1);
    ys.slice(-ny).forEach(function (y, j, arr) { var idx = yidx(y), part = idx.length < 4, last = j === arr.length - 1; if (part && !last) return; out.push({ label: part ? y + ' YTD' : String(y), idx: idx, i: idx[idx.length - 1], partial: part }); });
    return out;
  }
  function series(k, per) {
    var C = cols(per, st.rng), partial = -1;
    var val = C.map(function (x, j) { if (x.partial) partial = j; return per === 'q' ? qv(k, x.i) : (per === 'ltm' ? lv(k, x.i) : av(k, x.idx)); });
    return { labels: C.map(function (x) { return x.label; }), values: val, partial: partial };
  }
  function chg(k, a, b) { if (a == null || b == null) return null; var kd = kind(k); return (kd === 'pct' || kd === 'x') ? a - b : (b ? (a / Math.abs(b) - (b < 0 ? -1 : 1)) * 100 : null); }
  function chgTxt(k, v) { if (v == null || isNaN(v)) return '—'; if (Math.abs(v) < 0.05) v = 0; var kd = kind(k); return kd === 'pct' ? P.pp(v) : (kd === 'x' ? (v > 0 ? '+' : '') + v.toFixed(1) + 'x' : P.pct(v)); }
  function good(k, v) { if (v == null) return 'fl'; var inv = (k === 'nd' || k === 'lev' || k === 'capex'); return P.cls(inv ? -v : v); }

  function goTab(t, m) { st.t = t; if (m) st.m = m; tabs(); var el = document.querySelector('.tabs'); if (el) window.scrollTo({ top: el.offsetTop - 4, behavior: 'smooth' }); }
  function seg(key, opts, cur, label) { return '<div>' + (label ? '<span class="seg-l">' + label + '</span>' : '') + '<div class="seg" data-k="' + key + '">' + opts.map(function (o) { return '<button class="' + (cur === o[0] ? 'on' : '') + '" data-v="' + o[0] + '">' + o[1] + '</button>'; }).join('') + '</div></div>'; }
  function onSeg(el, fn) { el.addEventListener('click', function (e) { var b = e.target.closest('.seg button'); if (!b || !el.contains(b)) return; st[b.parentNode.getAttribute('data-k')] = b.getAttribute('data-v'); fn(); }); }
  function more(el, label, t) { var b = document.createElement('button'); b.className = 'more'; b.textContent = label + ' →'; b.onclick = function () { goTab(t); }; el.appendChild(b); }
  /* quadro "ainda mora em outra página": o que vai ser + o link de verdade para onde está hoje */
  function soon(cls, title, text, strong, links) {
    return P.html('panel soon ' + (cls || ''), '<div><div class="eyebrow ink">Next in the build</div><h3>' + title + '</h3><p>' + text + '</p>' + (strong ? '<p><b>' + strong + '</b></p>' : '') +
      (links && links.length ? '<div class="go-row">' + links.map(function (l) { return '<a class="btn-go" href="' + l[1] + '">' + P.esc(l[0]) + ' →</a>'; }).join('') + '</div>' : '') + '</div>' +
      '<div class="sk" aria-hidden="true"><i style="width:82%"></i><i style="width:64%"></i><i style="width:91%"></i><i style="width:48%"></i><i style="width:73%"></i></div>');
  }
  function filingOf(qtr) { return (pk.filings || []).filter(function (f) { return f.quarter === qtr; }).sort(function (a, b) { return (a.last_received || '') < (b.last_received || '') ? -1 : 1; }).pop() || null; }
  function price(v) { return v == null ? '—' : P.esc(h.ccy || '') + ' ' + P.num(v, 2); }

  /* ── cabeçalho ── */
  function header() {
    var rail = '<div class="rail on-dark"><a class="back" href="/coverage.html">← Coverage</a>';
    P.SECTORS.forEach(function (s) { rail += '<span class="g">' + P.esc(s[1]) + '</span>' + ALL.filter(function (x) { return x.group === s[0]; }).map(function (x) { return '<a class="c' + (x.co === c.co ? ' on' : '') + '" data-co="' + x.co + '" href="' + P.url(x.co, st.t) + '" title="' + P.esc(x.name) + '">' + P.logo(x.tk) + P.esc(x.tk) + '</a>'; }).join(''); });
    function n(l, v, cls) { return '<div class="n ' + (cls || '') + '"><small>' + l + '</small>' + v + '</div>'; }
    var mu = n('EV/EBITDA ' + yr(H.y1), '<b>' + P.x(h.ev1) + '</b>') + n('P/CE ' + yr(H.y1), '<b>' + P.x(h.pce1) + '</b>') + n('Div yield ' + yr(H.y1), '<b>' + (h.dy1 == null ? '—' : h.dy1.toFixed(1) + '%') + '</b>');
    var f = pk ? filingOf(Q[L]) : null, reg = c.regulator ? P.REG[c.regulator] || c.regulator.toUpperCase() : null;
    var foot = pk
      ? '<span>Latest statements: <b>' + P.qlabel(Q[L]) + '</b>' + (f ? ' · filed ' + P.date(f.last_received) + ' · v' + f.version : '') + ' (' + REGN + ')</span><span>Statements in <b>' + U + '</b>, as filed</span>'
      : '<span>Statements: <b>not connected yet</b>' + (reg ? ' (' + reg + ')' : '') + '</span>';
    if (h.updated) foot += '<span>Stock Guide updated <b>' + P.date(h.updated) + '</b></span>';
    return '<div class="slab">' + rail + '</div><div class="hd on-dark"><div class="id">' + P.logo(c.tk, true) + '<h1>' + P.esc(c.name) + '</h1><div class="meta"><span>' + P.esc(c.tk) + '</span><span>' + P.esc(c.sector) + '</span>' +
      (c.typeLabel.toLowerCase() === c.sector.toLowerCase() ? '' : '<span>' + P.esc(c.typeLabel) + '</span>') + (reg ? '<span>' + reg + '</span>' : '') + '</div></div>' +
      '<div class="nums">' + n('Price', '<b>' + price(h.price) + '</b><em class="' + (h.chg == null ? 'fl' : P.cls(h.chg)) + '">' + (h.chg == null ? '&nbsp;' : P.pct(h.chg, 2) + ' today') + '</em>', 'big') +
      n('Target', '<b>' + price(h.target) + '</b>') + n('Upside', '<b class="' + (h.upside == null ? '' : P.cls(h.upside)) + '">' + P.pct(h.upside) + '</b>') + n('Rating', P.rating(h.rating, true)) +
      '<div class="sep"></div>' + mu + '</div></div>' +
      '<div class="hd-foot">' + foot + (pk ? '<button class="dl" id="dlall" title="Every line of the statements, every quarter, as filed">Download all statements</button>' : '') + '</div></div>' +
      '<div class="tabs"><div class="in" id="tabs"></div></div><div id="tabc"></div>' +
      '<div class="foot">Rating, target and multiples: IBBA Stock Guide, recalculated with the latest price · Statements: as filed with the regulators</div>';
  }
  function tabs() {
    document.getElementById('tabs').innerHTML = TABS.map(function (t) { return '<button class="' + (st.t === t[0] ? 'on' : '') + '" data-t="' + t[0] + '">' + t[1] + '</button>'; }).join('');
    var T = TABS.filter(function (t) { return t[0] === st.t; })[0], host = document.getElementById('tabc');
    host.innerHTML = '<div class="ask"><h2>' + T[2] + '</h2><p>' + T[3] + '</p></div>';
    ({ overview: tOverview, results: tResults, operations: tOps, valuation: tVal, sensitivity: tSens, market: tMarket, news: tNews })[st.t](host);
    P.setUrl('?c=' + c.co + '&t=' + st.t + (st.t === 'results' && pk ? '&m=' + st.m : ''));
    document.title = c.name + ' · ' + T[1];
    var a = document.querySelectorAll('.rail a.c'); for (var i = 0; i < a.length; i++) a[i].setAttribute('href', P.url(a[i].getAttribute('data-co'), st.t));   // trocar de empresa mantém a aba
  }

  /* ── as demonstrações, pelas linhas do dicionário único (as mesmas para todas as empresas) ── */
  var STM = {
    is: [['net_revenue', 1], ['cogs'], ['gross_profit', 1], ['selling'], ['g_and_a'], ['other_op'], ['impairment'], ['equity_income'], ['ebit', 1], ['d_a'], ['ebitda', 1], ['fin_result'], ['pretax'], ['taxes'], ['net_income_consolidated'], ['ni_minorities'], ['net_income', 1]],
    cf: [['ocf', 1], ['capex'], ['fcf', 1], ['cfi'], ['cff'], ['div_paid'], ['chg_cash']],
    bs: [['cash'], ['receivables'], ['inventories'], ['ppe'], ['total_assets'], ['suppliers'], ['debt'], ['net_debt', 1], ['equity'], ['nd_ebitda', 1]]
  };
  function dlabel(k) { return (DICT[k] && DICT[k].label) || k; }
  function dstock(k) { return DICT[k] ? (DICT[k].statement === 'balance' || DICT[k].statement === 'ratios') : (k === 'nd_ebitda'); }
  function stmVal(k, col) { var e = col.idx[col.idx.length - 1]; if (k === 'nd_ebitda') return ratio(e); return dstock(k) ? g(k, e) : sum(k, col.idx); }
  function stmCell(k, v) { return v == null ? '<span class="fl" title="Not disclosed in the filing">n.d.</span>' : (k === 'nd_ebitda' ? P.x(v) : P.num(v)); }
  function costOnly(k, col) { return (k === 'd_a' || k === 'ebitda') && col.idx.length === 1 && pk.d_a_source && pk.d_a_source[col.idx[0]] === 'notes_cost_only'; }
  function stmTable(which, annual) {
    var C = cols(annual ? 'a' : 'q', st.rng).slice(-8), dag = false;
    var t = '<div class="scroll-x" data-end="1"><table class="tbl pin"><thead><tr><th>' + U + '</th>' + C.map(function (x) { return '<th>' + x.label + '</th>'; }).join('') + '</tr></thead><tbody>' +
      STM[which].map(function (r) {
        return '<tr class="' + (r[1] ? 'strong' : 'sub') + '"><td>' + P.esc(dlabel(r[0])) + '</td>' + C.map(function (x) { var d = costOnly(r[0], x); if (d) dag = true; return '<td>' + stmCell(r[0], stmVal(r[0], x)) + (d ? '<sup title="Depreciation booked in cost of sales only">†</sup>' : '') + '</td>'; }).join('') + '</tr>';
      }).join('') + '</tbody></table></div>';
    if (dag) t += '<p class="note">† Depreciation booked in cost of sales only: the interim notes of that quarter do not carry the general and administrative table (about 1% of the annual total), which falls into the fourth quarter.</p>';
    return t;
  }
  function stmData(annual) {
    var C = cols(annual ? 'a' : 'q', st.rng), rows = [];
    ['is', 'cf', 'bs'].forEach(function (w) { STM[w].forEach(function (r) { rows.push([dlabel(r[0])].concat(C.map(function (x) { var v = stmVal(r[0], x); return v == null ? '' : v.toFixed(r[0] === 'nd_ebitda' ? 2 : 1); }))); }); });
    return { cols: [c.name + ' · ' + U + ' · as filed (' + REGN + ')'].concat(C.map(function (x) { return x.label; })), rows: rows };
  }
  /* tudo o que o arquivo tem, na escala em que foi entregue */
  function allData() {
    var keys = Object.keys(M), sc = pk.scale === 'thousand' ? P.ccy(pk.currency) + ' thousand' : P.ccy(pk.currency);
    return { cols: [c.name + ' · ' + sc + ' · as filed (' + REGN + ')'].concat(Q.map(P.qlabel)), rows: keys.map(function (k) { return [dlabel(k)].concat(M[k].map(function (v) { return v == null ? '' : String(v); })); }) };
  }

  /* ── preço e alvo ── */
  function priceBlock(cls) {
    var D = [];
    return P.blk({ cls: cls, title: 'Share price and our target', seals: ['Market data', ['IBBA Stock Guide', 'or']], png: 1,
      how: ['The share price over the last 12 months and our current target (orange line).', 'The gap between the last price and the orange line is the upside in the header. The target is the one published in our Stock Guide; it is not a forecast of the path.'],
      data: function () { return { cols: ['Date', 'Price (' + (h.ccy || '') + ')'], rows: D.map(function (p) { return [new Date(p[0]).toISOString().slice(0, 10), p[1].toFixed(2)]; }) }; },
      body: function (el) {
        var s = h.price != null && h.target != null && h.upside != null
          ? '<p class="sentence">At <b>' + price(h.price) + '</b> the stock trades <b>' + Math.abs(h.upside).toFixed(0) + '% ' + (h.upside >= 0 ? 'below' : 'above') + '</b> our target of <b>' + price(h.target) + '</b>.</p>' : '';
        el.innerHTML = s + '<div class="ch"><div class="empty">Loading the price history…</div></div>';
        P.daily(h.sym).then(function (d) {
          var host = el.querySelector('.ch'); if (!host) return;
          D = d || [];
          if (D.length < 20) { host.innerHTML = '<div class="empty"><b>No price history for this listing yet</b>The price and the target in the header are the latest ones.</div>'; return; }
          host.innerHTML = '';
          var ser = [{ name: 'Price', kind: 'area', values: D.map(function (p) { return p[1]; }), color: 'var(--ink)' }];
          if (h.target != null) ser.push({ kind: 'hline', y: h.target, color: 'var(--or)', label: 'Target ' + P.num(h.target, 2) });
          P.chart(host, { labels: D.map(function (p) { var t = new Date(p[0]); return t.getUTCDate() + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][t.getUTCMonth()]; }),
            h: 230, lw: 64, fmt: function (v) { return P.num(v, 2); }, tick: function (v) { return P.num(v, v < 20 ? 1 : 0); }, series: ser });
        });
      } });
  }
  function notConnected(cls) {
    var reg = c.regulator ? P.REG[c.regulator] || c.regulator.toUpperCase() : null;
    return P.html('panel ' + cls, '<div class="empty"><b>Statements not connected yet</b>' + P.esc(c.name) + ' files its statements with ' + (reg ? reg : 'a regulator outside Brazil') + '. This page shows only what companies filed with their regulators, on the same lines for all of them; the Brazilian filings (CVM) are connected, the other regulators come next.</div>' +
      (P.inQuarterly(c.co) ? '<div class="go-row"><a class="btn-go" href="/quarterly.html#co/' + encodeURIComponent(c.tk) + '">Open ' + P.esc(c.tk) + ' in Quarterly →</a></div>' : ''));
  }

  /* ── OVERVIEW ── */
  function tOverview(host) {
    var els = [];
    if (pk) {
      var tiles = document.createElement('div'); tiles.className = 'tiles';
      tiles.innerHTML = [['rev', 'Revenue · last 12 months'], ['ebitda', 'EBITDA · last 12 months'], ['mg', 'EBITDA margin · LTM'], ['fcf', 'Free cash flow · LTM'], ['lev', 'Net debt / EBITDA']].map(function (m) {
        var k = m[0], s = [], i; for (i = 0; i <= L; i++) s.push(lv(k, i));
        var now = s[L], d = chg(k, now, s[L - 4]), sp = s.filter(function (v) { return v != null; }).slice(-12);
        return '<button class="tile" data-m="' + k + '"><small>' + m[1] + '</small><b>' + fmt(k, now) + (kind(k) === 'flow' ? '<i>' + U + '</i>' : '') + '</b><em class="' + good(k, d) + '">' + chgTxt(k, d) + ' vs a year ago</em>' +
          (sp.length > 2 ? '<div class="sp">' + P.spark(sp, 30, 'var(--ink)') + '</div>' : '') + '<span class="cta">Open in Results →</span></button>';
      }).join('');
      tiles.onclick = function (e) { var b = e.target.closest('button.tile'); if (b) goTab('results', b.getAttribute('data-m')); };
      els.push(tiles);
    }
    var right;
    if (pk) {
      var rows = [['rev', 'Revenue'], ['ebitda', 'EBITDA'], ['mg', 'EBITDA margin'], ['ni', 'Net income'], ['fcf', 'Free cash flow'], ['nd', 'Net debt']], q0 = P.qlabel(Q[L]), q1 = P.qlabel(Q[L - 1] || ''), q4 = P.qlabel(Q[L - 4] || '');
      right = P.blk({ cls: 'c5', title: 'Latest quarter · ' + q0, seals: [REG, FILED],
        how: ['The main lines of the quarter exactly as filed, against the previous quarter and the same quarter of last year.', 'EBITDA here is EBIT + D&A from the filing — the same calculation for every company, so it can differ from the “adjusted” figure of the earnings release.'],
        data: { cols: [q0 + ' · ' + U, 'Value', 'vs ' + q1, 'vs ' + q4], rows: rows.map(function (r) { var a = qv(r[0], L); return [r[1], fmt(r[0], a), chgTxt(r[0], chg(r[0], a, qv(r[0], L - 1))), chgTxt(r[0], chg(r[0], a, qv(r[0], L - 4)))]; }) },
        body: function (el) {
          el.innerHTML = '<table class="tbl"><thead><tr><th>' + U + '</th><th>' + q0 + '</th><th>vs ' + q1 + '</th><th>vs ' + q4 + '</th></tr></thead><tbody>' + rows.map(function (r) { var a = qv(r[0], L), d1 = chg(r[0], a, qv(r[0], L - 1)), d2 = chg(r[0], a, qv(r[0], L - 4)); return '<tr class="strong"><td>' + r[1] + '</td><td>' + fmt(r[0], a) + '</td><td class="' + good(r[0], d1) + '">' + chgTxt(r[0], d1) + '</td><td class="' + good(r[0], d2) + '">' + chgTxt(r[0], d2) + '</td></tr>'; }).join('') + '</tbody></table>';
          more(el, 'All results', 'results');
        } });
    } else right = notConnected('c5');
    els.push(P.row('grid', [priceBlock('c7'), right]));
    var nm = c.name.split(' ')[0] === 'Empresas' ? 'Copec' : c.name;
    els.push(P.row('grid', [P.html('panel c12', '<div class="eyebrow ink">More on ' + P.esc(c.name) + ' · where it lives today</div><div class="go-grid">' +
      [['Sensitivity', 'The Stock Guide tables with today\'s prices marked on them.', '/stock-guide.html#sens'],
        ['Market', 'The stock against its index, liquidity and positioning.', h.sym ? '/market.html?t=' + encodeURIComponent(h.sym) : '/market.html'],
        ['News', 'Headlines on the company, with our take.', '/news.html?q=' + encodeURIComponent(nm)],
        ['Calendar', 'Earnings dates, calls and company events.', '/agenda.html']].map(function (x) { return '<a class="go-card" href="' + x[2] + '"><b>' + x[0] + ' →</b><span>' + x[1] + '</span></a>'; }).join('') + '</div>')]));
    P.mount(host, els);
  }

  /* ── RESULTS ── */
  function tResults(host) {
    if (!pk) { P.mount(host, [P.row('grid', [notConnected('c12')])]); return; }
    if (!MET.some(function (m) { return m[0] === st.m; })) st.m = 'rev';
    var ctl = P.html('ctl', ''), grid = P.row('grid', []), low = P.row('grid', []), log = P.row('grid', []);
    function data() { var s = series(st.m, st.per); return { cols: ['Period', mname(st.m) + ' (' + unit(st.m) + ')'], rows: s.labels.map(function (l, i) { return [l, s.values[i] == null ? '' : s.values[i].toFixed(money(st.m) ? 1 : 2)]; }) }; }
    function draw() {
      ctl.innerHTML = seg('m', MET, st.m, 'Line') + seg('per', [['q', 'Quarterly'], ['ltm', 'Last 12 months'], ['a', 'Annual']], st.per, 'Period') + seg('rng', [['5', '5 years'], ['10', '10 years'], ['all', 'All']], st.rng, 'Range') + seg('ch', [['bar', 'Bars'], ['line', 'Line'], ['yoy', 'Change vs a year ago']], st.ch, 'Chart');
      var k = st.m, s = series(k, st.per), back = st.per === 'a' ? 1 : 4, title = mname(k) + ' · ' + { q: 'by quarter', ltm: 'last 12 months', a: 'by year' }[st.per];
      var q0 = P.qlabel(Q[L]), a = qv(k, L), d1 = chg(k, a, qv(k, L - 1)), d4 = chg(k, a, qv(k, L - 4)), l12 = lv(k, L), avg = 0, cnt = 0, i;
      for (i = Math.max(0, L - 19); i <= L; i++) { var v = qv(k, i); if (v != null) { avg += v; cnt++; } } avg = cnt ? avg / cnt : null; var dAvg = chg(k, a, avg);
      grid.innerHTML = ''; low.innerHTML = '';
      var note = DA[k] && pk.metric_notes && pk.metric_notes[k === 'ebitda' ? 'ebitda' : 'd_a'];
      var main = P.blk({ cls: 'c8', title: title, seals: [REG, FILED], png: 1, data: data,
        how: [{ rev: 'Net revenue', ebitda: 'EBITDA, calculated as EBIT + D&A', mg: 'EBITDA (EBIT + D&A) divided by net revenue', ni: 'Net income attributable to shareholders', cfo: 'Cash generated by operations', capex: 'Cash spent on fixed and intangible assets', fcf: 'Operating cash flow minus capex', nd: 'Gross debt (loans and financing, without leases) minus cash', lev: 'Net debt divided by the EBITDA of the last 12 months' }[k] + ', taken from the statements the company filed with ' + REGN + '.',
          (st.ch === 'yoy' ? 'Each bar is the change against the same period one year earlier; green is ' + (k === 'nd' || k === 'lev' || k === 'capex' ? 'a decrease' : 'an increase') + '.' : (st.per === 'a' ? 'The lighter bar is the year in progress.' : 'Use “Last 12 months” to remove seasonality and “Change vs a year ago” to see the direction.')) + ' The same calculation is used for every company, so EBITDA can differ from the “adjusted” figure of the earnings release.'],
        body: function (el) {
          var o = { labels: s.labels, h: 270, partial: st.ch === 'line' ? -1 : s.partial, fmt: function (v) { return fmt(k, v) + (money(k) ? ' ' + U : ''); }, tick: function (v) { return kind(k) === 'pct' ? v.toFixed(0) + '%' : (kind(k) === 'x' ? v.toFixed(1) + 'x' : P.num(v)); } };
          if (st.ch === 'yoy') {
            var d = s.values.map(function (v, j) { return j < back ? null : chg(k, v, s.values[j - back]); }), kd = kind(k);
            o.labels = s.labels.slice(back); d = d.slice(back); o.partial = s.partial >= 0 ? d.length - 1 : -1;
            o.fmt = function (v) { return chgTxt(k, v); }; o.tick = function (v) { return v.toFixed(0) + (kd === 'pct' ? ' p.p.' : (kd === 'x' ? 'x' : '%')); };
            o.series = [{ name: 'Change vs a year ago', kind: 'bar', values: d, colors: d.map(function (v) { return good(k, v) === 'dn' ? 'var(--dn)' : (good(k, v) === 'up' ? 'var(--up)' : 'var(--mute)'); }), color: 'var(--mute)' }];
          } else o.series = [{ name: mname(k), kind: st.ch === 'line' ? 'area' : 'bar', values: s.values, color: 'var(--ink)' }];
          if (!o.series[0].values.some(function (v) { return v != null; })) { el.innerHTML = '<div class="empty"><b>Not disclosed in this period</b>The filings of these quarters do not carry this line.</div>'; return; }
          var ch = document.createElement('div'); el.appendChild(ch); P.chart(ch, o);
          if (note) { var p = document.createElement('p'); p.className = 'note'; p.textContent = note; el.appendChild(p); }
        } });
      var read = P.blk({ cls: 'c4 fill', title: 'Reading', seals: [q0],
        how: ['The latest quarter of the chosen line against the previous quarter, the same quarter of last year and its own five-year average.', 'Green means better for the company: for net debt, leverage and capex a decrease is green.'],
        body: '<div class="read"><div class="hero"><span>' + mname(k) + ' · ' + q0 + '</span><b>' + fmt(k, a) + (money(k) ? ' <i style="font:700 11px Manrope;color:var(--mute);font-style:normal">' + U + '</i>' : '') + '</b></div>' +
          '<div><span>vs ' + P.qlabel(Q[L - 1] || '') + '</span><b class="' + good(k, d1) + '">' + chgTxt(k, d1) + '</b></div><div><span>vs ' + P.qlabel(Q[L - 4] || '') + '</span><b class="' + good(k, d4) + '">' + chgTxt(k, d4) + '</b></div>' +
          '<div><span>' + (kind(k) === 'stock' || kind(k) === 'x' ? 'Now' : 'Last 12 months') + '</span><b>' + fmt(k, l12) + '</b></div><div><span>Average quarter, 5 years</span><b>' + fmt(k, avg) + '</b></div>' +
          '<div><span>' + q0 + ' vs that average</span><b class="' + good(k, dAvg) + '">' + chgTxt(k, dAvg) + '</b></div></div>' });
      var stm = P.blk({ cls: 'c12', title: 'Statements as filed', seals: [REG, 'One dictionary of lines for every company'], data: function () { return stmData(st.per === 'a'); },
        how: ['The income statement, the cash flow and the balance sheet reduced to the same lines for every company we cover.', 'Bold lines are the main ones. Flows are summed over the period; balance-sheet lines are the end of the period. The table shows the last eight periods; Copy and Excel take the whole range chosen above. “n.d.” means the filing does not carry the line.'],
        body: function (el) { el.innerHTML = '<div class="ctl">' + seg('stmt', [['is', 'Income statement'], ['cf', 'Cash flow'], ['bs', 'Balance sheet']], st.stmt) + '</div>' + stmTable(st.stmt, st.per === 'a'); P.toEnd(el); } });
      P.mount(grid, [main, read]); P.mount(low, [stm]);
    }
    onSeg(ctl, function () { draw(); P.setUrl('?c=' + c.co + '&t=results&m=' + st.m); }); onSeg(low, draw);
    P.mount(host, [ctl, grid, low, log]); draw();
    P.mount(log, [filingsBlock()]);
  }
  /* as entregas (com o link do documento na CVM), o que mudou depois da 1ª entrega e as conferências */
  function filingsBlock() {
    // entrega que o regulador registrou com data de referência que não fecha trimestre (Aura: DFP "2019-01-01") não
    // sustenta nenhum número da página: fica no arquivo, fora da lista e da contagem
    var F = (pk.filings || []).filter(function (f) { return Q.indexOf(f.quarter) >= 0; }).sort(function (a, b) { return a.quarter === b.quarter ? (a.version - b.version) : (a.quarter < b.quarter ? -1 : 1); }).reverse();
    var R = (pk.revisions || []).slice().sort(function (a, b) { return a.quarter < b.quarter ? 1 : (a.quarter > b.quarter ? -1 : Math.abs(b.change_pct || 0) - Math.abs(a.change_pct || 0)); });
    var K = pk.checks || [], refiled = F.filter(function (f) { return f.versions > 1 || f.version > 1; }).length;
    function frow(f) { return '<tr><td>' + P.qlabel(f.quarter) + '</td><td class="hide-m">' + P.esc(f.doc) + '</td><td>v' + f.version + (f.versions > 1 ? ' <span class="fl">· ' + f.versions + ' versions</span>' : '') + '</td><td>' + P.date(f.last_received) + '</td><td>' + (f.link ? '<a class="lnk" href="' + P.esc(P.secure(f.link)) + '" target="_blank" rel="noopener"><span class="hide-m">Open at </span>' + REGN + ' ↗</a>' : '') + '</td></tr>'; }
    function rrow(r) { return '<tr><td>' + P.qlabel(r.quarter) + '</td><td>' + P.esc(dlabel(r.key)) + '</td><td>' + P.num(r.original / 1000) + '</td><td>' + P.num(r.current / 1000) + '</td><td class="fl">' + (r.change_pct == null ? '—' : P.pct(r.change_pct)) + '</td></tr>'; }
    return P.blk({ cls: 'c12', title: 'Filings and restatements', seals: [REG],
      how: ['Every delivery behind the numbers above, with the link to the document at ' + REGN + ', and the figures the company changed after the first filing.', 'The page always shows the figure that stands today and keeps the original. A higher version means the company filed the period again.'],
      data: function () { return { cols: ['Quarter', 'Document', 'Version', 'Versions filed', 'Received', 'Link'], rows: F.map(function (f) { return [P.qlabel(f.quarter), f.doc, 'v' + f.version, f.versions, f.last_received || '', P.secure(f.link)]; }) }; },
      body: function (el) {
        el.innerHTML = '<p class="sentence"><b>' + F.length + '</b> filings read since ' + P.qlabel(Q[0]) + ' · <b>' + refiled + '</b> filed again · <b>' + R.length + '</b> figures changed after the first filing.</p>' +
          '<div class="two"><div><div class="sub-h">Latest filings</div><div class="scroll-x"><table class="tbl left"><thead><tr><th>Quarter</th><th class="hide-m">Document</th><th>Version</th><th>Received</th><th></th></tr></thead><tbody>' + F.slice(0, 8).map(frow).join('') + '</tbody></table></div></div>' +
          '<div><div class="sub-h">Latest restatements · ' + U + '</div>' + (R.length ? '<div class="scroll-x"><table class="tbl left wrap2"><thead><tr><th>Quarter</th><th>Line</th><th>First filed</th><th>Now</th><th>Change</th></tr></thead><tbody>' + R.slice(0, 8).map(rrow).join('') + '</tbody></table></div>' : '<div class="empty">No figure changed after the first filing.</div>') + '</div></div>' +
          (K.length ? '<details class="chk"><summary>Consistency notes on the filings (' + K.length + ')</summary><ul>' + K.slice().reverse().map(function (k) { return '<li><b>' + P.qlabel(k.quarter) + '</b> ' + P.esc(k.detail) + '</li>'; }).join('') + '</ul></details>' : '');
      } });
  }

  /* ── VALUATION: só os indicadores do Stock Guide ── */
  function tVal(host) {
    if (!H.ok || !H.by[c.co]) { P.mount(host, [P.row('grid', [P.html('panel c12', '<div class="empty"><b>Stock Guide indicators are unavailable right now</b>Rating, target and multiples come back when the Stock Guide answers again.</div><div class="go-row"><a class="btn-go" href="/stock-guide.html#comp">Open the Comp Table →</a></div>')])]); return; }
    var rows = [['EV / EBITDA', P.x(h.ev1), P.x(h.ev2)], ['Net debt / EBITDA', P.x(h.lev1), P.x(h.lev2)], ['P / CE', P.x(h.pce1), P.x(h.pce2)],
      ['Dividend yield', h.dy1 == null ? '—' : h.dy1.toFixed(1) + '%', h.dy2 == null ? '—' : h.dy2.toFixed(1) + '%']];
    var facts = [['Price', price(h.price)], ['Target', price(h.target)], ['Upside', '<span class="' + (h.upside == null ? '' : P.cls(h.upside)) + '">' + P.pct(h.upside) + '</span>'], ['Rating', P.rating(h.rating, true)], ['Market cap', h.mcapUsd == null ? '—' : 'US$ ' + P.num(h.mcapUsd) + ' mn']];
    var main = P.blk({ cls: 'c7', title: 'Stock Guide indicators', seals: [['IBBA Stock Guide', 'or'], 'Prices: market data'],
      how: ['Our rating and target and the multiples of the two years of the Stock Guide, recalculated with the latest price.', 'The multiples move with the share price during the day; the estimates behind them change only when the Stock Guide is updated' + (h.updated ? ' (last: ' + P.date(h.updated) + ')' : '') + '. “—” means the indicator does not apply (no positive EBITDA or earnings in that year).'],
      data: { cols: [c.name, H.y1, H.y2], rows: rows.concat(facts.map(function (f) { return [f[0], String(f[1]).replace(/<[^>]+>/g, ''), '']; })) },
      body: '<div class="facts">' + facts.map(function (f) { return '<div><small>' + f[0] + '</small><b>' + f[1] + '</b></div>'; }).join('') + '</div>' +
        '<table class="tbl"><thead><tr><th></th><th>' + P.esc(H.y1) + '</th><th>' + P.esc(H.y2) + '</th></tr></thead><tbody>' + rows.map(function (r) { return '<tr class="strong"><td>' + r[0] + '</td><td>' + r[1] + '</td><td>' + r[2] + '</td></tr>'; }).join('') + '</tbody></table>' +
        '<div class="go-row"><a class="btn-go" href="/stock-guide.html#comp">Open the Comp Table →</a></div>' });
    P.mount(host, [P.row('grid', [main, soon('c5 col', 'Multiple vs its own history', 'Where the EV / EBITDA of the last 12 months stands today against the company\'s own five-year range — the quickest way to see if it is cheap or expensive against itself.', 'New view: it joins the share price with the statements filed with the regulator.', [])])]);
  }

  /* ── o que ainda mora nas páginas de hoje ── */
  function tOps(host) {
    P.mount(host, [soon('', 'Volumes, prices and costs', 'The operating numbers the company reports each quarter — shipments or production, realized price, unit cost — next to the commodity that drives them.', 'Comes with the readers of the investor-relations spreadsheets.' + (P.inQuarterly(c.co) ? ' Today the operating lines we track are in Quarterly.' : ''), P.inQuarterly(c.co) ? [['Open ' + c.tk + ' in Quarterly', '/quarterly.html#co/' + encodeURIComponent(c.tk)]] : [])]);
  }
  function tSens(host) {
    P.mount(host, [soon('', 'Sensitivity tables', 'Every sensitivity table the company has in the Stock Guide, with today\'s commodity prices and exchange rate marked on the grid.', 'Today this is Stock Guide › Sensitivity, with the same tables.', [['Open Stock Guide › Sensitivity', '/stock-guide.html#sens']])]);
  }
  function tMarket(host) {
    P.mount(host, [soon('', 'The stock in the market', 'The share price against its home index, traded volume, short interest and stock lending, buybacks and insider trades.', 'Today this is the Market terminal.', [['Open ' + c.tk + ' in Market', h.sym ? '/market.html?t=' + encodeURIComponent(h.sym) : '/market.html']])]);
  }
  function tNews(host) {
    var nm = c.name.split(' ')[0] === 'Empresas' ? 'Copec' : c.name;
    P.mount(host, [soon('', 'Headlines, calendar and filings', 'The latest headlines on the company with our take, the next earnings date and events, and the filings as they arrive.', 'Today the headlines are in News Hunter and the dates in the Calendar.' + (pk ? ' The filings of the statements are already in Results.' : ''), [['News on ' + nm, '/news.html?q=' + encodeURIComponent(nm)], ['Open the Calendar', '/agenda.html']])]);
  }

  function render() {
    app.innerHTML = header();
    tabs();
    var dl = document.getElementById('dlall'); if (dl) dl.onclick = function () { P.csv(allData(), c.name + ' statements as filed'); };
    var on = document.querySelector('.rail a.on'); if (on && on.scrollIntoView) on.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
  app.addEventListener('click', function (e) { var b = e.target.closest('#tabs button'); if (b) { st.t = b.getAttribute('data-t'); tabs(); } });

  P.boot().then(function (ok) {
    if (!ok) return;
    ALL = P.companies();
    var want = q.get('c') || '', co = (window.IBBACo.company(want) ? want : window.IBBACo.of(want)) || ALL[0].co;
    c = ALL.filter(function (x) { return x.co === co; })[0] || ALL[0];
    if (!TABS.some(function (t) { return t[0] === st.t; })) st.t = 'overview';
    return Promise.all([P.house(), P.index()]).then(function (a) {
      H = a[0]; IX = a[1]; h = H.by[c.co] || {};
      var has = !!(IX.companies || {})[c.co];
      return (has ? Promise.all([P.pack(c.co), P.dictionary()]) : Promise.resolve([null, []])).then(function (b) {
        pk = b[0] && b[0].quarters && b[0].quarters.length ? b[0] : null;
        (b[1] || []).forEach(function (d) { DICT[d.key] = d; });
        if (pk) {
          Q = pk.quarters; L = Q.length - 1; M = pk.metrics || {};
          U = P.ccy(pk.currency) + ' mn'; REGN = P.REG[pk.regulator] || 'the regulator'; REG = 'As filed · ' + REGN;
          var f = filingOf(Q[L]); FILED = f ? 'Filed ' + P.date(f.last_received) + ' · v' + f.version : P.qlabel(Q[L]);
        }
        P.open(); render();
      });
    });
  }).catch(P.fail);
})();
