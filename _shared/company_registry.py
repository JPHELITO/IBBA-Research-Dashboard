#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""company_registry.py — o cadastro único das empresas (Company Hub, etapa 0).

Cada empresa tem uma chave curta e PERMANENTE (`co`: vale, aura, klabin…) e, por sistema, a lista dos nomes pelos
quais ela é conhecida (o 1º é o vigente):

  sg      Stock Guide (comp table, recomendações, sensibilidade, modelo trimestral, logos)   VALE, AUGO, CMIN3…
  filed   robô da CVM/SEC (quarterly_kpis) e Market Watch (mw_*)                           VALE3, AURA33…
  b3      códigos de negociação na B3                                                     GGBR3, GGBR4…
  yahoo   cotações (quotes, quote_history)                                                VALE, VALE3.SA…
  news    ficha do classificador de notícias (take_covered_companies)                     VALE, CMIN, USIMINAS…

Por que existe: em 21/10/2026 o Stock Guide passou a chamar a Vale de VALE (era VALE3) e o Quarterly, que ainda dizia
VALE3, perdeu a Vale sem ninguém perceber. Com o cadastro, ticker que muda vira UM apelido novo (o banco faz isso
sozinho no renomear do Stock Guide) e todo mundo continua achando a empresa.

FONTE ÚNICA: `company_registry.json` (este diretório). Daqui saem, GERADOS (nunca editar à mão):
  · o bloco DADOS do `company-registry.js` (a página)            · o SEMEIO de `admin/supabase_company_registry.sql`
Ao mudar o JSON:  python _shared/company_registry.py --gerar      (e o teste confere que os três batem)

Uso no robô: `import company_registry as R; R.usar_banco(rest_get)` (opcional: junta os apelidos que o banco
ganhou depois, ex. um renomear) e `R.sg_de("VALE3") → "VALE"`.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
ARQ = os.path.join(AQUI, "company_registry.json")
JS = os.path.join(RAIZ, "company-registry.js")
SQL = os.path.join(RAIZ, "admin", "supabase_company_registry.sql")

SISTEMAS = ("sg", "filed", "b3", "yahoo", "news")
_SUFIXO = re.compile(r"\.(SA|MX|SN|TO|AX|L|AS|HE|NYSE)$")
_CO = re.compile(r"^[a-z][a-z0-9_]{1,30}$")

JS_INI = "  // >>> DADOS (gerado por _shared/company_registry.py --gerar a partir de _shared/company_registry.json; não editar à mão)"
JS_FIM = "  // <<< DADOS"
SQL_INI = "-- >>> SEMEIO (gerado por _shared/company_registry.py --gerar a partir de _shared/company_registry.json; não editar à mão)"
SQL_FIM = "-- <<< SEMEIO"

_reg: dict | None = None


def _norm(s) -> str:
    return str(s or "").strip().upper()


def carregar(caminho: str = ARQ) -> dict:
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def _registro() -> dict:
    global _reg
    if _reg is None:
        _reg = carregar()
    return _reg


def usar_banco(rest_get) -> bool:
    """Junta os apelidos do banco (`company_aliases`) aos do JSON — o banco pode saber de um renomear que o JSON
    ainda não sabe. Falha (tabela ainda não criada, rede) = segue só com o JSON. Devolve se leu o banco."""
    try:
        rows = rest_get("company_aliases", "select=system,alias,co,is_primary&order=system,alias")
    except Exception:  # noqa: BLE001
        rows = None
    if not rows:
        return False
    reg = copy.deepcopy(_registro())
    por_co = {c["co"]: c for c in reg["companies"]}
    for r in rows:
        c = por_co.get(r.get("co"))
        sis, ap = r.get("system"), _norm(r.get("alias"))
        if not c or sis not in SISTEMAS or not ap:
            continue
        lst = c["aliases"].setdefault(sis, [])
        if ap in lst:
            lst.remove(ap)
        if r.get("is_primary"):
            lst.insert(0, ap)
        else:
            lst.append(ap)
    global _reg
    _reg = reg
    return True


def _indice(reg: dict) -> dict:
    idx: dict[tuple[str, str], str] = {}
    for c in reg["companies"]:
        for sis in SISTEMAS:
            for ap in c["aliases"].get(sis, []):
                idx.setdefault((sis, _norm(ap)), c["co"])
    return idx


def co_de(apelido, sistema: str | None = None) -> str | None:
    """Qualquer nome (VALE3, VALE3.SA, AUGO, 'aura33') → a chave `co`. Sem sistema: procura na ordem do cadastro.
    Nome com sufixo de bolsa que não está cadastrado tenta de novo sem o sufixo (CMIN3.SA → CMIN3)."""
    reg = _registro()
    idx = _indice(reg)
    alvo = _norm(apelido)
    if not alvo:
        return None
    ordem = [sistema] if sistema else list(reg.get("search_order") or SISTEMAS)
    for tentativa in (alvo, _SUFIXO.sub("", alvo)):
        for sis in ordem:
            co = idx.get((sis, tentativa))
            if co:
                return co
    low = alvo.lower()                                   # a própria chave (vale) só vale na busca sem sistema
    return low if not sistema and any(c["co"] == low for c in reg["companies"]) else None


def apelido(co: str | None, sistema: str) -> str | None:
    """O nome vigente da empresa num sistema (o 1º da lista)."""
    for c in _registro()["companies"]:
        if c["co"] == co:
            lst = c["aliases"].get(sistema) or []
            return lst[0] if lst else None
    return None


def sg_de(apelido_qualquer) -> str | None:
    """Qualquer nome → o ticker vigente do Stock Guide (o que a página usa). None se a empresa não está lá."""
    return apelido(co_de(apelido_qualquer), "sg")


# ── conferência e geração (o JSON é a fonte; o JS e o SQL saem dele) ─────────

def problemas(reg: dict | None = None) -> list[str]:
    """Erros de cadastro: chave repetida/mal formada, apelido repetido ou que aponta para duas empresas."""
    reg = reg or carregar()
    erros: list[str] = []
    vistos_co: set[str] = set()
    dono: dict[str, str] = {}
    for c in reg["companies"]:
        co = c.get("co", "")
        if not _CO.match(co):
            erros.append(f"chave mal formada: {co!r}")
        if co in vistos_co:
            erros.append(f"chave repetida: {co}")
        vistos_co.add(co)
        al = c.get("aliases") or {}
        if set(al) != set(SISTEMAS):
            erros.append(f"{co}: sistemas {sorted(al)} ≠ {list(SISTEMAS)}")
        if c.get("covered") and not al.get("sg"):
            erros.append(f"{co}: coberta sem nome no Stock Guide")
        for sis, lst in al.items():
            if len(set(lst)) != len(lst):
                erros.append(f"{co}/{sis}: apelido repetido")
            for ap in lst:
                if ap != _norm(ap):
                    erros.append(f"{co}/{sis}: apelido fora do padrão (maiúsculas, sem espaço nas pontas): {ap!r}")
                if dono.get(ap, co) != co:
                    erros.append(f"apelido {ap!r} aponta para duas empresas: {dono[ap]} e {co}")
                dono.setdefault(ap, co)
    return erros


def _sql_txt(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def bloco_sql(reg: dict) -> str:
    cols = ("co", "name", "legal_name", "sector", "regulator", "cvm_code", "cnpj", "sec_cik", "display_ccy",
            "covered", "order")
    linhas = [SQL_INI,
              "insert into public.companies (co, name, legal_name, sector, regulator, cvm_code, cnpj, sec_cik, "
              "display_ccy, covered, display_order) values"]
    vals = ["  (" + ", ".join(_sql_txt(c.get(k)) for k in cols) + ")" for c in reg["companies"]]
    linhas.append(",\n".join(vals))
    linhas.append("on conflict (co) do update set name = excluded.name, legal_name = excluded.legal_name, "
                  "sector = excluded.sector, regulator = excluded.regulator, cvm_code = excluded.cvm_code, "
                  "cnpj = excluded.cnpj, sec_cik = excluded.sec_cik, display_ccy = excluded.display_ccy, "
                  "covered = excluded.covered, display_order = excluded.display_order, updated_at = now();")
    linhas.append("-- apelidos: só ACRESCENTA (on conflict do nothing) — rodar de novo nunca desfaz um renomear que o "
                  "banco já registrou")
    linhas.append("insert into public.company_aliases (system, alias, co, is_primary) values")
    al = []
    for c in reg["companies"]:
        for sis in SISTEMAS:
            for i, ap in enumerate(c["aliases"].get(sis, [])):
                al.append(f"  ({_sql_txt(sis)}, {_sql_txt(ap)}, {_sql_txt(c['co'])}, {_sql_txt(i == 0)})")
    linhas.append(",\n".join(al))
    linhas.append("on conflict (system, alias) do nothing;")
    linhas.append(SQL_FIM)
    return "\n".join(linhas)


def bloco_js(reg: dict) -> str:
    enx = {"version": reg["version"], "search_order": reg["search_order"], "systems": list(SISTEMAS)}
    linhas = [JS_INI, "  const DATA = " + json.dumps(enx, ensure_ascii=False)[:-1] + ', "companies": [']
    cs = reg["companies"]
    for i, c in enumerate(cs):
        linhas.append("    " + json.dumps(c, ensure_ascii=False) + ("," if i < len(cs) - 1 else ""))
    linhas.append("  ]};")
    linhas.append(JS_FIM)
    return "\n".join(linhas)


def _troca(texto: str, ini: str, fim: str, novo: str, nome: str) -> str:
    a, b = texto.find(ini), texto.find(fim)
    if a < 0 or b < 0 or b < a:
        raise SystemExit(f"{nome}: marcadores {ini[:12]!r}…{fim!r} não encontrados")
    return texto[:a] + novo + texto[b + len(fim):]


def _ler(p: str) -> str:
    with open(p, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")    # o Git no Windows pode devolver CRLF; o conteúdo é o mesmo


def gerar() -> list[str]:
    reg = carregar()
    erros = problemas(reg)
    if erros:
        raise SystemExit("cadastro com erro:\n  " + "\n  ".join(erros))
    mudou = []
    for p, ini, fim, bloco in ((JS, JS_INI, JS_FIM, bloco_js(reg)), (SQL, SQL_INI, SQL_FIM, bloco_sql(reg))):
        antes = _ler(p)
        depois = _troca(antes, ini, fim, bloco, os.path.basename(p))
        if depois != antes:
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(depois)
            mudou.append(os.path.relpath(p, RAIZ))
    return mudou


def fora_de_sincronia() -> list[str]:
    """Quais arquivos gerados não batem com o JSON (o teste chama isto)."""
    reg = carregar()
    out = []
    for p, ini, fim, bloco in ((JS, JS_INI, JS_FIM, bloco_js(reg)), (SQL, SQL_INI, SQL_FIM, bloco_sql(reg))):
        t = _ler(p)
        if _troca(t, ini, fim, bloco, os.path.basename(p)) != t:
            out.append(os.path.relpath(p, RAIZ))
    return out


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--gerar" in sys.argv:
        m = gerar()
        print("gerado: " + (", ".join(m) if m else "nada mudou"))
    elif "--conferir" in sys.argv:
        e = problemas() + [f"fora de sincronia: {p}" for p in fora_de_sincronia()]
        print("\n".join(e) if e else "ok: cadastro coerente e arquivos gerados em sincronia")
        raise SystemExit(1 if e else 0)
    else:
        print(__doc__)
