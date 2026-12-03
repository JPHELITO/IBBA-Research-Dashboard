/* =============================================================================
 * topnav.js — BARRA DE NAVEGAÇÃO GLOBAL (mesma de todas as páginas).
 * Inclua em qualquer página: <script src="/topnav.js"></script> (depois do supabase-js).
 * Auto-injeta no topo do <body>. Usa window.sbAuth (se existir) p/ revelar a aba Admin.
 * Fonte ÚNICA da nav → editar aqui muda em todo o dashboard. TODAS as páginas usam esta barra,
 * INCLUSIVE a HOME (que ainda tem um .header/.orange-rule próprios, escondidos no desktop pelo
 * CSS abaixo e usados só como fallback no mobile ≤900px).
 * ========================================================================== */
;(function () {
  if (window.__TOPNAV_LOADED__) return; window.__TOPNAV_LOADED__ = true;

  /* ── RÉGUA DE MOVIMENTO (2026-10-19) ─────────────────────────────────────────
     Uma régua só para o site inteiro: cinco tempos com nome e quatro curvas. Toda animação
     nova pega daqui (CSS: var(--ibba-*); JS: window.IBBAMotion) — nenhuma página escolhe
     tempo por conta própria. Inspirada no raio-X da dashboard de Financials
     (claude.ai/artifact/GyTcx1231v4BBzj9kvxDCK). Quem pede "reduzir movimento" no sistema
     não vê NENHUMA destas animações (tudo aqui é condicionado a isso).
     ⚠️ Neste produto "moderno" = MENOS: a marca de estado é um traço, não uma luz. Nada de
     brilho, halo ou sombra colorida — só movimento curto e com freio. */
  var MOTION = {
    t: { toque: 140, ui: 240, dado: 600, entrada: 900, palco: 1150 },
    e: { decidida: 'cubic-bezier(.2,0,0,1)', expo: 'cubic-bezier(.16,1,.3,1)',
         suave: 'cubic-bezier(.65,0,.35,1)', sai: 'cubic-bezier(.4,0,1,1)' }
  };
  function _reduced(){ try{ return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }catch(e){ return false; } }
  window.IBBAMotion = {
    t: MOTION.t, e: MOTION.e, reduced: _reduced,
    // el.animate com a régua: padrão = tempo "dado" + curva expo; zera tudo com reduzir movimento
    animate: function(el, kf, o){
      if(!el || typeof el.animate !== 'function') return null;
      var opts = { duration: MOTION.t.dado, easing: MOTION.e.expo, fill: 'both' };
      if(o) for(var k in o) opts[k] = o[k];
      if(_reduced()){ opts.duration = 0; opts.delay = 0; }
      try{ return el.animate(kf, opts); }catch(e){ return null; }
    }
  };

  /* CSS que precisa existir ANTES do 1º desenho da página (por isso entra já aqui, no <head>,
     e não no inject do DOMContentLoaded): a régua, o anel de foco, a transição entre páginas,
     a linha de progresso, a faixa do setor e o esqueleto de carregamento. Fica ANTES dos
     <style> das páginas → qualquer regra própria da página continua mandando. */
  var EARLY_CSS = '\
:root{--ibba-t-toque:140ms;--ibba-t-ui:240ms;--ibba-t-dado:600ms;--ibba-t-entrada:900ms;--ibba-t-palco:1150ms;\
  --ibba-decidida:cubic-bezier(.2,0,0,1);--ibba-expo:cubic-bezier(.16,1,.3,1);--ibba-suave:cubic-bezier(.65,0,.35,1);--ibba-sai:cubic-bezier(.4,0,1,1);}\
/* FOCO: só acende para quem navega pelo TECLADO (:focus-visible) — clique de mouse não mostra nada.\
   :where() = especificidade zero → regra de foco que a página já tenha continua valendo. */\
:where(a,button,input,select,textarea,summary,[tabindex],[role="button"],[role="tab"]):focus-visible{outline:2px solid #FF5000;outline-offset:2px;}\
/* BARRA DE ROLAGEM DISCRETA (2026-10-21, pedido do usuário: "hoje é enorme e feio... deixe mais clean"): sem setas,\
   trilho transparente, alça fina (4px visíveis numa área de 10px, para continuar fácil de pegar) que escurece ao\
   passar o mouse. Vale para a página e para toda caixa que rola (Events, coluna do feed, listas, janelas).\
   Chrome/Edge/Safari pelo ::-webkit-scrollbar; Firefox pelo scrollbar-width, SÓ onde o ::-webkit não existe (no\
   Chrome 121+ scrollbar-width/scrollbar-color DESLIGAM o ::-webkit e a barra volta a ter setas). Fica antes do CSS\
   das páginas: quem esconde a barra de propósito (abas que rolam de lado) continua mandando. */\
::-webkit-scrollbar{width:10px;height:10px;}\
::-webkit-scrollbar-track,::-webkit-scrollbar-corner{background:transparent;}\
::-webkit-scrollbar-button{display:none;width:0;height:0;}\
::-webkit-scrollbar-thumb{background-color:rgba(17,17,17,.18);border:3px solid transparent;border-radius:10px;background-clip:padding-box;}\
::-webkit-scrollbar-thumb:hover{background-color:rgba(17,17,17,.36);}\
::-webkit-scrollbar-thumb:active{background-color:rgba(17,17,17,.46);}\
html.dark ::-webkit-scrollbar-thumb{background-color:rgba(255,255,255,.16);}\
html.dark ::-webkit-scrollbar-thumb:hover{background-color:rgba(255,255,255,.30);}\
html.dark ::-webkit-scrollbar-thumb:active{background-color:rgba(255,255,255,.40);}\
@supports not selector(::-webkit-scrollbar){*{scrollbar-width:thin;scrollbar-color:rgba(17,17,17,.22) transparent;}\
  html.dark *{scrollbar-color:rgba(255,255,255,.18) transparent;}}\
/* LINHA DE PROGRESSO: 2px laranja no topo da tela, sem brilho. Na troca de página só aparece se a\
   página nova demorar mais de 150 ms (página rápida não pisca nada); no M&M/P&P mostra o download real. */\
.ibba-prog{position:fixed;left:0;right:0;top:0;height:2px;background:#FF5000;transform-origin:left center;\
  transform:scaleX(0);opacity:0;pointer-events:none;z-index:2400;}\
/* bloco da SELEÇÃO QUE DESLIZA (IBBASlide): só posição; cor e canto vêm do CSS de cada página */\
.ibba-slide{position:absolute;left:0;top:0;width:0;height:0;pointer-events:none;z-index:0;display:none;}\
.ibba-slide-on>.ibba-slide{display:block;}\
/* troca de seção com a página deslizando de lado: sem barra de rolagem horizontal piscando */\
html.ibba-swap body{overflow-x:clip;}\
/* casa do NÚMERO QUE ROLA (IBBANumber.roll): a janela de um dígito */\
.ibba-odo{display:inline-block;overflow:hidden;vertical-align:top;}\
.ibba-odo>span{display:inline-block;}\
/* FAIXA DO SETOR (M&M e P&P). Na transição entre páginas o cartão da home cresce até virar esta faixa\
   (nomes ibba-sector / ibba-sector-title). Só computador.\
   A FOTO NÃO COBRE A FAIXA (2026-10-20): esticada em 1440-1920 x 64px ela ampliava 2,8 a 3,1 vezes (a do\
   aço tem 612px) e virava uma fatia sem forma. Agora ela mora numa VITRINE na ponta direita, na largura\
   dela mesma (1:1 até tela de 125%; degraus abaixo para as mais densas), nasce do escuro e vai do laranja\
   à cor original, como no cartão. O enquadramento de cada foto vem da página (background-position).\
   O título fica no escuro puro: sem véu e sem sombra. */\
.ibba-band{position:relative;height:64px;overflow:hidden;background:#0C0F14;color:#fff;}\
.ibba-band-photo{position:absolute;top:0;bottom:0;right:0;width:min(44%,560px);isolation:isolate;\
  background-size:100% auto;background-repeat:no-repeat;background-position:right 40%;\
  -webkit-mask-image:linear-gradient(90deg,transparent 0%,#000 46%);mask-image:linear-gradient(90deg,transparent 0%,#000 46%);}\
.ibba-band-photo::before{content:"";position:absolute;inset:0;background:#FF5000;mix-blend-mode:color;\
  -webkit-mask-image:linear-gradient(90deg,#000 0%,#000 30%,rgba(0,0,0,.35) 100%);mask-image:linear-gradient(90deg,#000 0%,#000 30%,rgba(0,0,0,.35) 100%);}\
@media (min-resolution:1.4dppx){.ibba-band-photo{width:min(40%,460px);}}\
@media (min-resolution:1.9dppx){.ibba-band-photo{width:min(36%,380px);}}\
.ibba-band-in{position:relative;z-index:1;height:100%;display:flex;align-items:center;padding:0 28px;}\
.ibba-band-title{margin:0;font:600 18px/1.15 Inter,"Segoe UI",Helvetica,Arial,sans-serif;letter-spacing:-.01em;color:#fff;}\
.ibba-band-title::after{content:"";display:block;width:28px;height:2px;border-radius:1px;background:#FF5000;margin-top:7px;}\
@media(max-width:900px){.ibba-band{display:none;}}\
/* ESQUELETO enquanto a página baixa o banco (M&M/P&P põem a classe ibba-loading no <html>): a moldura\
   do gráfico já está na tela; dentro dela, um bloco na cor do fundo. Some quando a classe sai. */\
html.ibba-loading .chart-wrap::after{content:"";position:absolute;inset:6px 2px;border-radius:8px;pointer-events:none;\
  background-color:rgba(17,17,17,.045);background-repeat:no-repeat;background-size:300% 100%;}\
html.dark.ibba-loading .chart-wrap::after{background-color:rgba(255,255,255,.05);}\
@media (prefers-reduced-motion: no-preference){\
  :where(a,button,input,select,textarea,summary,[tabindex],[role="button"],[role="tab"]):focus-visible{animation:ibba-anel .24s cubic-bezier(.2,0,0,1);}\
  html.ibba-loading .chart-wrap::after{background-image:linear-gradient(100deg,transparent 30%,rgba(255,255,255,.6) 50%,transparent 70%);\
    animation:ibba-brilho 2.2s cubic-bezier(.4,0,.2,1) infinite;}\
  html.dark.ibba-loading .chart-wrap::after{background-image:linear-gradient(100deg,transparent 30%,rgba(255,255,255,.07) 50%,transparent 70%);}\
  /* TROCA DE PÁGINA (View Transitions entre documentos — Chrome/Edge 126+, Safari 18.2+; nos demais\
     a página abre como sempre). A barra preta fica PARADA; a página nova entra por cima da antiga\
     subindo 8px; a linha laranja do menu desliza do item velho ao novo; o cartão de setor da home\
     cresce até virar a faixa do M&M/P&P. A antiga não esmaece (a nova cobre) → nunca pisca fundo. */\
  @view-transition{navigation:auto;}\
  .gnav{view-transition-name:ibba-gnav;}\
  .gnav-rule{view-transition-name:ibba-gnav-rule;}\
  .gn-ind{view-transition-name:ibba-gnav-ind;}\
  .ibba-band{view-transition-name:ibba-sector;}\
  .ibba-band-title{view-transition-name:ibba-sector-title;}\
  ::view-transition-old(root),::view-transition-new(root){mix-blend-mode:normal;}\
  ::view-transition-old(root){animation:none;}\
  ::view-transition-new(root){animation:.36s cubic-bezier(.16,1,.3,1) both ibba-vt-in;}\
  ::view-transition-group(ibba-gnav-ind){animation-duration:.42s;animation-timing-function:cubic-bezier(.16,1,.3,1);}\
  ::view-transition-group(ibba-sector),::view-transition-group(ibba-sector-title){animation-duration:.6s;animation-timing-function:cubic-bezier(.65,0,.35,1);}\
  ::view-transition-group(ibba-sector){overflow:hidden;}\
  /* no voo cartão ↔ faixa nada é esticado: os dois retratos ficam no tamanho em que foram tirados, presos à\
     DIREITA da caixa que cresce — a foto do cartão corre até a ponta direita, onde a vitrine da faixa aparece */\
  ::view-transition-old(ibba-sector),::view-transition-new(ibba-sector){height:100%;object-fit:none;object-position:right center;}\
  /* faixa SEM par do outro lado (M&M → News, News → M&M): nada de voo — some rápido ou entra junto\
     com a página; senão a foto velha ficaria 0,6 s esmaecendo por cima da página nova */\
  ::view-transition-old(ibba-sector):only-child,::view-transition-old(ibba-sector-title):only-child{animation:.16s cubic-bezier(.4,0,1,1) both ibba-vt-out;}\
  ::view-transition-new(ibba-sector):only-child,::view-transition-new(ibba-sector-title):only-child{animation:.36s cubic-bezier(.16,1,.3,1) both ibba-vt-in;}\
}\
@keyframes ibba-vt-out{to{opacity:0;}}\
@keyframes ibba-anel{from{outline-offset:6px;outline-color:rgba(255,80,0,0);}}\
@keyframes ibba-brilho{0%{background-position:150% 0;}60%,100%{background-position:-50% 0;}}\
@keyframes ibba-vt-in{from{opacity:0;transform:translateY(8px);}}';
  (function(){ try{
    var st = document.createElement('style'); st.id = 'ibba-motion'; st.textContent = EARLY_CSS;
    (document.head || document.documentElement).appendChild(st);
  }catch(e){} })();

  /* ── everyVisible(fn, ms) — RELÓGIO QUE DORME COM A ABA ────────────────────
     Entra no lugar de setInterval nas buscas de REDE. Enquanto a aba está
     escondida (outra aba na frente, janela minimizada) o ciclo PARA: ninguém
     está olhando e cada volta custa egress do Supabase — uma aba esquecida
     aberta a madrugada inteira consumia o mesmo que uma em uso.
     INVARIANTE: o dado na tela NUNCA fica mais velho do que ficaria com
     setInterval puro. Ao voltar para a aba, o ciclo que já venceu roda NA HORA
     (hoje se esperaria até o próximo tique, então na volta fica mais NOVO);
     se ainda não venceu, espera só o que falta — alt-tab curto não vira busca
     nova, senão alternar janelas geraria MAIS tráfego, não menos.
     Navegador sem Page Visibility cai no setInterval de sempre. */
  window.everyVisible = function (fn, ms) {
    if (typeof document.visibilityState !== 'string') { setInterval(fn, ms); return; }
    var timer = null, last = Date.now();                 // `last` = hora da última execução
    function hidden(){ return document.visibilityState === 'hidden'; }
    function clear(){ if (timer) { clearTimeout(timer); timer = null; } }
    function arm(delay){ clear(); timer = setTimeout(tick, Math.max(0, delay)); }
    function tick(){
      timer = null;
      if (hidden()) return;                              // dorme — quem rearma é o visibilitychange
      last = Date.now();
      try { fn(); } catch (e) { console.warn('everyVisible:', e); }
      arm(ms);
    }
    arm(ms);
    document.addEventListener('visibilitychange', function () {
      if (hidden()) { clear(); return; }                 // escondeu → para o relógio
      var due = ms - (Date.now() - last);
      if (due <= 0) tick(); else arm(due);               // venceu → busca AGORA; senão espera o resto
    });
  };

  // ── NIGHT MODE (tema global: mesma chave localStorage 'ibba_theme' + classe html.dark de todas as páginas) ──
  function applyTheme(){ try{ if(localStorage.getItem('ibba_theme')==='dark') document.documentElement.classList.add('dark'); }catch(e){} }
  applyTheme();
  var SVG_MOON='<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>';
  var SVG_SUN='<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>';
  window.__toggleTheme = function(){
    var dark = !document.documentElement.classList.contains('dark');
    document.documentElement.classList.toggle('dark', dark);
    if(document.body) document.body.classList.toggle('theme-light', !dark);   // a Market usa body.theme-light p/ o claro; inócuo nas demais páginas
    try{ localStorage.setItem('ibba_theme', dark?'dark':'light'); }catch(e){}
    if(window.__syncThemeIcon) window.__syncThemeIcon();
    try{ window.dispatchEvent(new Event('ibba:theme')); }catch(e){}   // páginas com Chart.js (M&M/P&P) re-renderizam os gráficos
  };
  window.__syncThemeIcon = function(){
    var on=document.documentElement.classList.contains('dark');
    var ic=document.getElementById('gnav-theme-ic'); if(ic) ic.innerHTML = on?SVG_SUN:SVG_MOON;
    var b=document.getElementById('gnav-theme'); if(b) b.title = on?'Switch to light':'Switch to dark';
  };

  // Time do cabeçalho: quem MANDA é a tabela do admin (RPC get_team). Esta lista é só
  // reserva anti-flash (1º paint / RPC fora do ar) — analista novo entra pelo /admin, NÃO aqui.
  var TEAM_FALLBACK = [
    { ini:'DS', name:'Daniel Sasson',     photo:'/assets/team-daniel.jpg',  email:'daniel.sasson@itaubba.com',    wa:'5511996741242' },
    { ini:'MF', name:'Marcelo Furlan',    photo:'/assets/team-marcelo.jpg', email:'marcelo.palhares@itaubba.com', wa:'5511974642801' },
    { ini:'JH', name:'João Paulo Helito', photo:'/assets/team-joao.jpg',    email:'joao.helito@itaubba.com',      wa:'5511934527535' },
  ];
  var SVG_EMAIL = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><polyline points="22,6 12,13 2,6"/></svg>';
  var SVG_WA = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M20.52 3.48A11.94 11.94 0 0 0 12.07.13C5.5.13.18 5.46.18 12.03c0 2.12.55 4.18 1.6 6L0 24l6.18-1.62a11.93 11.93 0 0 0 5.89 1.5h.01c6.57 0 11.9-5.33 11.9-11.89 0-3.18-1.24-6.16-3.46-8.51zM12.07 21.78h-.01a9.84 9.84 0 0 1-5.02-1.38l-.36-.21-3.67.96.98-3.57-.24-.37a9.83 9.83 0 0 1-1.51-5.18c0-5.45 4.43-9.88 9.88-9.88 2.64 0 5.12 1.03 6.99 2.9a9.82 9.82 0 0 1 2.89 6.99c0 5.45-4.43 9.74-9.93 9.74zm5.42-7.4c-.3-.15-1.77-.87-2.04-.97-.27-.1-.47-.15-.67.15s-.77.97-.94 1.17c-.17.2-.35.22-.65.07-.3-.15-1.25-.46-2.39-1.47-.88-.79-1.48-1.76-1.65-2.06-.17-.3-.02-.46.13-.61.13-.13.3-.35.45-.52.15-.17.2-.3.3-.5.1-.2.05-.37-.03-.52-.07-.15-.67-1.62-.92-2.22-.24-.58-.49-.5-.67-.51-.17-.01-.37-.01-.57-.01-.2 0-.52.07-.79.37-.27.3-1.04 1.01-1.04 2.47s1.07 2.87 1.22 3.07c.15.2 2.1 3.2 5.08 4.49.71.31 1.26.49 1.69.63.71.22 1.36.19 1.87.12.57-.09 1.77-.72 2.02-1.42.25-.7.25-1.3.17-1.42-.07-.12-.27-.2-.57-.35z"/></svg>';

  var CSS = '\
.gnav{background:#111;display:flex;align-items:center;gap:14px;padding:0 28px;height:54px;flex-shrink:0;\
  font-family:Inter,"Segoe UI",Helvetica,Arial,sans-serif;position:relative;z-index:500;}\
.gnav-brand{display:flex;align-items:center;gap:9px;flex-shrink:0;}\
.gnav-brand b{font-size:13.5px;font-weight:700;color:#fff;letter-spacing:.04em;white-space:nowrap;}\
.gnav-mark{width:26px;height:26px;border-radius:6px;background:#FF5000;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:13px;flex-shrink:0;}\
.gnav-menu{display:flex;align-items:center;gap:2px;margin-left:16px;position:relative;}\
/* LINHA LARANJA QUE DESLIZA (2026-10-19): UM traço só, embaixo do item da página atual, no mesmo\
   lugar e tamanho do traço de antes. No clique ele corre NA HORA até o item escolhido e, na troca\
   de página, continua o movimento até o lugar certo da página nova. Sem brilho, sem halo. */\
.gn-ind{position:absolute;left:0;top:0;width:0;height:2px;border-radius:1px;background:#FF5000;pointer-events:none;display:none;}\
.gnav.has-ind .gn-ind{display:block;}\
.gnav.has-ind .gn-item.on::after,.gnav.has-ind .gn-item.on:hover::after{opacity:0;}\
/* ── ITEM DA NAV: a página atual se marca com UMA barrinha laranja embaixo do nome — nada de\
   tinte de fundo, halo ou brilho. No hover a mesma barrinha aparece apagada (35%), como\
   ensaio do clique. Só a cor do texto e a opacidade mudam. ── */\
.gn-item{position:relative;font-size:11.5px;font-weight:600;letter-spacing:.03em;color:rgba(255,255,255,.62);text-decoration:none;\
  padding:7px 12px 8px;cursor:pointer;white-space:nowrap;display:inline-flex;align-items:center;gap:4px;\
  transition:color .15s ease;}\
.gn-item::after{content:"";position:absolute;left:12px;right:12px;bottom:0;height:2px;background:#FF5000;\
  opacity:0;transition:opacity .15s ease;}\
.gn-item:hover{color:#fff;}\
.gn-item:hover::after{opacity:.35;}\
.gn-item.on{color:#fff;}\
.gn-item.on::after{opacity:1;}\
.gn-group{position:relative;}\
.gn-drop{position:absolute;top:calc(100% + 6px);left:0;min-width:214px;background:#fff;border:1px solid #E8E6E1;border-radius:12px;\
  box-shadow:0 10px 26px -10px rgba(17,17,17,.22);padding:7px;display:none;z-index:600;}\
.gn-group:hover .gn-drop{display:block;}\
/* ponte invisível: o vão de 6px entre o item e a lista não pode fechar o menu */\
.gn-drop::before{content:"";position:absolute;left:0;right:0;top:-8px;height:8px;}\
/* escolheu um destino → a lista fecha na hora. Quando o destino é a MESMA página (#âncora do M&M, aba do\
   Market) não há recarga, e o hover seguraria a lista aberta por cima do conteúdo; reabre ao sair e voltar */\
.gn-group.gn-shut .gn-drop{display:none;}\
/* o menu NASCE do item (desce 6px e cresce de 98,5%) e os destinos chegam em cascata, um a cada 22 ms.\
   Só opacidade e transform: a ponte invisível de cima continua clicável durante a animação. */\
.gn-drop{transform-origin:top left;}\
@media (prefers-reduced-motion: no-preference){\
  .gn-group:hover .gn-drop{animation:ibba-painel .32s cubic-bezier(.16,1,.3,1) both;}\
  .gn-group:hover .gn-drop>*{animation:ibba-item .3s cubic-bezier(.16,1,.3,1) both;animation-delay:calc(50ms + var(--i,0) * 22ms);}\
}\
@keyframes ibba-painel{from{opacity:0;transform:translateY(-6px) scale(.985);}}\
@keyframes ibba-item{from{opacity:0;transform:translateY(4px);}}\
/* Market ▾: a cabeça segue LINK (leva à Performance, como sempre levou). Sem as abas internas liberadas\
   (flag market_watch ou admin) somem a ▾ e a lista — o cliente vê o "Market" simples de antes */\
.gn-group.gn-solo .gn-drop,.gn-group.gn-solo .gn-caret{display:none!important;}\
/* 901–1100px (ex.: notebook de 1280 com zoom de 125% = 1024): com a ▾ do Market o Sign out do cliente passava\
   8px da borda da tela → os itens apertam 2px de cada lado. Acima de 1100px nada muda (medido: sobra 43px) */\
@media(min-width:901px) and (max-width:1100px){.gn-item{padding-left:10px;padding-right:10px;}.gn-item::after{left:10px;right:10px;}}\
.gn-drop a{display:block;font-size:11.5px;color:#2C2C2C;text-decoration:none;padding:8px 12px;border-radius:8px;font-weight:500;white-space:nowrap;transition:background .15s,color .15s;}\
.gn-drop a:hover{background:#F7F5F1;color:#FF5000;}\
.gn-drop a.on{background:rgba(255,80,0,.09);color:#FF5000;font-weight:600;}\
.gn-cat{font-size:8px;font-weight:700;text-transform:uppercase;letter-spacing:.09em;color:#8C8C8C;padding:5px 12px 3px;}\
html.dark .gn-drop{background:#1c2026;border-color:#2E343E;box-shadow:0 10px 28px -10px rgba(0,0,0,.6);}\
html.dark .gn-drop a{color:#e8eaed;}\
html.dark .gn-drop a:hover{background:rgba(255,255,255,.06);color:#ff7a45;}\
html.dark .gn-drop a.on{background:rgba(255,80,0,.16);color:#ff7a45;}\
html.dark .gn-cat{color:#828892;}\
/* abas internas (admin): distinguem-se só pela cor do texto — sem moldura, sem selo */\
.gn-admin{color:#ff7a45!important;margin-left:6px;}\
.gn-admin:hover,.gn-admin.on{color:#ff9166!important;}\
.gnav-team{display:flex;align-items:center;gap:13px;margin-left:auto;}\
.gnav-team{position:relative;}\
/* TIME EM GRUPO (2026-10-20, E5): as fotos viram UM botão, sobrepostas; o clique abre o cartão de\
   contato (nome, e-mail, WhatsApp). Antes eram 3 fotos + 3 nomes + 6 ícones disputando com o menu. */\
.gnt-stack{display:flex;align-items:center;background:none;border:0;padding:3px 4px;border-radius:999px;cursor:pointer;}\
.gnt-stack .gnt-av{box-shadow:0 0 0 2px #111;}\
.gnt-stack .gnt-av + .gnt-av{margin-left:-7px;}\
.gnt-stack:hover .gnt-av,.gnt-stack[aria-expanded="true"] .gnt-av{box-shadow:0 0 0 2px #111,0 0 0 3px rgba(255,255,255,.3);}\
.gnt-pop{position:absolute;top:calc(100% + 8px);right:0;width:310px;max-width:calc(100vw - 24px);background:#fff;border:1px solid #E8E6E1;\
  border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.18);padding:6px;z-index:650;display:none;text-align:left;}\
.gnt-pop.open{display:block;}\
.gnt-pop::before{content:"";position:absolute;left:0;right:0;top:-10px;height:10px;}\
.gnt-row{display:grid;grid-template-columns:32px minmax(0,1fr) auto;gap:10px;align-items:center;padding:8px;border-radius:8px;}\
.gnt-row + .gnt-row{border-top:1px solid #F0EDE8;}\
.gnt-row .gnt-av{width:32px;height:32px;font-size:11px;}\
.gnt-who{min-width:0;}\
.gnt-who b{display:block;font-size:12.5px;line-height:1.3;color:#111;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}\
.gnt-who span{display:block;font-size:11px;line-height:1.3;color:#6E6A63;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;user-select:all;}\
.gnt-acts{display:flex;gap:6px;}\
.gnt-pop .gnt-b{display:flex!important;width:28px;height:28px;border-radius:8px;border:1px solid #E3DED6;color:#555;}\
.gnt-pop .gnt-b:hover{color:#FF5000;border-color:#FF5000;background:transparent;}\
.gnt-pop .gnt-b.wa:hover{color:#1DA851;border-color:#1DA851;}\
.gnt-pop .gnt-b svg{width:13px;height:13px;}\
html.dark .gnt-pop{background:#1c2026;border-color:#2E343E;box-shadow:0 12px 32px rgba(0,0,0,.6);}\
html.dark .gnt-row + .gnt-row{border-top-color:#2a3039;}\
html.dark .gnt-who b{color:#e8eaed;}\
html.dark .gnt-who span{color:#8E949D;}\
html.dark .gnt-pop .gnt-b{border-color:#2E343E;color:#aab1bb;}\
.gnt{display:flex;align-items:center;gap:5px;}\
.gnt-av{width:23px;height:23px;border-radius:50%;object-fit:cover;background:#FF5000;color:#fff;font-size:9px;font-weight:700;display:flex;align-items:center;justify-content:center;flex-shrink:0;}\
.gnt-name{font-size:10px;color:rgba(255,255,255,.78);font-weight:500;white-space:nowrap;}\
.gnav-team.compact .gnt-name{display:none;}\
.gnav-team.tight .gnt-b.wa{display:none;}\
.gnav-team.bare .gnt-b{display:none;}\
.gnt-b{width:19px;height:19px;border-radius:8px;border:1px solid rgba(255,255,255,.16);display:flex;align-items:center;justify-content:center;color:rgba(255,255,255,.55);text-decoration:none;transition:color .15s,border-color .15s,background .15s;}\
.gnt-b:hover{color:#fff;border-color:rgba(255,255,255,.45);background:rgba(255,255,255,.06);}\
.gnt-b svg{width:11px;height:11px;}\
.gnt-b.wa:hover{color:#25D366;border-color:#25D366;}\
.gnav-out{font:600 11px Inter,sans-serif;color:rgba(255,255,255,.45);background:none;border:1px solid rgba(255,255,255,.14);border-radius:8px;padding:6px 13px;cursor:pointer;margin-left:14px;transition:color .15s,border-color .15s,background .15s;}\
.gnav-out:hover{color:#fff;border-color:rgba(255,255,255,.38);background:rgba(255,255,255,.06);}\
.gnav-theme{flex-shrink:0;width:30px;height:28px;display:inline-flex;align-items:center;justify-content:center;background:none;border:1px solid rgba(255,255,255,.14);border-radius:8px;color:rgba(255,255,255,.6);cursor:pointer;margin-left:14px;transition:color .15s,border-color .15s,background .15s;}\
.gnav-theme:hover{color:#fff;border-color:rgba(255,255,255,.42);background:rgba(255,255,255,.06);}\
.gnav-theme svg{width:15px;height:15px;display:block;}\
/* TUTORIAL: botão discreto, no idioma do Sign out. Aperta p/ só o ícone antes de sumir o WhatsApp do time (_fitTeam) */\
.gnav-tut{flex-shrink:0;display:inline-flex;align-items:center;gap:6px;height:28px;font:600 11px Inter,sans-serif;color:rgba(255,255,255,.5);background:none;border:1px solid rgba(255,255,255,.14);border-radius:8px;padding:0 11px 0 9px;cursor:pointer;margin-left:14px;white-space:nowrap;transition:color .15s,border-color .15s,background .15s;}\
.gnav-tut:hover{color:#fff;border-color:rgba(255,255,255,.38);background:rgba(255,255,255,.06);}\
.gnav-tut svg{width:14px;height:14px;display:block;flex-shrink:0;}\
@media(min-width:901px){.gnav.tut-ico .gnav-tut{width:28px;padding:0;justify-content:center;margin-left:8px;}.gnav.tut-ico .gnav-theme{margin-left:8px;}.gnav.tut-ico .gnav-out{margin-left:10px;}}\
.gnav.tut-ico .gnav-tut-l{display:none;}\
.gnav-rule{height:2px;background:#FF5000;}\
/* Cabeçalhos PRÓPRIOS das páginas: a barra de verdade é esta (.gnav), em QUALQUER largura.\
   Home/News/Stock Guide só repetiam marca+time+Sign out → somem sempre. O .top-bar de M&M e P&P\
   sobrevive no celular porque carrega o "← Sections" (a página compacta ele por conta própria).\
   ⚠️ Estas regras moram no CSS que o topnav.js injeta: se o arquivo não carregar, cada página\
   volta a mostrar o cabeçalho antigo em vez de ficar sem nenhum. */\
.header,.orange-rule,#app>.sticky-header{display:none!important;}\
@media(min-width:901px){.top-bar{display:none!important;}}\
\
/* ═══ CELULAR (≤900px) — a MESMA barra vira compacta + botão ☰ ═══════════════\
   Antes a .gnav era escondida e NADA entrava no lugar: quem abrisse a dash no\
   telefone não tinha como chegar na Market (só existia no menu do desktop).\
   Agora: barra fixa no topo (marca + tema + ☰) e uma folha que desce com o menu\
   inteiro, o time (nome + e-mail + WhatsApp) e o Sign out. */\
.gnav-burger{display:none;width:36px;height:32px;align-items:center;justify-content:center;\
  background:none;border:1px solid rgba(255,255,255,.22);border-radius:8px;color:#fff;cursor:pointer;\
  margin-left:10px;flex-shrink:0;padding:0;}\
.gnav-burger svg{width:18px;height:18px;display:block;}\
.gnav-mob{display:none;position:fixed;left:0;right:0;top:52px;bottom:0;z-index:1900;\
  background:rgba(0,0,0,.45);}\
.gnav-mob.open{display:block;}\
.gnav-sheet{background:#fff;max-height:100%;overflow-y:auto;-webkit-overflow-scrolling:touch;\
  padding:6px 0 26px;box-shadow:0 18px 44px rgba(0,0,0,.34);\
  font-family:Inter,"Segoe UI",Helvetica,Arial,sans-serif;}\
.gnm-cat{font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.1em;color:#8C8C8C;\
  padding:14px 18px 4px;}\
.gnm-cat.on{color:#FF5000;}\
.gnm-a{display:flex;align-items:center;min-height:46px;padding:11px 18px;text-decoration:none;\
  font-size:15px;font-weight:600;color:#2C2C2C;border-bottom:1px solid #EEEDEA;}\
.gnm-a.sub{font-size:14px;font-weight:500;color:#5A5A5A;padding-left:30px;min-height:42px;}\
.gnm-a:active{background:#F4F3F0;}\
/* mesma marca do desktop, no idioma do celular: um traço laranja na borda, sem tinte */\
.gnm-a.on{color:#FF5000;box-shadow:inset 2px 0 0 #FF5000;}\
.gnm-a.adm{color:#FF5000;}\
.gnm-team{padding:2px 18px 0;}\
.gnm-p{display:flex;align-items:center;gap:11px;padding:9px 0;border-bottom:1px solid #EEEDEA;}\
.gnm-av{width:36px;height:36px;border-radius:50%;object-fit:cover;background:#FF5000;color:#fff;\
  font-size:13px;font-weight:700;display:flex;align-items:center;justify-content:center;flex-shrink:0;}\
.gnm-nm{flex:1;min-width:0;font-size:14px;font-weight:600;color:#2C2C2C;\
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}\
.gnm-b{width:36px;height:36px;border-radius:8px;border:1px solid #E3E3E3;display:flex;align-items:center;\
  justify-content:center;color:#8C8C8C;text-decoration:none;flex-shrink:0;}\
.gnm-b svg{width:16px;height:16px;}\
.gnm-b.wa{color:#25D366;border-color:rgba(37,211,102,.45);}\
.gnm-out{display:block;width:calc(100% - 36px);margin:18px 18px 0;padding:13px;border-radius:8px;\
  border:1px solid #E3E3E3;background:#F4F3F0;color:#2C2C2C;font:700 14px Inter,sans-serif;cursor:pointer;}\
html.dark .gnav-sheet{background:#1c2026;}\
html.dark .gnm-a{color:#e8eaed;border-bottom-color:#2b3038;}\
html.dark .gnm-a.sub{color:#a9b0ba;}\
html.dark .gnm-a:active{background:#15171b;}\
html.dark .gnm-p{border-bottom-color:#2b3038;}\
html.dark .gnm-nm{color:#e8eaed;}\
html.dark .gnm-b{border-color:#2b3038;}\
html.dark .gnm-out{background:#15171b;border-color:#2b3038;color:#e8eaed;}\
@media(max-width:900px){\
  .gnav{position:sticky;top:0;height:52px;padding:0 12px;gap:8px;z-index:1800;}\
  .gnav-menu,.gnav-team,.gnav-out{display:none!important;}\
  .gnav-theme{margin-left:auto;}\
  .gnav-tut{margin-left:auto;width:30px;padding:0;justify-content:center;}\
  .gnav-tut-l{display:none;}\
  .gnav.has-tut .gnav-theme{margin-left:8px;}\
  .gnav-burger{display:inline-flex;}\
  .gnav-rule{position:sticky;top:52px;z-index:1799;}\
  body.gnav-locked{overflow:hidden;}\
}\
@media(min-width:901px){.gnav-mob{display:none!important;}}';

  var NAV = '\
<div class="gnav">\
  <a class="gnav-brand" href="/index.html" style="text-decoration:none"><span class="gnav-mark"></span><b>M&amp;M | P&amp;P</b></a>\
  <nav class="gnav-menu">\
    <a class="gn-item" href="/index.html">Home</a>\
    <div class="gn-group" id="gnav-mm"><span class="gn-item">M&amp;M ▾</span><div class="gn-drop"><div class="gn-cat">Steel &amp; Mining</div>\
      <a class="gn-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#overview">Overview</a>\
      <a class="gn-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#parity">Steel prices &amp; parity</a>\
      <a href="/Steel and Mining/steel_sm_dashboard.html#domestic">Domestic Market</a>\
      <a href="/Steel and Mining/steel_sm_dashboard.html#imports">Imports</a>\
      <a href="/Steel and Mining/steel_sm_dashboard.html#exports">Exports</a>\
      <a class="gn-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#oreprices">Iron ore prices &amp; margin</a>\
      <a class="gn-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#ore">Iron ore exports</a>\
      <a class="gn-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#builder">Builder</a></div></div>\
    <div class="gn-group" id="gnav-pp"><span class="gn-item">P&amp;P ▾</span><div class="gn-drop"><div class="gn-cat">Pulp &amp; Paper</div>\
      <a class="gn-desk" style="display:none" href="/Pulp and Paper/pp_dashboard.html#overview">Overview</a>\
      <a href="/Pulp and Paper/pp_dashboard.html#pulp">Pulp</a>\
      <a href="/Pulp and Paper/pp_dashboard.html#paper">Paper &amp; Packaging</a>\
      <a class="gn-desk" style="display:none" href="/Pulp and Paper/pp_dashboard.html#builder">Builder</a></div></div>\
    <a class="gn-item" id="gnav-news" href="/news.html">News Hunter</a>\
    <div class="gn-group" id="gnav-sg"><span class="gn-item">Stock Guide ▾</span><div class="gn-drop"><div class="gn-cat">Stock Guide</div>\
      <a href="/stock-guide.html#comp">Comp Table</a>\
      <a href="/stock-guide.html#sens">Sensitivity</a>\
      <a href="/quarterly.html" class="gn-quarterly" style="display:none">Quarterly</a>\
      <a href="/coverage.html" class="gn-cohub" style="display:none">Coverage</a></div></div>\
    <div class="gn-group gn-solo" id="gnav-market"><a class="gn-item" href="/market.html">Market<span class="gn-caret"> ▾</span></a><div class="gn-drop"><div class="gn-cat">Market</div>\
      <a href="/market.html?tab=performance">Stocks</a>\
      <a href="/market.html?tab=baskets">Baskets</a>\
      <a href="/market.html?tab=commodities">Commodities</a>\
      <a href="/market.html?tab=short">Short Interest</a>\
      <a href="/market.html?tab=buybacks">Buybacks</a>\
      <a href="/market.html?tab=insiders">Insiders</a>\
      <a href="/market.html?tab=filings">Filings</a></div></div>\
    <a class="gn-item" id="gnav-cal" href="/agenda.html">Calendar</a>\
    <a class="gn-item" id="gnav-data" href="/data.html" title="Data sources, freshness and glossary" style="display:none">Data</a>\
    <a class="gn-item gn-admin" id="gnav-scenario" href="/scenario-gen.html" style="display:none">Cenários</a>\
    <a class="gn-item gn-admin" id="gnav-clipinator" href="/clipinator.html" style="display:none">Clipping</a>\
    <a class="gn-item gn-admin" id="gnav-weekly" href="/weekly.html" style="display:none">Weekly</a>\
    <a class="gn-item gn-admin" id="gnav-reports" href="/reports.html" style="display:none">Reports</a>\
    <a class="gn-item gn-admin" id="gnav-admin" href="/admin.html" style="display:none">Admin</a>\
    <span class="gn-ind" aria-hidden="true"></span>\
  </nav>\
  <div class="gnav-team" id="gnav-team"></div>\
  <button class="gnav-tut" id="gnav-tutorial" onclick="__gnavTour(this)" title="Guided tours of the dashboard" aria-label="Tutorial" style="display:none"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 0 1 4.8 1c0 1.6-2.4 2.1-2.4 3.5"/><path d="M12 17.2h.01"/></svg><span class="gnav-tut-l">Tutorial</span></button>\
  <button class="gnav-theme" id="gnav-theme" onclick="__toggleTheme()" title="Toggle dark mode" aria-label="Toggle dark mode"><svg id="gnav-theme-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg></button>\
  <button class="gnav-out" onclick="__gnavOut()">Sign out</button>\
  <button class="gnav-burger" id="gnav-burger" onclick="__gnavMob()" aria-label="Menu" aria-expanded="false" aria-controls="gnav-mob">\
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 6h18M3 12h18M3 18h18"/></svg></button>\
</div><div class="gnav-rule"></div>\
<div class="gnav-mob" id="gnav-mob" onclick="if(event.target===this)__gnavMob(0)">\
  <div class="gnav-sheet">\
    <a class="gnm-a" href="/index.html">Home</a>\
    <div class="gnm-cat" data-tour="m-sectors">Metals &amp; Mining</div>\
    <a class="gnm-a sub gnm-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#overview">Overview</a>\
    <a class="gnm-a sub gnm-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#parity">Steel prices &amp; parity</a>\
    <a class="gnm-a sub" href="/Steel and Mining/steel_sm_dashboard.html#domestic">Domestic Market</a>\
    <a class="gnm-a sub" href="/Steel and Mining/steel_sm_dashboard.html#imports">Imports</a>\
    <a class="gnm-a sub" href="/Steel and Mining/steel_sm_dashboard.html#exports">Exports</a>\
    <a class="gnm-a sub gnm-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#oreprices">Iron ore prices &amp; margin</a>\
    <a class="gnm-a sub gnm-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#ore">Iron ore exports</a>\
    <a class="gnm-a sub gnm-desk" style="display:none" href="/Steel and Mining/steel_sm_dashboard.html#builder">Builder</a>\
    <div class="gnm-cat" data-tour="m-sectors">Pulp &amp; Paper</div>\
    <a class="gnm-a sub gnm-desk" style="display:none" href="/Pulp and Paper/pp_dashboard.html#overview">Overview</a>\
    <a class="gnm-a sub" href="/Pulp and Paper/pp_dashboard.html#pulp">Pulp</a>\
    <a class="gnm-a sub" href="/Pulp and Paper/pp_dashboard.html#paper">Paper &amp; Packaging</a>\
    <a class="gnm-a sub gnm-desk" style="display:none" href="/Pulp and Paper/pp_dashboard.html#builder">Builder</a>\
    <div class="gnm-cat" data-tour="m-sg">Stock Guide</div>\
    <a class="gnm-a sub" href="/stock-guide.html#comp">Comp Table</a>\
    <a class="gnm-a sub" href="/stock-guide.html#sens">Sensitivity</a>\
    <a class="gnm-a sub gnm-quarterly" href="/quarterly.html" style="display:none">Quarterly</a>\
    <a class="gnm-a sub gnm-cohub" href="/coverage.html" style="display:none">Coverage</a>\
    <div class="gnm-cat gnm-mkt" style="display:none">Market</div>\
    <a class="gnm-a sub gnm-mkt" href="/market.html?tab=performance" style="display:none">Stocks</a>\
    <a class="gnm-a sub gnm-mkt" href="/market.html?tab=baskets" style="display:none">Baskets</a>\
    <a class="gnm-a sub gnm-mkt" href="/market.html?tab=commodities" style="display:none">Commodities</a>\
    <a class="gnm-a sub gnm-mkt" href="/market.html?tab=short" style="display:none">Short Interest</a>\
    <a class="gnm-a sub gnm-mkt" href="/market.html?tab=buybacks" style="display:none">Buybacks</a>\
    <a class="gnm-a sub gnm-mkt" href="/market.html?tab=insiders" style="display:none">Insiders</a>\
    <a class="gnm-a sub gnm-mkt" href="/market.html?tab=filings" style="display:none">Filings</a>\
    <div class="gnm-cat">More</div>\
    <a class="gnm-a" href="/news.html">News Hunter</a>\
    <a class="gnm-a gnm-mkt-solo" href="/market.html">Market</a>\
    <a class="gnm-a" href="/agenda.html">Calendar</a>\
    <a class="gnm-a gnm-tut" role="button" tabindex="0" data-nomark onclick="__gnavTour();return false" style="display:none">Tutorial</a>\
    <a class="gnm-a gnm-data" href="/data.html" style="display:none">Data &amp; Glossary</a>\
    <a class="gnm-a adm gnm-admin" href="/scenario-gen.html" style="display:none">Cenários</a>\
    <a class="gnm-a adm gnm-admin" href="/clipinator.html" style="display:none">Clipping</a>\
    <a class="gnm-a adm gnm-admin" href="/weekly.html" style="display:none">Weekly</a>\
    <a class="gnm-a adm gnm-admin" href="/reports.html" style="display:none">Reports</a>\
    <a class="gnm-a adm gnm-admin" href="/admin.html" style="display:none">Admin</a>\
    <div class="gnm-cat">Equity Research</div>\
    <div class="gnm-team" id="gnav-mteam"></div>\
    <button class="gnm-out" onclick="__gnavOut()">Sign out</button>\
  </div>\
</div>';

  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];}); }

  function _ini(n){ return String(n==null?'':n).trim().split(/\s+/).map(function(w){return w[0]||'';})
    .slice(0,2).join('').toUpperCase().replace(/[^A-ZÀ-Ü]/g,'') || '–'; }
  // A foto vem do banco RELATIVA ('assets/team-x.jpg'); as páginas em subpasta ("Steel and Mining/")
  // resolveriam pra pasta errada → 404 e a bolinha virava iniciais. Data URI e URL absoluta passam intactas.
  function _photo(p){ p = String(p==null?'':p); return (!p || /^(data:|https?:|\/)/i.test(p)) ? p : '/'+p; }

  // Assinatura de nomes do cabeçalho MOBILE (a barra global some em ≤900px):
  // news.html usa .brand-team; M&M e P&P usam .top-sub. Mesma fonte de dados → não desencontra.
  function _fillBrandSub(team){
    var txt = team.map(function(p){ return p.name; }).join(' · ');
    ['.brand-team', '.top-sub'].forEach(function(sel){
      var el = document.querySelector(sel); if(el) el.textContent = txt;
    });
  }

  // ── MENU DE CELULAR (☰) ───────────────────────────────────────────────────
  // Sai fechado; abre por cima da página (fixed). Fecha ao clicar num link, no
  // fundo escuro, no Esc, e sozinho se a tela voltar a ser de desktop.
  window.__gnavMob = function(open){
    var m = document.getElementById('gnav-mob'), b = document.getElementById('gnav-burger');
    if(!m) return;
    var on = (open === undefined) ? !m.classList.contains('open') : !!open;
    m.classList.toggle('open', on);
    if(b) b.setAttribute('aria-expanded', on ? 'true' : 'false');
    if(document.body) document.body.classList.toggle('gnav-locked', on);   // trava a rolagem do fundo
  };
  window.__gnavOut = function(){
    try{ var sb=_sb(); if(sb && sb.auth) sb.auth.signOut(); }catch(e){}   // mesmo achador do cliente da página usado pelo revealAdmin
    try{ localStorage.removeItem('ibba_is_admin'); }catch(e){}
    document.cookie = 'sb-access-token=; Max-Age=0; Path=/';
    location.replace('/login.html');
  };

  // Time DENTRO da folha do ☰: aqui cabe o nome inteiro (na barra do desktop ele vira hover).
  function renderMobTeam(team){
    var el = document.getElementById('gnav-mteam'); if(!el) return;
    el.innerHTML = team.map(function(p){
      var ini = esc(p.ini || _ini(p.name)), ph = _photo(p.photo);
      return '<div class="gnm-p">'
        + (ph ? '<img class="gnm-av" src="'+esc(ph)+'" alt="" onerror="this.outerHTML=\'<div class=&quot;gnm-av&quot;>'+ini+'</div>\'">'
              : '<div class="gnm-av">'+ini+'</div>')
        + '<span class="gnm-nm">'+esc(p.name)+'</span>'
        + (p.email ? '<a class="gnm-b" href="mailto:'+esc(p.email)+'" aria-label="E-mail '+esc(p.name)+'">'+SVG_EMAIL+'</a>' : '')
        + (p.wa ? '<a class="gnm-b wa" href="https://wa.me/'+esc(p.wa)+'" target="_blank" rel="noopener" aria-label="WhatsApp '+esc(p.name)+'">'+SVG_WA+'</a>' : '')
        + '</div>';
    }).join('');
  }

  var _teamNow = TEAM_FALLBACK;   // o último time desenhado (o afterParse repassa às assinaturas da página)
  function renderTeam(list){
    var el = document.getElementById('gnav-team'); if(!el) return;
    var team = (list && list.length) ? list : TEAM_FALLBACK;
    _teamNow = team;
    renderMobTeam(team);
    // E5 (2026-10-20): um botão com as fotos sobrepostas + o cartão de contato que ele abre
    var av = function(p, alt){
      var ini = esc(p.ini || _ini(p.name)), ph = _photo(p.photo);
      return ph ? '<img class="gnt-av" src="'+esc(ph)+'" alt="'+(alt ? esc(p.name) : '')+'" onerror="this.outerHTML=\'<span class=&quot;gnt-av&quot;>'+ini+'</span>\'">'
                : '<span class="gnt-av">'+ini+'</span>';
    };
    el.innerHTML = '<button type="button" class="gnt-stack" id="gnt-stack" aria-haspopup="dialog" aria-expanded="false" aria-controls="gnt-pop" title="Research team · contacts">'
      + team.map(function(p){ return av(p, false); }).join('') + '</button>'
      + '<div class="gnt-pop" id="gnt-pop" role="dialog" aria-label="Research team">'
      + team.map(function(p){
          return '<div class="gnt-row">' + av(p, true)
            + '<div class="gnt-who"><b>'+esc(p.name)+'</b>' + (p.email ? '<span>'+esc(p.email)+'</span>' : '') + '</div>'
            + '<div class="gnt-acts">'
            + (p.email ? '<a class="gnt-b" href="mailto:'+esc(p.email)+'" title="E-mail '+esc(p.name)+'" aria-label="E-mail '+esc(p.name)+'">'+SVG_EMAIL+'</a>' : '')
            + (p.wa ? '<a class="gnt-b wa" href="https://wa.me/'+esc(p.wa)+'" target="_blank" rel="noopener" title="WhatsApp '+esc(p.name)+'" aria-label="WhatsApp '+esc(p.name)+'">'+SVG_WA+'</a>' : '')
            + '</div></div>';
        }).join('') + '</div>';
    _fillBrandSub(team); _fitTeam();
  }
  // abre/fecha o cartão do time: clique no grupo alterna; clique fora ou Esc fecha
  function _teamPop(on){
    var b = document.getElementById('gnt-stack'), p = document.getElementById('gnt-pop'); if(!b || !p) return;
    if(on == null) on = !p.classList.contains('open');
    p.classList.toggle('open', !!on); b.setAttribute('aria-expanded', on ? 'true' : 'false');
  }
  document.addEventListener('click', function(e){
    var t = e.target; if(!t || !t.closest) return;
    if(t.closest('#gnt-stack')){ _teamPop(); return; }
    if(!t.closest('#gnt-pop')) _teamPop(false);
  });
  document.addEventListener('keydown', function(e){ if(e.key === 'Escape') _teamPop(false); });

  // A barra tem largura fixa e o time cresce: com 4 analistas os nomes já estouram fora de 1920 e
  // empurram o Sign out p/ FORA da tela (a página não rola na horizontal → botão inalcançável).
  // Degrada em degraus, cedendo o menos importante primeiro e sempre mantendo a bolinha:
  //   nome (fica no hover, via title) → WhatsApp → e-mail. Escala p/ N analistas em qualquer tela.
  function _fitTeam(){
    var g = document.querySelector('.gnav'), t = document.getElementById('gnav-team');
    if(!g || !t) return;
    t.className = 'gnav-team';
    g.classList.remove('tut-ico');
    // 2º degrau: o botão Tutorial perde o rótulo (fica o ícone) antes de o time perder o WhatsApp
    ['compact','tut-ico','tight','bare'].forEach(function(step){
      if(g.scrollWidth > g.clientWidth + 1) (step === 'tut-ico' ? g : t).classList.add(step);
    });
    _placeInd(null, false);   // a barra mudou de largura → o traço laranja volta para baixo do item certo
  }
  var _fitT = null;
  window.addEventListener('resize', function(){ clearTimeout(_fitT); _fitT = setTimeout(_fitTeam, 120); });

  // Time AO VIVO (mesma RPC da home): quem o admin cadastra aparece em TODAS as páginas.
  // Cache em localStorage p/ o 1º paint já sair certo (mesmo padrão do 'ibba_is_admin').
  function _teamCache(){ try{ var s=localStorage.getItem('ibba_team'); var a=s?JSON.parse(s):null;
    return (a && a.length) ? a : null; }catch(e){ return null; } }
  function loadTeam(tries){
    tries = tries || 0;
    var sb=_sb();
    if(sb){ sb.rpc('get_team').then(function(r){
      if(!r || r.error || !Array.isArray(r.data) || !r.data.length) return;   // fail-safe: mantém o que já está na tela
      var list = r.data.map(function(m){
        var fb = null;
        TEAM_FALLBACK.forEach(function(t){ if(t.name === m.name) fb = t; });   // completa foto/contato de quem já era da casa
        return { ini:_ini(m.name), name:m.name, photo:m.photo || (fb?fb.photo:''),
                 email:m.email || (fb?fb.email:'') || '', wa:m.whatsapp || (fb?fb.wa:'') || '' };
      });
      try{ localStorage.setItem('ibba_team', JSON.stringify(list)); }catch(e){}
      renderTeam(list);
    }).catch(function(){}); return; }
    // o sbAuth da página nasce DEPOIS do topnav → espera aparecer (mesma espera do revealAdmin)
    if(tries < 40) setTimeout(function(){ loadTeam(tries+1); }, 150);
  }
  // acha o cliente Supabase da página: `sbAuth` é um `const/let` de topo (NÃO vai pro window) →
  // referenciar direto (typeof guarda contra ReferenceError/TDZ); window.sbAuth como reserva.
  function _sb(){ try{ if(typeof sbAuth!=='undefined' && sbAuth && sbAuth.rpc) return sbAuth; }catch(e){}
    return (window.sbAuth && window.sbAuth.rpc) ? window.sbAuth : null; }
  function _setAdminLinks(show){
    ['gnav-admin','gnav-clipinator','gnav-scenario','gnav-weekly','gnav-reports'].forEach(function(id){ var a=document.getElementById(id); if(a) a.style.display = show ? 'inline-flex' : 'none'; });
    [].slice.call(document.querySelectorAll('.gnm-admin')).forEach(function(a){ a.style.display = show ? 'flex' : 'none'; });
    _fitTeam();   // os 3 botões de admin mudam a largura da barra → re-avalia se os nomes cabem
  }
  // O menu e global e nao consulta o Supabase. A home grava em ibba_data_on quem pode abrir a pagina
  // Data (flag data_page ou admin) - sem isso o cliente veria o item e levaria um 'Unavailable'.
  function _setDataLink(on){
    var d=document.getElementById('gnav-data'); if(d) d.style.display=on?'':'none';
    var m=document.querySelector('.gnm-data'); if(m) m.style.display=on?'':'none';
  }
  // Quarterly virou página própria atrás da flag `quarterly`: a home grava ibba_quarterly_on (mesmo recado
  // do Data) — sem isso o cliente veria o item com a flag desligada e levaria 'Unavailable'.
  function _setQuarterlyLink(on){
    [].slice.call(document.querySelectorAll('.gn-quarterly,.gnm-quarterly')).forEach(function(a){ a.style.display = on ? '' : 'none'; });
  }
  // Coverage (Company Hub: as 20 cobertas + a página de cada empresa) atrás da flag `company_hub`: admin vê sempre; cliente só com
  // a flag (recado em ibba_cohub_on, que a home e as páginas do hub gravam ao ler as flags) — senão levaria 'Unavailable'.
  function _setCohubLink(on){
    [].slice.call(document.querySelectorAll('.gn-cohub,.gnm-cohub')).forEach(function(a){ a.style.display = on ? '' : 'none'; });
  }
  window.__gnavCohub = function(on){ _setCohubLink(!!on); };   // as páginas do hub chamam ao ler as flags
  // Abas internas do Market (Commodities, Short Interest, Buybacks, Insiders, Filings) atrás da flag market_watch:
  // sem ela o próprio Market devolve a Performance, então o menu não oferece o que não abre — "Market" volta a ser
  // o link simples de antes, sem ▾. Recado em ibba_mw_on (a home e o Market gravam ao ler as flags); admin vê sempre.
  function _setMarketTabs(on){
    var g = document.getElementById('gnav-market'); if(g) g.classList.toggle('gn-solo', !on);
    [].slice.call(document.querySelectorAll('.gnm-mkt')).forEach(function(a){ a.style.display = on ? '' : 'none'; });
    var solo = document.querySelector('.gnm-mkt-solo'); if(solo) solo.style.display = on ? 'none' : '';
    _fitTeam();   // a ▾ muda a largura da barra → re-avalia se os nomes do time cabem
  }
  window.__gnavMarketTabs = function(on){ _setMarketTabs(!!on); };   // a home e o Market chamam ao ler as flags
  // Seções que só existem com o Data Desk (Overview, preços por commodity, Builder nas abas de M&M / P&P): o menu só as oferece a
  // quem vê a mesa — admin sempre; cliente com a flag data_desk (recado em ibba_desk, que as páginas de dados e a home gravam ao ler as flags).
  // .gn-nodesk = item só da tela antiga (hoje nenhum: o Prices da SECEX saiu de M&M em 23/11/2026; a regra fica para o próximo).
  function _setDeskLinks(on){ [].slice.call(document.querySelectorAll('.gn-desk,.gnm-desk')).forEach(function(a){ a.style.display = on ? '' : 'none'; });
    [].slice.call(document.querySelectorAll('.gn-nodesk,.gnm-nodesk')).forEach(function(a){ a.style.display = on ? 'none' : ''; }); }
  window.__gnavDesk = function(on){ _setDeskLinks(!!on); };
  function revealAdmin(tries){
    tries = tries || 0;
    try{ _setDataLink(localStorage.getItem('ibba_data_on')==='1' || localStorage.getItem('ibba_is_admin')==='1'); }catch(e){}
    try{ _setQuarterlyLink(localStorage.getItem('ibba_quarterly_on')==='1' || localStorage.getItem('ibba_is_admin')==='1'); }catch(e){}
    try{ _setCohubLink(localStorage.getItem('ibba_cohub_on')==='1' || localStorage.getItem('ibba_is_admin')==='1'); }catch(e){}
    try{ _setMarketTabs(localStorage.getItem('ibba_mw_on')==='1' || localStorage.getItem('ibba_is_admin')==='1'); }catch(e){}
    try{ _setDeskLinks(localStorage.getItem('ibba_desk')==='1' || localStorage.getItem('ibba_is_admin')==='1'); }catch(e){}
    try{ _setTourBtn(_tourOn()); }catch(e){}
    // Cache: aplica o estado admin NA HORA (sem esperar o RPC) → os botões Admin/Clipinator não
    // "pipocam" depois dos demais. Roda ainda dentro do inject(), antes do 1º paint.
    try{ if(localStorage.getItem('ibba_is_admin')==='1') _setAdminLinks(true); }catch(e){}
    var sb=_sb();
    if(sb){ sb.rpc('get_my_role').then(function(r){
      var isAdmin = !!(r && r.data === 'admin');
      try{ localStorage.setItem('ibba_is_admin', isAdmin?'1':'0'); }catch(e){}
      _setAdminLinks(isAdmin);   // reconcilia com a verdade do servidor (mostra p/ admin, esconde se o cache errou)
      if(isAdmin){ _setDataLink(true); _setQuarterlyLink(true); _setDeskLinks(true); }
      try{ _setTourBtn(isAdmin || localStorage.getItem('ibba_tour_on')==='1'); }catch(e){}
      try{ _setMarketTabs(isAdmin || localStorage.getItem('ibba_mw_on')==='1'); }catch(e){}   // cache de admin velho não deixa a ▾ p/ cliente
      try{ _setCohubLink(isAdmin || localStorage.getItem('ibba_cohub_on')==='1'); }catch(e){}   // idem: o item Coverage
    }).catch(function(){}); return; }
    // o sbAuth da página é criado no script DELA, que roda DEPOIS do topnav → espera aparecer (até ~6s).
    // ERA POR ISSO que o botão Admin só surgia na home (que revela por conta própria, com o próprio sbAuth).
    if(tries < 40) setTimeout(function(){ revealAdmin(tries+1); }, 150);
  }
  // ── TUTORIAL (tours guiados) ─────────────────────────────────────────────
  // Motor (tour-lib.js) e textos (tour-content.js) só descem quando alguém usa: clique em "Tutorial",
  // convite da 1ª visita ou tour em andamento atravessando páginas. O vercel.json serve .js com
  // no-store: carregar em toda página seria download à toa. O botão aparece com a flag `tutorial`
  // (recado ibba_tour_on, gravado pela home ao ler as flags) ou para admin.
  function _tourOn(){ try{ return localStorage.getItem('ibba_tour_on')==='1' || localStorage.getItem('ibba_is_admin')==='1'; }catch(e){ return false; } }
  var _tourP = null;
  function _loadTour(){
    if(window.IBBATour && window.IBBA_TOURS) return Promise.resolve(window.IBBATour);
    if(_tourP) return _tourP;
    _tourP = new Promise(function(res, rej){
      var left = 2;
      ['/tour-content.js', '/tour-lib.js'].forEach(function(src){   // async=false: executam NA ORDEM
        var s = document.createElement('script'); s.src = src; s.async = false;
        s.onload = function(){ if(--left === 0){ if(window.IBBATour){ res(window.IBBATour); } else { _tourP = null; rej(new Error('tour-lib')); } } };
        s.onerror = function(){ _tourP = null; rej(new Error('falha ao carregar ' + src)); };
        document.head.appendChild(s);
      });
    });
    return _tourP;
  }
  window.__gnavTour = function(anchor){
    _loadTour().then(function(T){ T.openPanel(anchor && anchor.nodeType === 1 ? anchor : null); })
      .catch(function(e){ console.warn('tutorial:', e); });
  };
  function _setTourBtn(on){
    var b = document.getElementById('gnav-tutorial'); if(b) b.style.display = on ? '' : 'none';
    var g = document.querySelector('.gnav'); if(g) g.classList.toggle('has-tut', !!on);
    [].slice.call(document.querySelectorAll('.gnm-tut')).forEach(function(a){ a.style.display = on ? '' : 'none'; });
    _fitTeam();   // o botão muda a largura da barra → re-avalia se os nomes do time cabem
  }
  window.__gnavTourOn = function(on){ _setTourBtn(!!on); };   // a home chama ao ler as flags
  function _tourBoot(){
    var running = false; try{ running = !!sessionStorage.getItem('ibba_tour_run'); }catch(e){}
    if(running){ _loadTour().then(function(T){ T.resume(); }).catch(function(e){ console.warn('tutorial:', e); }); return; }
    var seen = true; try{ seen = !!localStorage.getItem('ibba_tour_seen'); }catch(e){}
    var here = _path(location.href); if(here === '/' || here === '') here = '/index.html';
    if(seen || here !== '/index.html') return;
    // convite da 1ª visita: espera a home assentar (dados chegando) e confere a flag de novo
    setTimeout(function(){ if(_tourOn()) _loadTour().then(function(T){ T.maybeInvite(); }).catch(function(){}); }, 2500);
  }
  // ── LINHA LARANJA QUE DESLIZA ─────────────────────────────────────────────
  // O traço do item atual é UM elemento só (.gn-ind), posicionado embaixo do item aceso — no mesmo
  // lugar e largura do ::after de antes (margem lida do próprio ::after: 12px, ou 10px entre 901–1100px).
  // No celular a fileira de itens some → sem traço (lá a marca é a borda laranja da folha do ☰).
  function _indBox(item){
    var menu = document.querySelector('.gnav-menu');
    if(!menu || !item) return null;
    var mr = menu.getBoundingClientRect(), ir = item.getBoundingClientRect();
    if(!ir.width || !mr.width) return null;
    var pad = 12; try{ pad = parseFloat(getComputedStyle(item, '::after').left) || 12; }catch(e){}
    return { left: Math.round(ir.left - mr.left + pad), top: Math.round(ir.bottom - mr.top - 2),
             width: Math.max(0, Math.round(ir.width - 2 * pad)) };
  }
  function _placeInd(item, animate){
    var g = document.querySelector('.gnav'), ind = document.querySelector('.gn-ind');
    if(!g || !ind) return;
    var b = _indBox(item || document.querySelector('.gnav-menu .gn-item.on'));
    if(!b){ g.classList.remove('has-ind'); return; }
    var had = g.classList.contains('has-ind');
    var from = { left: ind.style.left, top: ind.style.top, width: ind.style.width };
    ind.style.left = b.left + 'px'; ind.style.top = b.top + 'px'; ind.style.width = b.width + 'px';
    g.classList.add('has-ind');
    if(animate && had && from.left && (from.left !== ind.style.left || from.width !== ind.style.width))
      window.IBBAMotion.animate(ind, [from, { left: ind.style.left, top: ind.style.top, width: ind.style.width }],
                                { duration: 420, easing: MOTION.e.expo, fill: 'none' });
  }

  // ── LINHA DE PROGRESSO ────────────────────────────────────────────────────
  // Troca de página: só aparece se a nova não chegou em 150 ms; corre a 82% em 1,1 s e depois
  // rasteja até 90% em 8 s — nunca diz "pronto" sem estar. Desiste sozinha em 12 s. M&M e P&P
  // chamam IBBAProgress.set(fração) com o download REAL do banco e .done() quando desenham.
  var _prog = { el: null, timer: 0, giveUp: 0, shown: false };
  function _progEl(){
    if(_prog.el && _prog.el.isConnected) return _prog.el;
    var d = document.createElement('div'); d.className = 'ibba-prog'; d.setAttribute('aria-hidden', 'true');
    (document.body || document.documentElement).appendChild(d); _prog.el = d; return d;
  }
  function _progScale(el){ var m = /matrix\(([^,]+)/.exec(getComputedStyle(el).transform || ''); return m ? Math.max(0, Math.min(1, parseFloat(m[1]) || 0)) : 0; }
  function _progStop(){ if(_prog.el && _prog.el.getAnimations) _prog.el.getAnimations().forEach(function(a){ a.cancel(); }); }
  function _progReset(){ clearTimeout(_prog.timer); clearTimeout(_prog.giveUp); _prog.shown = false; _progStop(); }
  function _progStart(){
    if(_reduced()) return;
    _progReset();
    _prog.timer = setTimeout(function(){
      var el = _progEl(); _prog.shown = true;
      var a = el.animate([{ transform: 'scaleX(0)', opacity: 1 }, { transform: 'scaleX(.35)', opacity: 1, offset: .2 }, { transform: 'scaleX(.82)', opacity: 1 }],
                         { duration: 1100, easing: 'cubic-bezier(.1,.6,.3,1)', fill: 'forwards' });
      a.finished.then(function(){
        if(_prog.shown) el.animate([{ transform: 'scaleX(.82)', opacity: 1 }, { transform: 'scaleX(.9)', opacity: 1 }],
                                   { duration: 8000, easing: MOTION.e.decidida, fill: 'forwards' });
      }, function(){});
    }, 150);
    _prog.giveUp = setTimeout(_progDone, 12000);
  }
  function _progSet(f){
    if(_reduced()) return;
    clearTimeout(_prog.timer); clearTimeout(_prog.giveUp);
    var el = _progEl(), cur = _prog.shown ? _progScale(el) : 0, to = Math.max(cur, Math.min(1, +f || 0));
    _progStop(); _prog.shown = true;
    el.animate([{ transform: 'scaleX(' + cur + ')', opacity: 1 }, { transform: 'scaleX(' + to + ')', opacity: 1 }],
               { duration: 240, easing: MOTION.e.decidida, fill: 'forwards' });
  }
  function _progDone(){
    clearTimeout(_prog.timer); clearTimeout(_prog.giveUp);
    if(!_prog.shown || !_prog.el) return;
    var el = _prog.el, cur = _progScale(el);
    _progStop(); _prog.shown = false;
    el.animate([{ transform: 'scaleX(' + cur + ')', opacity: 1 }, { transform: 'scaleX(1)', opacity: 1, offset: .6 }, { transform: 'scaleX(1)', opacity: 0 }],
               { duration: 420, easing: MOTION.e.decidida, fill: 'forwards' });
  }
  window.IBBAProgress = { start: _progStart, set: _progSet, done: _progDone };

  // ── SELEÇÃO QUE DESLIZA (onda 3, 2026-10-19) ──────────────────────────────
  // IBBASlide.watch(caixa, 'seletor dos itens', {active:'active'}): UM bloco (.ibba-slide) atrás dos
  // itens, no lugar e no tamanho do item ativo. Quando a classe ativa muda de item — seja qual for o
  // código da página que a mudou —, o bloco corre do antigo ao novo (420 ms, expo) em vez de piscar.
  // A cara do bloco (cor, canto) e o "apagar o fundo próprio do item ativo" ficam no CSS da página,
  // pela classe .ibba-slide-on que a caixa ganha. Item escondido/sem tamanho → o bloco some.
  window.IBBASlide = {
    watch: function(box, itemSel, o){
      if(!box) return null;
      o = o || {};
      var on = o.active || 'active';
      var ind = document.createElement('span');
      ind.className = 'ibba-slide'; ind.setAttribute('aria-hidden', 'true');
      box.insertBefore(ind, box.firstChild);
      if(getComputedStyle(box).position === 'static') box.style.position = 'relative';
      var cur = null;
      function box4(el){ return { left: el.offsetLeft + 'px', top: el.offsetTop + 'px', width: el.offsetWidth + 'px', height: el.offsetHeight + 'px' }; }
      function place(animate){
        var a = box.querySelector(itemSel + '.' + on);
        if(!a || !a.offsetWidth){ box.classList.remove('ibba-slide-on'); cur = null; return; }
        var to = box4(a);
        var from = (cur && box.classList.contains('ibba-slide-on')) ? { left: ind.style.left, top: ind.style.top, width: ind.style.width, height: ind.style.height } : null;
        ind.style.left = to.left; ind.style.top = to.top; ind.style.width = to.width; ind.style.height = to.height;
        box.classList.add('ibba-slide-on');
        if(animate && from && cur !== a) window.IBBAMotion.animate(ind, [from, to], { duration: 420, easing: MOTION.e.expo, fill: 'none' });
        cur = a;
      }
      // classe dos ITENS (não da caixa: a própria caixa ganha .ibba-slide-on e entraria em laço)
      var mo = new MutationObserver(function(){ place(true); });
      // um item que APARECE, some ou muda de largura (aba que só existe com uma flag e entra depois que a resposta
      // do banco chega; fonte que termina de carregar) empurra os vizinhos: o bloco tem de acompanhar. Sem isto ele
      // ficava parado em cima da aba errada e o nome da aba ativa sumia (letra branca sem fundo) — 19/11/2026.
      var ro = null; try{ ro = new ResizeObserver(function(){ place(false); }); }catch(e){}
      function hook(){
        mo.disconnect(); if(ro) ro.disconnect();
        [].slice.call(box.querySelectorAll(itemSel)).forEach(function(b){ mo.observe(b, { attributes: true, attributeFilter: ['class'] }); if(ro) ro.observe(b); });
        if(ro) ro.observe(box);
      }
      // grupo que a página RECRIA (innerHTML — ex.: os produtos do P&P a cada seção): o bloco volta para a
      // caixa e passa a vigiar os itens novos; sem animação, porque não houve troca de opção
      try{ new MutationObserver(function(){
        if(ind.parentNode !== box) box.insertBefore(ind, box.firstChild);
        hook(); cur = null; place(false);
      }).observe(box, { childList: true }); }catch(e){}
      hook();
      window.addEventListener('resize', function(){ place(false); });
      if(document.fonts && document.fonts.ready) document.fonts.ready.then(function(){ place(false); });
      place(false);
      return { place: place };
    }
  };

  // ── NÚMERO QUE ROLA (onda 3) ──────────────────────────────────────────────
  // IBBANumber.roll(el, 'antes', 'depois', subiu): preço ao vivo que muda — só as CASAS que mudaram
  // entram rolando (de baixo quando sobe, de cima quando cai), 320 ms em cascata de 30 ms, como um
  // placar. Textos de tamanho diferente (99,95 → 100,10) só trocam, sem rolar.
  window.IBBANumber = {
    roll: function(el, oldS, newS, up){
      oldS = String(oldS == null ? '' : oldS); newS = String(newS == null ? '' : newS);
      if(!el || _reduced() || oldS === newS || oldS.length !== newS.length) return false;
      var h = '', n = 0;
      for(var i = 0; i < newS.length; i++){
        var c = newS.charAt(i);
        if(c !== oldS.charAt(i) && /\d/.test(c)){ h += '<span class="ibba-odo"><span>' + c + '</span></span>'; n++; }
        else h += esc(c);
      }
      if(!n) return false;
      el.innerHTML = h;
      [].slice.call(el.querySelectorAll('.ibba-odo>span')).forEach(function(d, k){
        window.IBBAMotion.animate(d, [{ transform: 'translateY(' + (up ? '100%' : '-100%') + ')', opacity: 0 }, { transform: 'none', opacity: 1 }],
                                  { duration: 320, delay: k * 30, easing: MOTION.e.expo, fill: 'backwards' });
      });
      return true;
    }
  };

  // ── BOTÃO QUE AFUNDA ──────────────────────────────────────────────────────
  // Todo botão, aba e pílula encolhe 3% enquanto está apertado (cartão grande, 1,5%) em 140 ms e volta
  // ao soltar. Feito com Web Animations na propriedade `scale` (e não com :active de CSS) porque as
  // páginas declaram `transition` próprias que engoliriam a do toque — assim não briga com CSS nenhum.
  // `data-sem-toque` no elemento (ou num pai) desliga.
  var PRESS = 'button,[role="button"],[role="tab"],summary,input[type="button"],input[type="submit"],.gn-item,.gn-drop a,.gnm-a,.sc-main,.sector-tab,.fbtn,.snav-btn,.itab';
  var _press = null;
  function _pressEnd(){
    var p = _press; _press = null;
    if(!p) return;
    var cur = 1; try{ cur = parseFloat(getComputedStyle(p.el).scale) || 1; }catch(e){}
    try{ p.a.cancel(); }catch(e){}
    if(cur < 1) try{ p.el.animate([{ scale: String(cur) }, { scale: '1' }], { duration: MOTION.t.toque, easing: MOTION.e.decidida }); }catch(e){}
  }
  function _pressStart(e){
    if(e.button !== 0 || _reduced()) return;
    var el = e.target && e.target.closest ? e.target.closest(PRESS) : null;
    if(!el || el.disabled || el.getAttribute('aria-disabled') === 'true' || el.closest('[data-sem-toque]')) return;
    if(el.classList.contains('sc-main')){ var card = el.closest('.sector-card'); if(card) el = card; }   // cartão de setor: afunda inteiro
    var r = el.getBoundingClientRect(), s = (r.width > 260 || r.height > 90) ? .985 : .97;
    _pressEnd();
    try{ _press = { el: el, a: el.animate([{ scale: '1' }, { scale: String(s) }], { duration: MOTION.t.toque, easing: MOTION.e.decidida, fill: 'forwards' }) }; }
    catch(err){ _press = null; }
  }

  // ── TROCA DE PÁGINA ───────────────────────────────────────────────────────
  // Clique num link que leva a OUTRA página: o item de destino acende e o traço corre na hora; se a
  // página nova demorar, surge a linha de progresso. Não faz nada quando só a #âncora muda, quando abre
  // em outra aba, quando é arquivo para baixar ou quando a página tratou o clique sozinha (o Market troca
  // de aba sem recarregar) — por isso decide DEPOIS que todos os ouvintes do clique rodaram.
  function _home(p){ return (p === '/' || p === '') ? '/index.html' : p; }
  function _itemForUrl(href){
    var target = _home(_path(href)), hit = null;
    [].slice.call(document.querySelectorAll('.gnav-menu a.gn-item')).forEach(function(a){ if(!hit && _home(_path(a.href)) === target) hit = a; });
    if(hit) return hit;
    [].slice.call(document.querySelectorAll('.gnav-menu .gn-group')).forEach(function(g){
      if(hit) return;
      var any = [].slice.call(g.querySelectorAll('.gn-drop a')).some(function(a){ return _home(_path(a.href)) === target; });
      if(any) hit = g.querySelector('.gn-item');
    });
    return hit;
  }
  var _lastNav = '';
  function _onNavClick(e){
    if(e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
    if(!a || (a.target && a.target !== '_self') || a.hasAttribute('download')) return;
    var u; try{ u = new URL(a.href, location.href); }catch(err){ return; }
    if(u.origin !== location.origin || !/^https?:$/.test(u.protocol)) return;
    if(/\.(png|jpe?g|svg|webp|gif|ico|pdf|xlsx?|csv|ics|txt|json|zip|db|gz)$/i.test(u.pathname)) return;
    if(_home(_path(u.href)) === _home(_path(location.href)) && u.search === location.search) return;   // só a #âncora
    setTimeout(function(){
      if(e.defaultPrevented) return;                         // a página tratou o clique (não vai haver viagem)
      _lastNav = u.href;
      var item = _itemForUrl(u.href);
      if(item){
        [].slice.call(document.querySelectorAll('.gnav-menu .gn-item.on')).forEach(function(x){ if(x !== item) x.classList.remove('on'); });
        item.classList.add('on');
        _placeInd(item, true);
      }
      _progStart();
    }, 0);
  }
  // CARTÃO DE SETOR → FAIXA: na saída da home para o M&M/P&P o cartão ganha os nomes da faixa
  // (ibba-sector / ibba-sector-title) e o navegador faz o voo; na volta, a home dá os nomes ao cartão
  // antes do 1º desenho. Os nomes só existem durante a viagem — senão o cartão viajaria sozinho em
  // qualquer troca de página.
  function _sectorOf(url){
    var p = _path(url || '');
    if(p.indexOf('/steel and mining/steel_sm_dashboard.html') !== -1 || /\/steel\.html$/.test(p)) return 'steel';
    if(p.indexOf('/pulp and paper/pp_dashboard.html') !== -1 || /\/pp\.html$/.test(p)) return 'pp';
    if(/\/stock-guide\.html$/.test(p)) return 'sg';   // ambiente novo (nov/2026): o Stock Guide também tem faixa
    return '';
  }
  function _nameSector(sec, on){
    var card = sec ? document.querySelector('.sc-card[data-flag="' + (sec === 'sg' ? 'stock_guide' : 'sector_' + sec) + '"]') : null;
    if(!card) return false;
    var t = card.querySelector('.sector-card-title');
    card.style.viewTransitionName = on ? 'ibba-sector' : '';
    if(t) t.style.viewTransitionName = on ? 'ibba-sector-title' : '';
    return !!on && card.getClientRects().length > 0;
  }
  function _clearSector(){ _nameSector('steel', false); _nameSector('pp', false); _nameSector('sg', false); }
  window.addEventListener('pageswap', function(e){
    if(!e.viewTransition) return;
    var to = _lastNav; try{ if(e.activation && e.activation.entry && e.activation.entry.url) to = e.activation.entry.url; }catch(err){}
    _nameSector(_sectorOf(to), true);
  });
  window.addEventListener('pagereveal', function(e){
    if(!e.viewTransition) return;
    var from = '';
    try{ from = (window.navigation && navigation.activation && navigation.activation.from && navigation.activation.from.url) || document.referrer || ''; }catch(err){}
    if(_nameSector(_sectorOf(from), true)) e.viewTransition.finished.then(_clearSector, _clearSector);
    // ENTRADA NO AMBIENTE (nov/2026): veio da home para uma página com faixa → o conteúdo sobe de mais fundo, atrás da faixa
    try{ var _pf = _home(_path(from)); if(_pf === '/index.html' && _sectorOf(location.href)){ var _h = document.documentElement; _h.classList.add('ibba-chega');
      var _tira = function(){ _h.classList.remove('ibba-chega'); }; e.viewTransition.finished.then(_tira, _tira); } }catch(err){}
  });
  // voltou pelo "Voltar" com a página guardada na memória (bfcache): desfaz o que o clique de saída mexeu
  window.addEventListener('pageshow', function(e){
    if(!e.persisted) return;
    _progReset(); _clearSector();
    [].slice.call(document.querySelectorAll('.gnav-menu > a.gn-item')).forEach(function(a){ a.classList.remove('on'); });
    _markCurrent(); _placeInd(null, false);
  });

  function inject(){
    if(document.querySelector('.gnav')) return;
    var st=document.createElement('style'); st.textContent=CSS; document.head.appendChild(st);
    var orig=document.body.firstChild;
    var wrap=document.createElement('div'); wrap.innerHTML=NAV;
    [].slice.call(wrap.childNodes).forEach(function(n){ document.body.insertBefore(n, orig); });  // barra + régua no topo, em ordem
    renderTeam(_teamCache()); revealAdmin(); loadTeam(); if(window.__syncThemeIcon) window.__syncThemeIcon();
    _markCurrent();
    // cascata do menu suspenso: cada linha sabe a sua vez (--i)
    [].slice.call(document.querySelectorAll('.gn-drop')).forEach(function(d){
      [].slice.call(d.children).forEach(function(c, i){ c.style.setProperty('--i', i); });
    });
    _placeInd(null, false);
    document.addEventListener('click', _onNavClick);
    document.addEventListener('pointerdown', _pressStart, true);
    ['pointerup', 'pointercancel', 'dragstart'].forEach(function(t){ document.addEventListener(t, _pressEnd, true); });
    window.addEventListener('blur', _pressEnd);
    if(document.fonts && document.fonts.ready) document.fonts.ready.then(function(){ _fitTeam(); });   // Inter chegou → larguras finais
    var mob = document.getElementById('gnav-mob');
    if(mob) mob.addEventListener('click', function(e){
      var a = e.target && e.target.closest ? e.target.closest('a') : null;
      if(a) window.__gnavMob(0);                                   // escolheu um destino → fecha a folha
    });
    window.addEventListener('hashchange', function(){ _markCurrent(); _placeInd(null, false); });   // trocou de seção → a luz acompanha
    // menu suspenso: escolheu um destino → a lista fecha (.gn-shut no CSS); reabre quando o mouse sai e volta
    [].slice.call(document.querySelectorAll('.gn-group')).forEach(function(g){
      g.addEventListener('click', function(e){
        if(e.ctrlKey || e.metaKey || e.shiftKey) return;     // abriu em nova aba: quem clicou continua no menu
        if(e.target && e.target.closest && e.target.closest('.gn-drop a')) g.classList.add('gn-shut');
      });
      g.addEventListener('mouseleave', function(){ g.classList.remove('gn-shut'); });
    });
    document.addEventListener('keydown', function(e){ if(e.key === 'Escape') window.__gnavMob(0); });
    window.addEventListener('resize', function(){ if(window.innerWidth > 900) window.__gnavMob(0); });
  }
  // ── "LUZ LARANJA" NA ABA ATUAL ────────────────────────────────────────────
  // Acende (classe .on) o item da barra do desktop, o item da folha do celular E, quando a
  // página mora dentro de um menu (M&M / P&P / Stock Guide), o PAI do menu + a linha certa
  // da lista. Compara só o PATHNAME (as âncoras #prices/#pulp são seções da mesma página).
  function _path(url){
    try{ return decodeURIComponent(new URL(url, location.href).pathname).toLowerCase(); }
    catch(e){ try{ return new URL(url, location.href).pathname.toLowerCase(); }catch(_){ return ''; } }
  }
  // aba interna que o endereço abre (?tab= — só o Market usa); '' quando não tem
  function _tab(url){ try{ return (new URL(url, location.href).searchParams.get('tab') || '').toLowerCase(); }catch(e){ return ''; } }
  function _markCurrent(){
    var here = _path(location.href);
    if(here === '/' || here === '') here = '/index.html';    // a raiz É a home
    if(here === '/company.html') here = '/coverage.html';     // a página de uma empresa mora dentro de Coverage
    var hash0 = (location.hash || '').toLowerCase();
    var tab0 = _tab(location.href) || 'performance';         // Market sem ?tab= está na Performance
    // folha do celular: mesma régua do desktop — link de seção acende só com a #âncora igual
    // (senão as 4 linhas do M&M acendiam juntas); o TÍTULO do grupo marca "você está aqui".
    [].slice.call(document.querySelectorAll('.gnm-a')).forEach(function(a){
      if(a.hasAttribute('data-nomark')) return;                // linha que é botão (Tutorial), não destino
      if(_path(a.href) !== here) return;
      var h = ''; try{ h = (new URL(a.href, location.href).hash || '').toLowerCase(); }catch(e){}
      var t = _tab(a.href);                                  // abas do Market: acende só a do ?tab= aberto
      a.classList.toggle('on', t ? t === tab0 : (!h || h === hash0));
      var cat = a.previousElementSibling;                    // sobe até o rótulo do grupo
      while(cat && !cat.classList.contains('gnm-cat')) cat = cat.previousElementSibling;
      if(cat && a.classList.contains('sub')) cat.classList.add('on');
    });
    // barra do desktop: links diretos (Home, News Hunter, Market, Calendar, Admin…)
    [].slice.call(document.querySelectorAll('.gnav-menu a.gn-item')).forEach(function(a){
      if(_path(a.href) === here) a.classList.add('on');
    });
    // menus: o PAI acende se qualquer destino dele for esta página; DENTRO da lista acende só
    // a linha da seção aberta (mesma #âncora) — senão as 4 linhas do M&M acendiam juntas.
    var hash = (location.hash || '').toLowerCase();
    [].slice.call(document.querySelectorAll('.gn-group')).forEach(function(g){
      var hit = false;
      [].slice.call(g.querySelectorAll('.gn-drop a')).forEach(function(a){
        var same = _path(a.href) === here;
        if(same) hit = true;
        var h = '';
        try{ h = (new URL(a.href, location.href).hash || '').toLowerCase(); }catch(e){}
        var t = _tab(a.href);                                // Market ▾: a régua é o ?tab=, não a #âncora
        a.classList.toggle('on', same && (t ? t === tab0 : (!!hash && h === hash)));
      });
      var head = g.querySelector('.gn-item'); if(head) head.classList.toggle('on', hit);
    });
  }
  // o Market troca de aba SEM recarregar (history.replaceState não dispara evento nenhum) → ele chama isto
  window.__gnavMarkCurrent = function(){ _markCurrent(); _placeInd(null, false); };

  // ── QUANDO ENTRAR ─────────────────────────────────────────────────────────
  // A barra entra assim que o <body> NASCE, antes do 1º desenho da página (o topnav roda no <head>).
  // É isso que deixa a transição entre páginas encontrar a barra pronta na página nova — se ela só
  // entrasse no DOMContentLoaded, a página nova apareceria sem barra e ela "piscaria" por cima.
  // O que depende do HTML da página inteiro (assinaturas do time no cabeçalho de celular, convite do
  // tutorial) espera o DOMContentLoaded, como antes.
  function _whenBody(fn){
    if(document.body){ fn(); return; }
    try{
      var mo = new MutationObserver(function(){ if(document.body){ mo.disconnect(); fn(); } });
      mo.observe(document.documentElement, { childList: true });
    }catch(e){}
  }
  var _parsed = false;
  function afterParse(){
    if(_parsed) return; _parsed = true;
    inject();                                   // garantia: se o observador não pegou o <body>, entra agora
    _fillBrandSub(_teamNow);                    // .brand-team / .top-sub só existem com o HTML inteiro
    try{ _tourBoot(); }catch(e){}
    _fitTeam();
  }
  _whenBody(inject);
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', afterParse);
  else afterParse();
})();
