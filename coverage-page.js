/* ═══════════════════════════════════════════════════════════════════════════════
   coverage-page.js — ANDAR 1 do Company Hub: "Coverage", as 20 empresas cobertas lado a lado (coverage.html).
   Etapa 3 (v1, só admin): a vista Companies é de verdade — recomendação, alvo, upside e os múltiplos do Stock Guide,
   recalculados com o preço de agora pela conta da comp table. As outras vistas do plano (Comp table, Performance,
   Multiples vs history, Peers, Results season, Compare) ainda moram nas páginas de hoje: cada uma abre um quadro que
   diz o que vai ser e leva, com um link de verdade, para onde o conteúdo está agora.
   Peças e dados: company-hub.js (window.IBBAHub).
   ═══════════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';
  var P = window.IBBAHub, app = document.getElementById('app'), q = P.query();
  var ALL = [], H = { ok: false, by: {} }, IX = { companies: {} }, PX = {};
  var st = { g: q.get('g') || 'all', s: q.get('s') || 'companies' };
  var VIEWS = [['companies', 'Companies'], ['comp', 'Comp table', 1], ['perf', 'Performance', 1], ['hist', 'Multiples vs history', 1], ['peers', 'Peers', 1], ['season', 'Results season', 1], ['compare', 'Compare', 1]];

  function yr(l) { return String(l || '').replace(/^20(\d\d)/, '$1'); }
  function inG(c) { return st.g === 'all' || c.group === st.g; }
  function ago(ms) { if (ms == null) return null; var s = Math.max(0, Math.floor((Date.now() - ms) / 1000)); if (s < 60) return s + 's ago'; var m = Math.floor(s / 60); if (m < 60) return m + 'm ago'; var h = Math.floor(m / 60); return h < 24 ? h + 'h ago' : Math.floor(h / 24) + 'd ago'; }

  function head() {
    function pill(g, label) { var n = g === 'all' ? ALL.length : ALL.filter(function (c) { return c.group === g; }).length; return '<button class="pill' + (st.g === g ? ' on' : '') + '" data-g="' + g + '">' + P.esc(label) + ' <i>' + n + '</i></button>'; }
    var last = Object.keys(IX.companies || {}).map(function (k) { return IX.companies[k].last || ''; }).sort().pop();
    return '<div class="slab cv-head"><div class="cv-top"><div><div class="eyebrow">Equity research · natural resources</div><h1>Coverage</h1>' +
      '<p>The ' + ALL.length + ' companies we cover, side by side. Pick a sector and open a company.</p></div>' +
      '<div class="cv-stats"><div><b>' + ALL.length + '</b>companies</div><div><b>' + P.SECTORS.length + '</b>sectors</div>' + (last ? '<div><b>' + P.qlabel(last) + '</b>latest quarter</div>' : '') + '</div></div>' +
      '<div class="pills">' + pill('all', 'All') + P.SECTORS.map(function (s) { return pill(s[0], s[1]); }).join('') + '</div></div>' +
      '<div class="views">' + VIEWS.map(function (v) { return '<button class="' + (st.s === v[0] ? 'on' : '') + '" data-s="' + v[0] + '">' + v[1] + (v[2] ? '<small>next</small>' : '') + '</button>'; }).join('') + '</div><div id="view"></div>' +
      '<div class="foot" id="foot"></div>';
  }
  function foot() {
    var parts = ['Rating, target and multiples: IBBA Stock Guide, recalculated with the latest price'];
    if (H.quotesAt) parts.push('quotes updated ' + ago(H.quotesAt));
    parts.push('Statements: as filed with the regulators');
    var f = document.getElementById('foot'); if (f) f.textContent = parts.join(' · ');
  }

  function card(c) {
    var h = H.by[c.co] || {}, u = h.upside, has = h.price != null, ix = (IX.companies || {})[c.co];
    var w = u == null ? 0 : Math.min(Math.abs(u), 50) / 50 * (u >= 0 ? 62 : 34);
    var bar = u == null ? '<em style="left:36%"></em>' : '<i style="' + (u >= 0 ? 'left:36%;width:' + w + '%;background:var(--up)' : 'left:' + (36 - w) + '%;width:' + w + '%;background:var(--dn)') + '"></i><em style="left:36%"></em>';
    var mu = [['EV/EBITDA ' + yr(H.y1), P.x(h.ev1)], ['P/CE ' + yr(H.y1), P.x(h.pce1)], ['Div yield ' + yr(H.y1), h.dy1 == null ? '—' : h.dy1.toFixed(1) + '%']];
    var px = h.sym ? PX[h.sym] : null, sp = px && px.length > 20 ? px.map(function (p) { return p[1]; }) : null;
    return '<a class="card" href="' + P.url(c.co) + '" data-co="' + c.co + '"><div class="top">' + P.logo(c.tk) + '<div class="who"><b>' + P.esc(c.tk) + '</b><span>' + P.esc(c.name) + '</span></div>' + P.rating(h.rating) + '</div>' +
      '<div class="mid"><div><div class="px"><small>' + P.esc(h.ccy || '') + '</small>' + (has ? P.num(h.price, 2) : '—') + '</div><div class="chg ' + (h.chg == null ? 'fl' : P.cls(h.chg)) + '">' + (h.chg == null ? '&nbsp;' : P.pct(h.chg, 2) + ' today') + '</div></div>' +
      '<div class="spk" style="width:46%" title="Share price, last 12 months">' + (sp ? P.spark(sp, 34, sp[sp.length - 1] >= sp[0] ? 'var(--up)' : 'var(--dn)') : '') + '</div></div>' +
      '<div class="upl"><div class="bar">' + bar + '</div><div class="tx"><span>Upside <b class="' + (u == null ? 'fl' : P.cls(u)) + '">' + P.pct(u) + '</b></span><span>Target <b style="color:var(--ink)">' + (h.target == null ? '—' : P.esc(h.ccy || '') + ' ' + P.num(h.target, 2)) + '</b></span></div></div>' +
      '<div class="mu">' + mu.map(function (m) { return '<div>' + m[0] + '<b>' + m[1] + '</b></div>'; }).join('') + '</div>' +
      '<div class="card-ft">' + (ix ? 'Results: ' + (P.REG[ix.regulator] || 'filed') + ' · ' + P.qlabel(ix.last) : 'Results: not connected yet') + '</div><span class="go">Open company →</span></a>';
  }
  function vCompanies(host) {
    var h = H.ok ? '' : '<div class="empty" style="margin-top:16px"><b>Stock Guide indicators are unavailable right now</b>The cards show the companies only. Rating, target, upside and multiples come back when the Stock Guide answers again.</div>';
    P.SECTORS.forEach(function (s) {
      if (st.g !== 'all' && st.g !== s[0]) return;
      var L = ALL.filter(function (c) { return c.group === s[0]; });
      h += '<div class="sec-h"><h2>' + P.esc(s[1]) + '</h2><span>' + L.length + ' companies</span></div><div class="cards">' + L.map(card).join('') + '</div>';
    });
    host.innerHTML = h;
  }

  /* as vistas que ainda moram nas páginas de hoje: o que vão ser + o link de verdade para onde estão agora */
  var SOON = {
    comp: ['Comp table', 'One table with the 20: rating, target, upside and the multiples of the two Stock Guide years, sortable by any column.', 'Today this is the Stock Guide comp table, with the same numbers as these cards.', [['Open the Comp Table', '/stock-guide.html#comp']]],
    perf: ['Performance', 'The return of each covered stock in the chosen window, absolute or against its home index.', 'Today this lives in Market.', [['Open Market › Stocks', '/market.html?tab=performance']]],
    hist: ['Multiples vs history', 'One line per company: where its EV / EBITDA of the last 12 months stands against its own five-year range.', 'New view — it needs the statements of all 20 companies on the same lines, which is what this area is building.', []],
    peers: ['Peers', 'The covered companies next to their global peers, by sector, on the Stock Guide multiples.', 'Today this is the Global Peers table of the Stock Guide.', [['Open the Stock Guide', '/stock-guide.html#comp']]],
    season: ['Results season', 'When each company delivered the quarter to its regulator and how the main lines moved against a year earlier.', 'Today this is the Season board of Quarterly.', [['Open Quarterly › Season board', '/quarterly.html#board']]],
    compare: ['Compare', 'Up to four companies and one line of the statements in one chart, in base 100 when the currencies differ.', 'Today this is Compare, in Quarterly.', [['Open Quarterly › Compare', '/quarterly.html#cmp']]]
  };
  function vSoon(host, k) {
    var s = SOON[k];
    host.innerHTML = '<div class="panel soon"><div><div class="eyebrow ink">Next in the build</div><h3>' + s[0] + '</h3><p>' + s[1] + '</p><p><b>' + s[2] + '</b></p>' +
      (s[3].length ? '<div class="go-row">' + s[3].map(function (l) { return '<a class="btn-go" href="' + l[1] + '">' + P.esc(l[0]) + ' →</a>'; }).join('') + '</div>' : '') + '</div>' +
      '<div class="sk" aria-hidden="true"><i style="width:82%"></i><i style="width:64%"></i><i style="width:91%"></i><i style="width:48%"></i><i style="width:73%"></i></div></div>';
  }

  function render() {
    app.innerHTML = head();
    var v = document.getElementById('view');
    if (st.s === 'companies') vCompanies(v); else vSoon(v, st.s);
    foot();
    P.setUrl('?g=' + encodeURIComponent(st.g) + '&s=' + st.s);
  }
  app.addEventListener('click', function (e) {
    var p = e.target.closest('.pill'), b = e.target.closest('.views button');
    if (p) { st.g = p.getAttribute('data-g'); render(); } else if (b) { st.s = b.getAttribute('data-s'); render(); }
  });

  P.boot().then(function (ok) {
    if (!ok) return;
    ALL = P.companies();
    if (!VIEWS.some(function (v) { return v[0] === st.s; })) st.s = 'companies';
    if (st.g !== 'all' && !P.SECTORS.some(function (s) { return s[0] === st.g; })) st.g = 'all';
    return Promise.all([P.house(), P.index()]).then(function (a) {
      H = a[0]; IX = a[1];
      P.open(); render();
      /* os mini-gráficos de 12 meses chegam depois: a página não espera por eles */
      var syms = ALL.map(function (c) { return (H.by[c.co] || {}).sym; }).filter(Boolean);
      return P.dailyMany(syms).then(function (m) { PX = m || {}; if (st.s === 'companies' && Object.keys(PX).length) { vCompanies(document.getElementById('view')); } });
    });
  }).catch(P.fail);
})();
