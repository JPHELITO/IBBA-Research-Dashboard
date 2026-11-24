-- =============================================================================
-- COMPANY HUB · ETAPA 0 — cadastro único das empresas + a Vale de volta ao Quarterly + lucro consolidado
--
-- Rodar no SQL Editor do Supabase (projeto mmhkqkpjrvyxovpihnio), DEPOIS de admin/supabase_quarterly.sql e
-- admin/supabase_quarterly_v2.sql (este arquivo redefine 4 funções de lá). Idempotente: pode rodar de novo.
-- REQUER: is_admin(), dashboard_flags, stock_guide_companies, quarterly_kpis, quarterly_imports/_series,
--         quarterly_annotations, quarterly_fx (todos já existem em produção).
--
-- O QUE FAZ (nada é apagado; nenhum número existente muda):
--   1. companies + company_aliases: cada empresa ganha uma chave fixa (vale, aura…) e a lista dos nomes pelos
--      quais cada parte da dashboard a conhece (Stock Guide VALE · robô da CVM VALE3 · Yahoo VALE3.SA…).
--      Padrão da casa: RLS ligado SEM policy (ninguém lê a tabela direto); leitura por RPC.
--   2. _q_filed_ticker passa a usar o cadastro → a Vale (VALE3 na CVM, VALE no Stock Guide) volta ao Quarterly.
--   3. Gatilho: renomear uma empresa no Stock Guide registra o nome novo como vigente e GUARDA o antigo como
--      apelido → um renomear nunca mais tira a empresa de nenhuma tela.
--   4. quarterly_kpis.net_income_consolidated (3.11 da CVM, lucro com os minoritários). A coluna net_income
--      continua sendo o lucro dos acionistas (3.11.01); quando a empresa não informa a divisão, o robô passa a
--      deixar net_income vazio ("not disclosed") em vez de trocar de definição sem avisar — e o consolidado fica
--      aqui, na sua coluna. Quem preenche é o robô (_shared/quarterly.py); este SQL só cria a coluna.
--   5. get_quarterly_boot / _company / _metric: as mesmas de supabase_quarterly_v2.sql + o campo 'nic'
--      (consolidado) no "as filed". Nada mais muda nelas.
--   6. get_company_registry(): o cadastro para as páginas (≈ 6 KB, sem número de mercado).
--
-- DESFAZER (na ordem):
--   drop trigger if exists sg_company_alias_follow on public.stock_guide_companies;
--   drop function if exists public._co_follow_sg_rename();
--   -- e rodar de novo admin/supabase_quarterly_v2.sql (volta _q_filed_ticker e as 3 RPCs antigas: a Vale sai de novo)
--   drop function if exists public.get_company_registry();
--   drop function if exists public.co_alias(text, text);
--   drop function if exists public.co_of(text, text);
--   drop table if exists public.company_aliases;
--   drop table if exists public.companies;
--   alter table public.quarterly_kpis drop column if exists net_income_consolidated;
-- =============================================================================

-- ───────────── 1) CADASTRO ─────────────
create table if not exists public.companies (
  co            text primary key check (co ~ '^[a-z][a-z0-9_]{1,30}$'),  -- chave fixa: vale, aura, klabin…
  name          text not null,                    -- nome curto da tela
  legal_name    text,                             -- razão social (CVM)
  sector        text,                             -- iron_ore | steel | copper | gold | pulp_paper | rare_earths
  regulator     text,                             -- cvm | sec | … (de onde vêm as demonstrações)
  cvm_code      text,                             -- código CVM (CD_CVM)
  cnpj          text,
  sec_cik       bigint,
  display_ccy   text,                             -- moeda de exibição (a do modelo do analista)
  covered       boolean not null default true,    -- false = só existe nos robôs (ex.: holdings BRAP4/GOAU4)
  display_order int,
  updated_at    timestamptz not null default now()
);
alter table public.companies enable row level security;

create table if not exists public.company_aliases (
  system     text not null check (system in ('sg', 'filed', 'b3', 'yahoo', 'news')),
  alias      text not null check (alias = upper(btrim(alias)) and alias <> ''),
  co         text not null references public.companies (co) on update cascade on delete cascade,
  is_primary boolean not null default false,      -- o nome VIGENTE da empresa naquele sistema
  note       text,
  created_at timestamptz not null default now(),
  primary key (system, alias)
);
alter table public.company_aliases enable row level security;
create index if not exists company_aliases_co_idx on public.company_aliases (co, system);
-- um vigente por empresa e sistema
create unique index if not exists company_aliases_primary_uq on public.company_aliases (co, system) where is_primary;

-- >>> SEMEIO (gerado por _shared/company_registry.py --gerar a partir de _shared/company_registry.json; não editar à mão)
insert into public.companies (co, name, legal_name, sector, regulator, cvm_code, cnpj, sec_cik, display_ccy, covered, display_order) values
  ('vale', 'Vale', 'VALE S.A.', 'iron_ore', 'cvm', '004170', '33.592.510/0001-54', 917851, 'USD', true, 1),
  ('cmin', 'CSN Mineração', 'CSN MINERAÇÃO S.A.', 'iron_ore', 'cvm', '025585', '08.902.291/0001-15', null, 'BRL', true, 2),
  ('gmexico', 'Grupo México', null, 'copper', null, null, null, null, 'USD', true, 3),
  ('scco', 'Southern Copper', null, 'copper', 'sec', null, null, 1001838, 'USD', true, 4),
  ('aura', 'Aura Minerals', 'AURA MINERALS INC.', 'gold', 'cvm', '080187', '07.857.093/0001-14', 1468642, 'USD', true, 5),
  ('csn', 'CSN', 'CIA SIDERURGICA NACIONAL', 'steel', 'cvm', '004030', '33.042.730/0001-04', 1049659, 'BRL', true, 6),
  ('gerdau', 'Gerdau', 'GERDAU S.A.', 'steel', 'cvm', '003980', '33.611.500/0001-19', 1073404, 'BRL', true, 7),
  ('ternium', 'Ternium', null, 'steel', null, null, null, 1342874, 'USD', true, 8),
  ('usiminas', 'Usiminas', 'USINAS SID DE MINAS GERAIS S.A.-USIMINAS', 'steel', 'cvm', '014320', '60.894.730/0001-05', null, 'BRL', true, 9),
  ('suzano', 'Suzano', 'SUZANO S.A.', 'pulp_paper', 'cvm', '013986', '16.404.287/0001-55', 909327, 'BRL', true, 10),
  ('klabin', 'Klabin', 'KLABIN S.A.', 'pulp_paper', 'cvm', '012653', '89.637.490/0001-45', null, 'BRL', true, 11),
  ('irani', 'Irani', 'IRANI PAPEL E EMBALAGEM S.A.', 'pulp_paper', 'cvm', '002429', '92.791.243/0001-03', null, 'BRL', true, 12),
  ('cmpc', 'CMPC', null, 'pulp_paper', null, null, null, null, 'USD', true, 13),
  ('copec', 'Copec', null, 'pulp_paper', null, null, null, null, 'USD', true, 14),
  ('aclara', 'Aclara Resources', null, 'rare_earths', null, null, null, null, 'USD', true, 15),
  ('viridis', 'Viridis Mining', null, 'rare_earths', null, null, null, null, 'USD', true, 16),
  ('hudbay', 'Hudbay Minerals', null, 'copper', null, null, null, null, null, true, 17),
  ('lundin', 'Lundin Mining', null, 'copper', null, null, null, null, null, true, 18),
  ('capstone', 'Capstone Copper', null, 'copper', null, null, null, null, null, true, 19),
  ('ero', 'Ero Copper', null, 'copper', null, null, null, null, null, true, 20),
  ('bradespar', 'Bradespar', 'BRADESPAR S.A.', 'iron_ore', 'cvm', null, '03.847.461/0001-92', null, 'BRL', false, 90),
  ('gerdau_met', 'Metalúrgica Gerdau', 'METALÚRGICA GERDAU S.A.', 'steel', 'cvm', null, '92.690.783/0001-09', null, 'BRL', false, 91)
on conflict (co) do update set name = excluded.name, legal_name = excluded.legal_name, sector = excluded.sector, regulator = excluded.regulator, cvm_code = excluded.cvm_code, cnpj = excluded.cnpj, sec_cik = excluded.sec_cik, display_ccy = excluded.display_ccy, covered = excluded.covered, display_order = excluded.display_order, updated_at = now();
-- apelidos: só ACRESCENTA (on conflict do nothing) — rodar de novo nunca desfaz um renomear que o banco já registrou
insert into public.company_aliases (system, alias, co, is_primary) values
  ('sg', 'VALE', 'vale', true),
  ('sg', 'VALE3', 'vale', false),
  ('filed', 'VALE3', 'vale', true),
  ('b3', 'VALE3', 'vale', true),
  ('yahoo', 'VALE', 'vale', true),
  ('yahoo', 'VALE3.SA', 'vale', false),
  ('news', 'VALE', 'vale', true),
  ('sg', 'CMIN3', 'cmin', true),
  ('filed', 'CMIN3', 'cmin', true),
  ('b3', 'CMIN3', 'cmin', true),
  ('yahoo', 'CMIN3.SA', 'cmin', true),
  ('news', 'CMIN', 'cmin', true),
  ('sg', 'GMEXICOB', 'gmexico', true),
  ('sg', 'GMEX', 'gmexico', false),
  ('yahoo', 'GMEXICOB.MX', 'gmexico', true),
  ('news', 'GRUPO MEXICO', 'gmexico', true),
  ('sg', 'SCCO', 'scco', true),
  ('filed', 'SCCO', 'scco', true),
  ('yahoo', 'SCCO', 'scco', true),
  ('news', 'SOUTHERN COPPER', 'scco', true),
  ('sg', 'AUGO', 'aura', true),
  ('sg', 'AURA33', 'aura', false),
  ('filed', 'AURA33', 'aura', true),
  ('b3', 'AURA33', 'aura', true),
  ('yahoo', 'AUGO', 'aura', true),
  ('yahoo', 'AURA33.SA', 'aura', false),
  ('news', 'AURA', 'aura', true),
  ('sg', 'CSNA3', 'csn', true),
  ('filed', 'CSNA3', 'csn', true),
  ('b3', 'CSNA3', 'csn', true),
  ('yahoo', 'CSNA3.SA', 'csn', true),
  ('news', 'CSN', 'csn', true),
  ('sg', 'GGBR4', 'gerdau', true),
  ('filed', 'GGBR4', 'gerdau', true),
  ('b3', 'GGBR4', 'gerdau', true),
  ('b3', 'GGBR3', 'gerdau', false),
  ('yahoo', 'GGBR4.SA', 'gerdau', true),
  ('yahoo', 'GGB', 'gerdau', false),
  ('news', 'GERDAU', 'gerdau', true),
  ('sg', 'TX', 'ternium', true),
  ('yahoo', 'TX', 'ternium', true),
  ('news', 'TERNIUM', 'ternium', true),
  ('sg', 'USIM5', 'usiminas', true),
  ('filed', 'USIM5', 'usiminas', true),
  ('b3', 'USIM5', 'usiminas', true),
  ('b3', 'USIM3', 'usiminas', false),
  ('b3', 'USIM6', 'usiminas', false),
  ('yahoo', 'USIM5.SA', 'usiminas', true),
  ('news', 'USIMINAS', 'usiminas', true),
  ('sg', 'SUZB3', 'suzano', true),
  ('filed', 'SUZB3', 'suzano', true),
  ('b3', 'SUZB3', 'suzano', true),
  ('yahoo', 'SUZB3.SA', 'suzano', true),
  ('news', 'SUZANO', 'suzano', true),
  ('sg', 'KLBN11', 'klabin', true),
  ('filed', 'KLBN11', 'klabin', true),
  ('b3', 'KLBN11', 'klabin', true),
  ('b3', 'KLBN3', 'klabin', false),
  ('b3', 'KLBN4', 'klabin', false),
  ('yahoo', 'KLBN11.SA', 'klabin', true),
  ('news', 'KLABIN', 'klabin', true),
  ('sg', 'RANI3', 'irani', true),
  ('filed', 'RANI3', 'irani', true),
  ('b3', 'RANI3', 'irani', true),
  ('yahoo', 'RANI3.SA', 'irani', true),
  ('news', 'IRANI', 'irani', true),
  ('sg', 'CMPC', 'cmpc', true),
  ('yahoo', 'CMPC.SN', 'cmpc', true),
  ('news', 'CMPC', 'cmpc', true),
  ('sg', 'COPEC', 'copec', true),
  ('yahoo', 'COPEC.SN', 'copec', true),
  ('news', 'COPEC', 'copec', true),
  ('sg', 'ARA', 'aclara', true),
  ('yahoo', 'ARA.TO', 'aclara', true),
  ('news', 'ACLARA', 'aclara', true),
  ('sg', 'VMM', 'viridis', true),
  ('yahoo', 'VMM.AX', 'viridis', true),
  ('news', 'VIRIDIS', 'viridis', true),
  ('sg', 'HBM', 'hudbay', true),
  ('yahoo', 'HBM.TO', 'hudbay', true),
  ('news', 'HUDBAY', 'hudbay', true),
  ('sg', 'LUN', 'lundin', true),
  ('yahoo', 'LUN.TO', 'lundin', true),
  ('news', 'LUNDIN MINING', 'lundin', true),
  ('sg', 'CS', 'capstone', true),
  ('yahoo', 'CS.TO', 'capstone', true),
  ('news', 'CAPSTONE COPPER', 'capstone', true),
  ('sg', 'ERO', 'ero', true),
  ('yahoo', 'ERO.TO', 'ero', true),
  ('news', 'ERO COPPER', 'ero', true),
  ('filed', 'BRAP4', 'bradespar', true),
  ('b3', 'BRAP4', 'bradespar', true),
  ('b3', 'BRAP3', 'bradespar', false),
  ('yahoo', 'BRAP4.SA', 'bradespar', true),
  ('yahoo', 'BRAP3.SA', 'bradespar', false),
  ('filed', 'GOAU4', 'gerdau_met', true),
  ('b3', 'GOAU4', 'gerdau_met', true),
  ('b3', 'GOAU3', 'gerdau_met', false),
  ('yahoo', 'GOAU4.SA', 'gerdau_met', true)
on conflict (system, alias) do nothing;
-- <<< SEMEIO

-- qualquer nome → chave (no sistema dado, ou procurando na ordem sg, filed, b3, yahoo, news)
create or replace function public.co_of(p_system text, p_alias text) returns text
  language sql stable security definer set search_path = public, pg_temp as $$
  select a.co from public.company_aliases a
   where a.alias = upper(btrim(p_alias)) and (p_system is null or a.system = p_system)
   order by array_position(array['sg', 'filed', 'b3', 'yahoo', 'news'], a.system)
   limit 1
$$;
-- chave → nome vigente num sistema
create or replace function public.co_alias(p_co text, p_system text) returns text
  language sql stable security definer set search_path = public, pg_temp as $$
  select a.alias from public.company_aliases a
   where a.co = p_co and a.system = p_system
   order by a.is_primary desc, a.created_at, a.alias
   limit 1
$$;
revoke all on function public.co_of(text, text) from public;
revoke all on function public.co_alias(text, text) from public;
grant execute on function public.co_of(text, text) to anon, authenticated;
grant execute on function public.co_alias(text, text) to anon, authenticated;

-- o cadastro para as páginas (company-registry.js junta com a cópia embutida; nunca apaga nada de lá)
create or replace function public.get_company_registry()
  returns jsonb language sql stable security definer set search_path = public, pg_temp as $$
  select jsonb_build_object(
    'version', 1,
    'search_order', jsonb_build_array('sg', 'filed', 'b3', 'yahoo', 'news'),
    'companies', coalesce((
      select jsonb_agg(jsonb_build_object(
               'co', c.co, 'name', c.name, 'legal_name', c.legal_name, 'sector', c.sector,
               'regulator', c.regulator, 'cvm_code', c.cvm_code, 'cnpj', c.cnpj, 'sec_cik', c.sec_cik,
               'display_ccy', c.display_ccy, 'covered', c.covered, 'order', c.display_order,
               'aliases', (select jsonb_object_agg(s.system, coalesce((
                                    select jsonb_agg(a.alias order by a.is_primary desc, a.created_at, a.alias)
                                      from public.company_aliases a
                                     where a.co = c.co and a.system = s.system), '[]'::jsonb))
                             from unnest(array['sg', 'filed', 'b3', 'yahoo', 'news']) as s(system)))
             order by c.display_order, c.co)
        from public.companies c), '[]'::jsonb));
$$;
revoke all on function public.get_company_registry() from public;
grant execute on function public.get_company_registry() to anon, authenticated;


-- ───────────── 2) A PONTE DO QUARTERLY PASSA PELO CADASTRO (a Vale volta) ─────────────
-- quarterly_kpis guarda o nome do robô (VALE3, AURA33); a página usa o do Stock Guide (VALE, AUGO).
-- Era um "case" com só a Aura dentro — por isso a Vale sumiu quando o Stock Guide virou VALE em 21/10.
create or replace function public._q_filed_ticker(t text) returns text
  language sql stable set search_path = public, pg_temp as $$
  select coalesce(public.co_alias(public.co_of('filed', t), 'sg'), t)
$$;


-- ───────────── 3) RENOMEAR NO STOCK GUIDE = APELIDO NOVO (o antigo fica) ─────────────
create or replace function public._co_follow_sg_rename() returns trigger
  language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_co text;
begin
  if new.ticker is distinct from old.ticker then
    select a.co into v_co from public.company_aliases a where a.system = 'sg' and a.alias = upper(old.ticker);
    if v_co is not null then
      update public.company_aliases set is_primary = false where system = 'sg' and co = v_co and is_primary;
      insert into public.company_aliases (system, alias, co, is_primary, note)
      values ('sg', upper(new.ticker), v_co, true, 'renomeado no Stock Guide: ' || old.ticker || ' → ' || new.ticker)
      on conflict (system, alias) do update set is_primary = true
        where public.company_aliases.co = excluded.co;
    end if;
  end if;
  return new;
end $$;
drop trigger if exists sg_company_alias_follow on public.stock_guide_companies;
create trigger sg_company_alias_follow after update of ticker on public.stock_guide_companies
  for each row execute function public._co_follow_sg_rename();


-- ───────────── 4) LUCRO CONSOLIDADO (3.11) NA SUA PRÓPRIA COLUNA ─────────────
alter table public.quarterly_kpis add column if not exists net_income_consolidated numeric;
comment on column public.quarterly_kpis.net_income is
  'Lucro atribuído aos acionistas (3.11.01). Vazio quando a empresa não informa a divisão no formulário (a Aura, emissora estrangeira, é a exceção: 3.11 sempre). Regra do Company Hub, etapa 0.';
comment on column public.quarterly_kpis.net_income_consolidated is
  'Lucro consolidado (3.11), com os minoritários. Sempre preenchido quando a DRE existe.';


-- ───────────── 5) AS 3 LEITURAS DO QUARTERLY (iguais às de supabase_quarterly_v2.sql + 'nic') ─────────────
drop function if exists public.get_quarterly_boot(int);
create function public.get_quarterly_boot(p_last int default 12)
  returns jsonb language plpgsql stable security definer set search_path = public, pg_temp as $$
declare
  v_admin boolean := public.is_admin();
  v_last  int     := greatest(4, least(coalesce(p_last, 12), 80));
  v_from  text;
begin
  if not public._q_can_read() then return jsonb_build_object('enabled', false); end if;
  v_from := public._q_add(public._q_current(), -(v_last + 4));
  return jsonb_build_object(
    'enabled', true,
    'current_q', public._q_current(),
    'from_q', v_from,
    'companies', coalesce((
      select jsonb_agg(jsonb_build_object(
               'ticker', c.ticker, 'name', c.company_name, 'sector', c.sector,
               'base_ccy', c.base_ccy, 'display_order', c.display_order,
               'model', (select jsonb_build_object('import_id', i.id, 'first_q', i.first_q,
                                 'cutoff_q', i.cutoff_q, 'committed_at', i.committed_at)
                           from public.quarterly_imports i
                          where i.company = c.ticker and i.status = 'active'),
               'filed_last', (select max(k.quarter) from public.quarterly_kpis k
                               where public._q_filed_ticker(k.company) = c.ticker))
             order by c.display_order, c.ticker)
        from public.stock_guide_companies c
       where c.is_visible or v_admin), '[]'::jsonb),
    'series', coalesce((
      select jsonb_agg(jsonb_build_object(
               'company', i.company, 'key', s.series_key, 'std', s.std_key, 'def', s.def,
               'unit', s.unit, 'ccy', s.ccy, 'agg', s.agg, 'label', s.label_en, 'calc', s.is_calc,
               'vals', (select coalesce(jsonb_object_agg(e.key, e.value), '{}'::jsonb)
                          from jsonb_each(s.vals) e where e.key >= v_from))
             order by i.company, s.ord)
        from public.quarterly_imports i
        join public.quarterly_import_series s on s.import_id = i.id
        join public.stock_guide_companies c on c.ticker = i.company
       where i.status = 'active' and s.headline and s.role = 'series'
         and (c.is_visible or v_admin)), '[]'::jsonb),
    'filed', coalesce((
      select jsonb_agg(jsonb_build_object(
               'company', public._q_filed_ticker(k.company), 'q', k.quarter, 'ccy', k.currency,
               'rev', round(k.net_revenue / 1000.0, 1), 'ni', round(k.net_income / 1000.0, 1),
               'nic', round(k.net_income_consolidated / 1000.0, 1),
               'ebitda', round(k.ebitda / 1000.0, 1), 'nd', round(k.net_debt / 1000.0, 1),
               'src', k.source)
             order by k.company, k.quarter)
        from public.quarterly_kpis k
        join public.stock_guide_companies c on c.ticker = public._q_filed_ticker(k.company)
       where k.quarter >= v_from and (c.is_visible or v_admin)), '[]'::jsonb),
    'fx', coalesce((
      select jsonb_object_agg(x.ccy, x.m) from (
        select f.ccy, jsonb_object_agg(f.quarter, jsonb_build_array(f.avg_rate, f.eop_rate)) as m
          from public.quarterly_fx f where f.quarter >= v_from group by f.ccy) x), '{}'::jsonb),
    'notes', coalesce((
      select jsonb_agg(jsonb_build_object('id', a.id, 'company', a.company, 'q_from', a.q_from,
               'q_to', a.q_to, 'scope', a.scope_key, 'kind', a.kind, 'text', a.text_en)
             order by a.company, a.q_from)
        from public.quarterly_annotations a
        join public.stock_guide_companies c on c.ticker = a.company
       where a.is_visible and (c.is_visible or v_admin)), '[]'::jsonb)
  );
end $$;
revoke all on function public.get_quarterly_boot(int) from public;
grant execute on function public.get_quarterly_boot(int) to anon, authenticated;

drop function if exists public.get_quarterly_company(text);
create function public.get_quarterly_company(p_ticker text)
  returns jsonb language plpgsql stable security definer set search_path = public, pg_temp as $$
declare
  v_admin boolean := public.is_admin();
  v_co    public.stock_guide_companies%rowtype;
begin
  if not public._q_can_read() then return jsonb_build_object('enabled', false); end if;
  select * into v_co from public.stock_guide_companies where ticker = p_ticker and (is_visible or v_admin);
  if v_co.ticker is null then return jsonb_build_object('enabled', true, 'company', null); end if;
  return jsonb_build_object(
    'enabled', true,
    'company', jsonb_build_object('ticker', v_co.ticker, 'name', v_co.company_name, 'sector', v_co.sector,
                 'base_ccy', v_co.base_ccy,
                 'model', (select jsonb_build_object('import_id', i.id, 'first_q', i.first_q,
                                   'cutoff_q', i.cutoff_q, 'committed_at', i.committed_at,
                                   'file_name', case when v_admin then i.file_name end)
                             from public.quarterly_imports i
                            where i.company = v_co.ticker and i.status = 'active')),
    'series', coalesce((
      select jsonb_agg(jsonb_build_object(
               'key', s.series_key, 'std', s.std_key, 'def', s.def, 'section', s.section,
               'segment', s.segment, 'label', s.label_en, 'label_model', s.label_model,
               'unit', s.unit, 'ccy', s.ccy, 'agg', s.agg, 'role', s.role, 'headline', s.headline,
               'ord', s.ord, 'calc', s.is_calc, 'vals', s.vals, 'flags', s.cell_flags)
             order by s.ord, s.series_key)
        from public.quarterly_imports i
        join public.quarterly_import_series s on s.import_id = i.id
       where i.company = v_co.ticker and i.status = 'active'), '[]'::jsonb),
    'filed', coalesce((
      select jsonb_agg(jsonb_build_object(
               'q', k.quarter, 'ccy', k.currency, 'src', k.source,
               'rev', round(k.net_revenue / 1000.0, 1), 'ebit', round(k.ebit / 1000.0, 1),
               'da', round(k.d_a / 1000.0, 1), 'ebitda', round(k.ebitda / 1000.0, 1),
               'ni', round(k.net_income / 1000.0, 1), 'nic', round(k.net_income_consolidated / 1000.0, 1),
               'ocf', round(k.ocf / 1000.0, 1),
               'capex', round(k.capex / 1000.0, 1), 'cash', round(k.cash / 1000.0, 1),
               'debt', round(k.debt / 1000.0, 1), 'nd', round(k.net_debt / 1000.0, 1),
               'shares', k.shares_out)
             order by k.quarter)
        from public.quarterly_kpis k
       where public._q_filed_ticker(k.company) = v_co.ticker), '[]'::jsonb),
    'fx', coalesce((
      select jsonb_object_agg(x.ccy, x.m) from (
        select f.ccy, jsonb_object_agg(f.quarter, jsonb_build_array(f.avg_rate, f.eop_rate)) as m
          from public.quarterly_fx f group by f.ccy) x), '{}'::jsonb),
    'notes', coalesce((
      select jsonb_agg(jsonb_build_object('id', a.id, 'q_from', a.q_from, 'q_to', a.q_to,
               'scope', a.scope_key, 'kind', a.kind, 'text', a.text_en) order by a.q_from)
        from public.quarterly_annotations a
       where a.company = v_co.ticker and a.is_visible), '[]'::jsonb)
  );
end $$;
revoke all on function public.get_quarterly_company(text) from public;
grant execute on function public.get_quarterly_company(text) to anon, authenticated;

drop function if exists public.get_quarterly_metric(text[]);
create function public.get_quarterly_metric(p_keys text[])
  returns jsonb language plpgsql stable security definer set search_path = public, pg_temp as $$
declare
  v_admin boolean := public.is_admin();
begin
  if not public._q_can_read() then return jsonb_build_object('enabled', false); end if;
  if p_keys is null or cardinality(p_keys) = 0 or cardinality(p_keys) > 3 then
    raise exception 'keys_1_to_3' using errcode = '22023';
  end if;
  return jsonb_build_object(
    'enabled', true,
    'series', coalesce((
      select jsonb_agg(jsonb_build_object(
               'company', i.company, 'key', s.series_key, 'std', s.std_key, 'def', s.def,
               'label', s.label_en, 'unit', s.unit, 'ccy', s.ccy, 'agg', s.agg, 'calc', s.is_calc, 'vals', s.vals)
             order by c.display_order, s.ord)
        from public.quarterly_imports i
        join public.quarterly_import_series s on s.import_id = i.id
        join public.stock_guide_companies c on c.ticker = i.company
       where i.status = 'active' and s.role = 'series' and s.std_key = any(p_keys)
         and (c.is_visible or v_admin)), '[]'::jsonb),
    'filed', coalesce((
      select jsonb_agg(jsonb_build_object(
               'company', public._q_filed_ticker(k.company), 'q', k.quarter, 'ccy', k.currency,
               'rev', round(k.net_revenue / 1000.0, 1), 'ni', round(k.net_income / 1000.0, 1),
               'nic', round(k.net_income_consolidated / 1000.0, 1),
               'ebitda', round(k.ebitda / 1000.0, 1), 'nd', round(k.net_debt / 1000.0, 1),
               'ocf', round(k.ocf / 1000.0, 1), 'capex', round(k.capex / 1000.0, 1),
               'da', round(k.d_a / 1000.0, 1))
             order by k.company, k.quarter)
        from public.quarterly_kpis k
        join public.stock_guide_companies c on c.ticker = public._q_filed_ticker(k.company)
       where (c.is_visible or v_admin)), '[]'::jsonb),
    'fx', coalesce((
      select jsonb_object_agg(x.ccy, x.m) from (
        select f.ccy, jsonb_object_agg(f.quarter, jsonb_build_array(f.avg_rate, f.eop_rate)) as m
          from public.quarterly_fx f group by f.ccy) x), '{}'::jsonb)
  );
end $$;
revoke all on function public.get_quarterly_metric(text[]) from public;
grant execute on function public.get_quarterly_metric(text[]) to anon, authenticated;

notify pgrst, 'reload schema';


-- ───────────── 6) CONFERÊNCIA (o resultado aparece embaixo, no SQL Editor; nada aqui grava) ─────────────
select 'empresas no cadastro' as o_que, count(*)::text as resultado from public.companies
union all
select 'apelidos no cadastro', count(*)::text from public.company_aliases
union all
select 'VALE3 (robô) → Stock Guide', public._q_filed_ticker('VALE3')          -- deve dizer VALE
union all
select 'AURA33 (robô) → Stock Guide', public._q_filed_ticker('AURA33')        -- deve dizer AUGO
union all
select 'trimestres da Vale que voltam ao Quarterly',
       (select count(*)::text from public.quarterly_kpis k where public._q_filed_ticker(k.company) = 'VALE')
union all
select 'tamanho do banco', pg_size_pretty(pg_database_size(current_database()));
-- =============================================================================
