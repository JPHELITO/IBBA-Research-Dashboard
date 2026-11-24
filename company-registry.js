/* ═══════════════════════════════════════════════════════════════════════════════
   company-registry.js — o cadastro único das empresas (window.IBBACo). Company Hub, etapa 0.

   Cada empresa tem uma chave curta e PERMANENTE (`co`: vale, aura, klabin…) e, por sistema, os nomes pelos
   quais é conhecida (o 1º é o vigente): sg (Stock Guide, recomendações, sensibilidade, modelo trimestral,
   logos) · filed (robô CVM/SEC e Market Watch) · b3 · yahoo · news (ficha do classificador).
   Ticker que muda vira um apelido novo; link velho e código velho continuam achando a empresa.

     IBBACo.of('VALE3.SA')        → 'vale'          IBBACo.sg('AURA33')        → 'AUGO'
     IBBACo.alias('vale','filed') → 'VALE3'         IBBACo.aliases('gerdau','b3') → ['GGBR4','GGBR3']

   Os DADOS abaixo são GERADOS de _shared/company_registry.json (python _shared/company_registry.py --gerar);
   o banco (get_company_registry) pode acrescentar apelidos depois (ex.: um renomear do Stock Guide) →
   IBBACo.refresh(cliente) junta os dois, com cópia de 1 dia no navegador. Sem rede, vale a cópia embutida.
   Testes: tests/test_company_registry.html.
   ═══════════════════════════════════════════════════════════════════════════════ */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.IBBACo = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const VERSION = '1.0.0';
  // >>> DADOS (gerado por _shared/company_registry.py --gerar a partir de _shared/company_registry.json; não editar à mão)
  const DATA = {"version": 1, "search_order": ["sg", "filed", "b3", "yahoo", "news"], "systems": ["sg", "filed", "b3", "yahoo", "news"], "companies": [
    {"co": "vale", "name": "Vale", "legal_name": "VALE S.A.", "sector": "iron_ore", "regulator": "cvm", "cvm_code": "004170", "cnpj": "33.592.510/0001-54", "sec_cik": 917851, "display_ccy": "USD", "covered": true, "order": 1, "aliases": {"sg": ["VALE", "VALE3"], "filed": ["VALE3"], "b3": ["VALE3"], "yahoo": ["VALE", "VALE3.SA"], "news": ["VALE"]}},
    {"co": "cmin", "name": "CSN Mineração", "legal_name": "CSN MINERAÇÃO S.A.", "sector": "iron_ore", "regulator": "cvm", "cvm_code": "025585", "cnpj": "08.902.291/0001-15", "sec_cik": null, "display_ccy": "BRL", "covered": true, "order": 2, "aliases": {"sg": ["CMIN3"], "filed": ["CMIN3"], "b3": ["CMIN3"], "yahoo": ["CMIN3.SA"], "news": ["CMIN"]}},
    {"co": "gmexico", "name": "Grupo México", "legal_name": null, "sector": "copper", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": "USD", "covered": true, "order": 3, "aliases": {"sg": ["GMEXICOB", "GMEX"], "filed": [], "b3": [], "yahoo": ["GMEXICOB.MX"], "news": ["GRUPO MEXICO"]}},
    {"co": "scco", "name": "Southern Copper", "legal_name": null, "sector": "copper", "regulator": "sec", "cvm_code": null, "cnpj": null, "sec_cik": 1001838, "display_ccy": "USD", "covered": true, "order": 4, "aliases": {"sg": ["SCCO"], "filed": ["SCCO"], "b3": [], "yahoo": ["SCCO"], "news": ["SOUTHERN COPPER"]}},
    {"co": "aura", "name": "Aura Minerals", "legal_name": "AURA MINERALS INC.", "sector": "gold", "regulator": "cvm", "cvm_code": "080187", "cnpj": "07.857.093/0001-14", "sec_cik": 1468642, "display_ccy": "USD", "covered": true, "order": 5, "aliases": {"sg": ["AUGO", "AURA33"], "filed": ["AURA33"], "b3": ["AURA33"], "yahoo": ["AUGO", "AURA33.SA"], "news": ["AURA"]}},
    {"co": "csn", "name": "CSN", "legal_name": "CIA SIDERURGICA NACIONAL", "sector": "steel", "regulator": "cvm", "cvm_code": "004030", "cnpj": "33.042.730/0001-04", "sec_cik": 1049659, "display_ccy": "BRL", "covered": true, "order": 6, "aliases": {"sg": ["CSNA3"], "filed": ["CSNA3"], "b3": ["CSNA3"], "yahoo": ["CSNA3.SA"], "news": ["CSN"]}},
    {"co": "gerdau", "name": "Gerdau", "legal_name": "GERDAU S.A.", "sector": "steel", "regulator": "cvm", "cvm_code": "003980", "cnpj": "33.611.500/0001-19", "sec_cik": 1073404, "display_ccy": "BRL", "covered": true, "order": 7, "aliases": {"sg": ["GGBR4"], "filed": ["GGBR4"], "b3": ["GGBR4", "GGBR3"], "yahoo": ["GGBR4.SA", "GGB"], "news": ["GERDAU"]}},
    {"co": "ternium", "name": "Ternium", "legal_name": null, "sector": "steel", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": 1342874, "display_ccy": "USD", "covered": true, "order": 8, "aliases": {"sg": ["TX"], "filed": [], "b3": [], "yahoo": ["TX"], "news": ["TERNIUM"]}},
    {"co": "usiminas", "name": "Usiminas", "legal_name": "USINAS SID DE MINAS GERAIS S.A.-USIMINAS", "sector": "steel", "regulator": "cvm", "cvm_code": "014320", "cnpj": "60.894.730/0001-05", "sec_cik": null, "display_ccy": "BRL", "covered": true, "order": 9, "aliases": {"sg": ["USIM5"], "filed": ["USIM5"], "b3": ["USIM5", "USIM3", "USIM6"], "yahoo": ["USIM5.SA"], "news": ["USIMINAS"]}},
    {"co": "suzano", "name": "Suzano", "legal_name": "SUZANO S.A.", "sector": "pulp_paper", "regulator": "cvm", "cvm_code": "013986", "cnpj": "16.404.287/0001-55", "sec_cik": 909327, "display_ccy": "BRL", "covered": true, "order": 10, "aliases": {"sg": ["SUZB3"], "filed": ["SUZB3"], "b3": ["SUZB3"], "yahoo": ["SUZB3.SA"], "news": ["SUZANO"]}},
    {"co": "klabin", "name": "Klabin", "legal_name": "KLABIN S.A.", "sector": "pulp_paper", "regulator": "cvm", "cvm_code": "012653", "cnpj": "89.637.490/0001-45", "sec_cik": null, "display_ccy": "BRL", "covered": true, "order": 11, "aliases": {"sg": ["KLBN11"], "filed": ["KLBN11"], "b3": ["KLBN11", "KLBN3", "KLBN4"], "yahoo": ["KLBN11.SA"], "news": ["KLABIN"]}},
    {"co": "irani", "name": "Irani", "legal_name": "IRANI PAPEL E EMBALAGEM S.A.", "sector": "pulp_paper", "regulator": "cvm", "cvm_code": "002429", "cnpj": "92.791.243/0001-03", "sec_cik": null, "display_ccy": "BRL", "covered": true, "order": 12, "aliases": {"sg": ["RANI3"], "filed": ["RANI3"], "b3": ["RANI3"], "yahoo": ["RANI3.SA"], "news": ["IRANI"]}},
    {"co": "cmpc", "name": "CMPC", "legal_name": null, "sector": "pulp_paper", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": "USD", "covered": true, "order": 13, "aliases": {"sg": ["CMPC"], "filed": [], "b3": [], "yahoo": ["CMPC.SN"], "news": ["CMPC"]}},
    {"co": "copec", "name": "Copec", "legal_name": null, "sector": "pulp_paper", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": "USD", "covered": true, "order": 14, "aliases": {"sg": ["COPEC"], "filed": [], "b3": [], "yahoo": ["COPEC.SN"], "news": ["COPEC"]}},
    {"co": "aclara", "name": "Aclara Resources", "legal_name": null, "sector": "rare_earths", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": "USD", "covered": true, "order": 15, "aliases": {"sg": ["ARA"], "filed": [], "b3": [], "yahoo": ["ARA.TO"], "news": ["ACLARA"]}},
    {"co": "viridis", "name": "Viridis Mining", "legal_name": null, "sector": "rare_earths", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": "USD", "covered": true, "order": 16, "aliases": {"sg": ["VMM"], "filed": [], "b3": [], "yahoo": ["VMM.AX"], "news": ["VIRIDIS"]}},
    {"co": "hudbay", "name": "Hudbay Minerals", "legal_name": null, "sector": "copper", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": null, "covered": true, "order": 17, "aliases": {"sg": ["HBM"], "filed": [], "b3": [], "yahoo": ["HBM.TO"], "news": ["HUDBAY"]}},
    {"co": "lundin", "name": "Lundin Mining", "legal_name": null, "sector": "copper", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": null, "covered": true, "order": 18, "aliases": {"sg": ["LUN"], "filed": [], "b3": [], "yahoo": ["LUN.TO"], "news": ["LUNDIN MINING"]}},
    {"co": "capstone", "name": "Capstone Copper", "legal_name": null, "sector": "copper", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": null, "covered": true, "order": 19, "aliases": {"sg": ["CS"], "filed": [], "b3": [], "yahoo": ["CS.TO"], "news": ["CAPSTONE COPPER"]}},
    {"co": "ero", "name": "Ero Copper", "legal_name": null, "sector": "copper", "regulator": null, "cvm_code": null, "cnpj": null, "sec_cik": null, "display_ccy": null, "covered": true, "order": 20, "aliases": {"sg": ["ERO"], "filed": [], "b3": [], "yahoo": ["ERO.TO"], "news": ["ERO COPPER"]}},
    {"co": "bradespar", "name": "Bradespar", "legal_name": "BRADESPAR S.A.", "sector": "iron_ore", "regulator": "cvm", "cvm_code": null, "cnpj": "03.847.461/0001-92", "sec_cik": null, "display_ccy": "BRL", "covered": false, "order": 90, "aliases": {"sg": [], "filed": ["BRAP4"], "b3": ["BRAP4", "BRAP3"], "yahoo": ["BRAP4.SA", "BRAP3.SA"], "news": []}},
    {"co": "gerdau_met", "name": "Metalúrgica Gerdau", "legal_name": "METALÚRGICA GERDAU S.A.", "sector": "steel", "regulator": "cvm", "cvm_code": null, "cnpj": "92.690.783/0001-09", "sec_cik": null, "display_ccy": "BRL", "covered": false, "order": 91, "aliases": {"sg": [], "filed": ["GOAU4"], "b3": ["GOAU4", "GOAU3"], "yahoo": ["GOAU4.SA"], "news": []}}
  ]};
  // <<< DADOS
  const SYSTEMS = ['sg', 'filed', 'b3', 'yahoo', 'news'];
  const SUFFIX = /\.(SA|MX|SN|TO|AX|L|AS|HE|NYSE)$/;
  const CACHE_KEY = 'ibba_co_registry_v1', CACHE_MS = 24 * 3600 * 1000;

  let reg = clone(DATA), idx = null;
  function clone(o) { return JSON.parse(JSON.stringify(o || {})); }
  function norm(x) { return String(x == null ? '' : x).trim().toUpperCase(); }
  function build() {
    idx = {};
    (reg.companies || []).forEach(function (c) {
      SYSTEMS.forEach(function (s) {
        ((c.aliases || {})[s] || []).forEach(function (a) { const k = s + '|' + norm(a); if (!(k in idx)) idx[k] = c.co; });
      });
    });
  }
  function order() { return (reg.search_order && reg.search_order.length) ? reg.search_order : SYSTEMS; }
  function find(co) { return (reg.companies || []).find(function (c) { return c.co === co; }) || null; }

  // qualquer nome → co (null se não é uma empresa do cadastro)
  function of(x, system) {
    if (!idx) build();
    const t = norm(x); if (!t) return null;
    const systems = system ? [system] : order();
    const tries = [t, t.replace(SUFFIX, '')];
    for (let i = 0; i < tries.length; i++) {
      for (let j = 0; j < systems.length; j++) { const co = idx[systems[j] + '|' + tries[i]]; if (co) return co; }
    }
    const low = t.toLowerCase();                     // a própria chave (vale) só vale na busca sem sistema
    return !system && find(low) ? low : null;
  }
  function aliases(co, system) { const c = find(co); return c ? ((c.aliases || {})[system] || []).slice() : []; }
  function alias(co, system) { const a = aliases(co, system); return a.length ? a[0] : null; }
  // qualquer nome → o ticker vigente do Stock Guide (o que as páginas usam); null se não é empresa do Stock Guide
  function sg(x) { return alias(of(x), 'sg'); }
  function company(co) { const c = find(co); return c ? clone(c) : null; }
  function list(opts) {
    const o = opts || {};
    return (reg.companies || []).filter(function (c) { return o.covered == null || !!c.covered === !!o.covered; })
      .slice().sort(function (a, b) { return (a.order || 999) - (b.order || 999); }).map(clone);
  }

  // junta o cadastro do banco ao embutido: nunca APAGA (o JS pode ser mais novo que o banco), só acrescenta
  // empresas e apelidos e respeita o "vigente" (o 1º) que o banco marcou
  function merge(db) {
    if (!db || !Array.isArray(db.companies)) return false;
    const out = clone(reg);
    db.companies.forEach(function (d) {
      if (!d || !d.co || !d.aliases) return;
      let c = out.companies.find(function (x) { return x.co === d.co; });
      if (!c) { c = clone(d); out.companies.push(c); return; }
      SYSTEMS.forEach(function (s) {
        const mine = (c.aliases[s] = c.aliases[s] || []), theirs = (d.aliases[s] || []).map(norm);
        theirs.forEach(function (a) { if (mine.indexOf(a) < 0) mine.push(a); });
        if (theirs.length && mine[0] !== theirs[0]) { mine.splice(mine.indexOf(theirs[0]), 1); mine.unshift(theirs[0]); }
      });
    });
    reg = out; build();
    return true;
  }
  function readCache() {
    try {
      const raw = localStorage.getItem(CACHE_KEY); if (!raw) return null;
      const o = JSON.parse(raw);
      return o && o.t && (Date.now() - o.t) < CACHE_MS ? o.data : null;
    } catch (e) { return null; }
  }
  // cliente = o supabase da página (sb/sbAuth). Nunca derruba nada: sem RPC, sem login ou sem SQL → fica o embutido
  async function refresh(client) {
    const cached = readCache();
    if (cached) return merge(cached);
    if (!client || typeof client.rpc !== 'function') return false;
    try {
      const r = await client.rpc('get_company_registry');
      if (r && !r.error && r.data && merge(r.data)) {
        try { localStorage.setItem(CACHE_KEY, JSON.stringify({ t: Date.now(), data: r.data })); } catch (e) { /* sem espaço/privado */ }
        return true;
      }
    } catch (e) { /* rede/SQL ainda não rodado */ }
    return false;
  }

  build();
  return { VERSION: VERSION, SYSTEMS: SYSTEMS, of: of, sg: sg, alias: alias, aliases: aliases, company: company,
           list: list, refresh: refresh, _merge: merge, _reset: function () { reg = clone(DATA); build(); } };
});
