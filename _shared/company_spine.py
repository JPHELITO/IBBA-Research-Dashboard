#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""company_spine.py — a ESPINHA da aba das empresas (Company Hub, etapa 2).

Um DICIONÁRIO ÚNICO de linhas, igual para todas as empresas, tirado SÓ do arquivo estruturado que cada
companhia entrega ao regulador (decisão do analista em 03/12/2026: "o ideal é ter a maior padronização
possível"). Nada do modelo da casa, nada de planilha de RI. Tudo que a tela compara entre empresas sai daqui.

De onde vem (mesmos zips do quarterly.py, que continua sendo o robô das 15 colunas do Quarterly):
  ITR/DFP de dados abertos da CVM, consolidado: DRE, DFC (método indireto; o direto só onde o indireto falta —
  a Aura alterna os dois), BPA, BPP e DVA. Histórico desde 2010 (CSN Mineração e Aura desde 2019).

O que este módulo acrescenta ao quarterly.py:
  · DICIONARIO: ~45 linhas com chave fixa, nome em inglês, de que conta saem e como (resultado, caixa, balanço,
    distribuição) — a "mesma régua" para as 20; as estrangeiras entram depois por um leitor que devolve as
    MESMAS chaves;
  · CONFERÊNCIAS C1–C6 em todo trimestre (balanço fecha, resultado fecha, caixa fecha, lucro divide, ano fecha,
    depreciação do fluxo de caixa × DVA);
  · REVISÕES: o número da entrega original × o que vale hoje (a comparação do formulário seguinte);
  · ENTREGAS: cada documento com versão e data, e o INSTANTÂNEO da entrega na 1ª vez que é vista (o zip da CVM
    só guarda a última versão — sem instantâneo a correção v1→v2 se perde);
  · PACOTE por empresa (um JSON só com fatos públicos) + Excel + relatório de conferência.

As 15 colunas que o quarterly.py já calcula saem pelas MESMAS funções dele (regra do lucro, depreciação por
rótulo, capex, 4º trimestre = ano − 9 meses agregando antes de subtrair). A leitura dos zips aqui é outra (só as
linhas das empresas pedidas, pelo CNPJ no começo da linha): `--conferir-robo` monta as duas e exige diferença zero.

Modos:
  python _shared/company_spine.py --cache PASTA [--cache PASTA2] --saida PASTA      # monta tudo (2010→hoje)
  python _shared/company_spine.py ... --conferir-robo                              # espinha × quarterly.py
  python _shared/company_spine.py ... --excel                                      # + um Excel por empresa
  python _shared/company_spine.py ... --baixar 2025 2026                           # atualiza esses anos no 1º cache
  python _shared/company_spine.py ... --do-dia PASTA                               # + a entrega que o zip ainda não tem
Nada é gravado no banco por este módulo.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import quarterly as Q  # noqa: E402
import company_registry as REG  # noqa: E402

VERSAO_DICIONARIO = 1
TOL = 1000.0            # R$ 1 mi (a CVM publica em R$ mil)

# ── DICIONÁRIO ÚNICO ─────────────────────────────────────────────────────────
# (chave, nome na tela, demonstração, tipo, regra em uma linha). tipo: flow = soma do trimestre · stock = posição
# no fim · calc = conta sobre outras linhas. A ORDEM é a da tela.
DICIONARIO = [
    ("net_revenue", "Net revenue", "income", "flow", "3.01"),
    ("cogs", "Cost of goods sold", "income", "flow", "3.02 (negative, as filed)"),
    ("gross_profit", "Gross profit", "income", "flow", "3.03"),
    ("selling", "Selling expenses", "income", "flow", "3.04.01"),
    ("g_and_a", "General and administrative expenses", "income", "flow", "3.04.02"),
    ("sga", "SG&A", "income", "calc", "selling + g_and_a"),
    ("impairment", "Impairment", "income", "flow", "3.04.03"),
    ("other_op", "Other operating income (expenses), net", "income", "flow", "3.04.04 + 3.04.05"),
    ("equity_income", "Equity income", "income", "flow", "3.04.06"),
    ("opex", "Operating income (expenses), total", "income", "flow", "3.04"),
    ("ebit", "EBIT", "income", "flow", "3.05"),
    ("d_a", "Depreciation, amortisation and depletion", "cash", "flow", "label inside 6.01 (cash-flow add-back); Aura: notes to the financial statements (cost of sales + G&A tables, locked to the filed totals)"),
    ("ebitda", "EBITDA (EBIT + D&A)", "income", "calc", "ebit + d_a — accounting, not the company's adjusted EBITDA"),
    ("fin_income", "Financial income", "income", "flow", "3.06.01"),
    ("fin_expense", "Financial expenses", "income", "flow", "3.06.02"),
    ("fin_result", "Financial result", "income", "flow", "3.06"),
    ("pretax", "Pre-tax income", "income", "flow", "3.07"),
    ("taxes", "Income taxes", "income", "flow", "3.08"),
    ("ni_continuing", "Net income, continuing operations", "income", "flow", "3.09"),
    ("ni_discontinued", "Net income, discontinued operations", "income", "flow", "3.10"),
    ("net_income_consolidated", "Net income (consolidated)", "income", "flow", "3.11"),
    ("ni_minorities", "Minority interests", "income", "flow", "3.11.02"),
    ("net_income", "Net income attributable to shareholders", "income", "flow", "3.11.01 (profit rule of quarterly.py)"),
    ("ocf", "Operating cash flow", "cash", "flow", "6.01"),
    ("capex", "Capex", "cash", "flow", "label inside 6.02 (PP&E and intangibles, outflows; positive)"),
    ("fcf", "Free cash flow (OCF − capex)", "cash", "calc", "ocf − capex"),
    ("cfi", "Investing cash flow", "cash", "flow", "6.02"),
    ("cff", "Financing cash flow", "cash", "flow", "6.03"),
    ("div_paid", "Dividends and interest on capital paid", "cash", "flow", "label inside 6.03 (outflows; positive; includes non-controlling shareholders)"),
    ("fx_cash", "FX effect on cash", "cash", "flow", "6.04"),
    ("chg_cash", "Change in cash", "cash", "flow", "6.05"),
    ("jcp_declared", "Interest on capital declared", "distribution", "flow", "DVA 7.08.04.01"),
    ("dividends_declared", "Dividends declared", "distribution", "flow", "DVA 7.08.04.02"),
    ("d_a_dva", "D&A in the value-added statement (check)", "distribution", "flow", "DVA 7.04.01 (absolute)"),
    ("total_assets", "Total assets", "balance", "stock", "1"),
    ("cash", "Cash and financial investments", "balance", "stock", "1.01.01 + 1.01.02"),
    ("receivables", "Trade receivables", "balance", "stock", "1.01.03"),
    ("inventories", "Inventories", "balance", "stock", "1.01.04"),
    ("ppe", "Property, plant and equipment", "balance", "stock", "1.02.03"),
    ("intangible", "Intangible assets", "balance", "stock", "1.02.04"),
    ("suppliers", "Suppliers", "balance", "stock", "2.01.02"),
    ("wc", "Trade working capital", "balance", "calc", "receivables + inventories − suppliers"),
    ("debt", "Gross debt (loans and financing, ex-leases)", "balance", "stock", "2.01.04 + 2.02.01"),
    ("net_debt", "Net debt", "balance", "calc", "debt − cash"),
    ("equity", "Shareholders' equity (total)", "balance", "stock", "2.03"),
    ("minorities_bs", "Non-controlling interests (equity)", "balance", "stock", "2.03.09"),
    ("equity_parent", "Equity attributable to shareholders", "balance", "calc", "equity − minorities_bs"),
    ("shares_total", "Shares issued", "shares", "stock", "capital composition (scale rule of quarterly.py)"),
    ("shares_treasury", "Treasury shares", "shares", "stock", "capital composition"),
    ("shares_out", "Shares outstanding", "shares", "stock", "issued − treasury"),
    ("ebitda_ltm", "EBITDA, last 12 months", "ratios", "calc", "sum of 4 consecutive quarters"),
    ("nd_ebitda", "Net debt / EBITDA (LTM)", "ratios", "calc", "net_debt ÷ ebitda_ltm, only with ebitda_ltm > 0"),
]
CHAVES = [d[0] for d in DICIONARIO]
TIPO = {d[0]: d[3] for d in DICIONARIO}
# as 15 colunas que o robô do Quarterly já grava (a conferência "espinha × robô" olha exatamente estas)
DO_ROBO = ["net_revenue", "cogs", "gross_profit", "ebit", "d_a", "ebitda", "net_income", "net_income_consolidated",
           "ocf", "capex", "cash", "debt", "net_debt", "shares_total", "shares_treasury", "shares_out"]
# linhas em que uma revisão interessa a quem lê (original × vigente)
# só linhas de CÓDIGO FIXO: depreciação e capex saem por rótulo, e a companhia muda o rótulo de um formulário para o
# outro — a "revisão" delas é ruído (medido: capex do 2T11 da Suzano "revisado" de −27 para 285)
REVISAVEIS = ["net_revenue", "ebit", "net_income", "ocf", "cash", "debt"]

DRE_FIXO = {"selling": "3.04.01", "g_and_a": "3.04.02", "impairment": "3.04.03", "equity_income": "3.04.06",
            "opex": "3.04", "fin_income": "3.06.01", "fin_expense": "3.06.02", "taxes": "3.08",
            "ni_continuing": "3.09", "ni_discontinued": "3.10"}
DFC_FIXO = {"cfi": "6.02", "cff": "6.03", "fx_cash": "6.04", "chg_cash": "6.05"}
BPA_FIXO = {"total_assets": "1", "receivables": "1.01.03", "inventories": "1.01.04", "ppe": "1.02.03",
            "intangible": "1.02.04"}
BPP_FIXO = {"total_liab_equity": "2", "suppliers": "2.01.02", "equity": "2.03", "minorities_bs": "2.03.09"}
CAIXA_FINAL_DFC, CAIXA_BALANCO = "6.05.02", "1.01.01"

# DEPRECIAÇÃO SÓ NAS NOTAS EXPLICATIVAS. A Aura não discrimina a depreciação no fluxo de caixa estruturado (0 de 31
# trimestres) e entrega a DVA zerada; o número está nas notas do MESMO documento (custo por natureza + despesas
# gerais e administrativas), lidas e travadas pelo cvm_notes.py. Só entra onde o fluxo de caixa não traz a linha.
NOTAS_DA = {"AURA33"}
LIVRO_NOTAS = os.path.join(HERE, "cvm_notes_ledger.json")
NOTA_DA = ("Depreciation read from the notes to the financial statements filed with the CVM (cost of sales by "
           "nature + general and administrative expenses), accepted only when the table total equals the filed "
           "income-statement line and its rows add up to it. The structured cash-flow statement does not itemise it.")
NOTA_DA_SO_CUSTO = ("In {q} the interim notes carry the cost-of-sales table only: depreciation booked in G&A (about "
                    "1% of the annual total) is missing from those quarters and falls into the fourth quarter of "
                    "the year, whose annual total is complete.")

# proventos PAGOS (fluxo de caixa de financiamento): rótulo livre, como a depreciação. "recebidos" é outra coisa.
_DIV = re.compile(r"dividend|juros sobre o? ?capital|juros s/ ?o? ?capital|\bjcp\b|\bjscp\b|proventos|"
                  r"remuneracao (aos|dos|de) acionistas")
_DIV_NAO = re.compile(r"recebid|a receber")

DEMOS = (("dre", "DRE", True), ("dfc_mi", "DFC_MI", True), ("dfc_md", "DFC_MD", True),
         ("bpa", "BPA", False), ("bpp", "BPP", False), ("dva", "DVA", True))


# ── empresas ─────────────────────────────────────────────────────────────────

def empresas() -> dict[str, dict]:
    """{ticker do robô (VALE3): {co, name, cnpj, cvm}} das COBERTAS que entregam à CVM (cadastro único)."""
    out = {}
    for c in REG.carregar()["companies"]:
        if c.get("regulator") != "cvm" or not c.get("covered") or not c.get("cnpj"):
            continue
        t = Q.CNPJ_TO_TICKER.get(c["cnpj"]) or (c.get("aliases", {}).get("filed") or [None])[0]
        if t:
            out[t] = {"co": c["co"], "name": c["name"], "cnpj": c["cnpj"], "cvm": c.get("cvm_code") or ""}
    return out


# ── leitura dos zips (só as linhas das empresas pedidas) ─────────────────────

def _linhas(z: zipfile.ZipFile, frag: str, cnpjs: set[bytes]):
    """Linhas (dict) de um CSV do zip, só das empresas pedidas. O CNPJ é a 1ª coluna: filtra pelo começo CRU da
    linha antes de decodificar (o CSV tem ~700 companhias; assim um zip de 30 MB sai em ~2 s)."""
    nomes = [n for n in z.namelist() if frag in n]
    if not nomes:
        return
    with z.open(nomes[0]) as f:
        head = next(csv.reader([f.readline().decode("latin-1").rstrip("\r\n")], delimiter=";"))
        if not head or head[0] != "CNPJ_CIA":            # layout inesperado: lê tudo, devagar e certo
            f.seek(0)
            for r in csv.DictReader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";"):
                if (r.get("CNPJ_CIA") or "").encode("latin-1") in cnpjs:
                    yield r
            return
        for raw in f:
            if raw[:18] not in cnpjs:
                continue
            campos = next(csv.reader([raw.decode("latin-1").rstrip("\r\n")], delimiter=";"))
            yield dict(zip(head, campos))


def _colher(z: zipfile.ZipFile, frag: str, periodo: bool, cnpjs: set[bytes], por_cnpj: dict[str, str],
            refer: str | None = None):
    """Um CSV → ({(ticker, ini, fim): {codigo: valor}}, {(…): {codigo: rótulo}}, escalas vistas).
    Mesma regra do quarterly._colher: versão maior do documento SUBSTITUI a anterior; rótulo na chave do valor.
    `refer` = só as linhas do documento com essa data de referência (a conferência com o pacote do dia: o balanço de
    31/12 aparece como comparação nos três ITRs do ano, e sem isto a janela é a UNIÃO das contas dos três)."""
    contas: dict[tuple, dict[str, float]] = {}
    rotulos: dict[tuple, dict[str, str]] = {}
    versao: dict[tuple, int] = {}
    escalas: set = set()
    for r in _linhas(z, frag, cnpjs):
        t = por_cnpj.get(r.get("CNPJ_CIA"))
        if not t or (refer and (r.get("DT_REFER") or "")[:10] != refer):
            continue
        fim = (r.get("DT_FIM_EXERC") or "")[:10]
        ini = (r.get("DT_INI_EXERC") or "")[:10] if periodo else ""
        if not fim or (periodo and not ini):
            continue
        k, v = (t, ini, fim), int(r.get("VERSAO") or 1)
        if v < versao.get(k, 0):
            continue
        if v > versao.get(k, 0):
            versao[k], contas[k], rotulos[k] = v, {}, {}
        val = Q._num(r.get("VL_CONTA"))
        if val is None:
            continue
        escalas.add((t, r.get("MOEDA") or "", r.get("ESCALA_MOEDA") or ""))
        cd = r.get("CD_CONTA") or ""
        contas.setdefault(k, {})[cd] = val
        rotulos.setdefault(k, {})[cd] = r.get("DS_CONTA") or ""
    return contas, rotulos, escalas


def _entregas(z: zipfile.ZipFile, cnpjs: set[bytes], por_cnpj: dict[str, str], doc: str) -> list[dict]:
    """Índice do zip: TODAS as versões de cada entrega (os números só existem para a última)."""
    nomes = [n for n in z.namelist() if Q._INDICE.search(n)]
    out = []
    if not nomes:
        return out
    for r in _linhas(z, nomes[0].rsplit("/", 1)[-1], cnpjs):
        t = por_cnpj.get(r.get("CNPJ_CIA"))
        if not t:
            continue
        out.append({"t": t, "doc": doc, "refer": (r.get("DT_REFER") or "")[:10], "version": int(r.get("VERSAO") or 1),
                    "received": (r.get("DT_RECEB") or "")[:10], "id": r.get("ID_DOC") or "",
                    "link": r.get("LINK_DOC") or ""})
    return out


def juntar_dfc(f: dict) -> None:
    """Fluxo de caixa de uma fonte: o método indireto manda; o direto entra só nas janelas que o indireto não traz
    (Aura: 1T direto, 2T/3T indireto). O total 6.01/6.02/6.03 existe nos dois; depreciação só no indireto."""
    f["dfc"], f["rot"]["dfc"] = dict(f["dfc_mi"]), dict(f["rot"]["dfc_mi"])
    for k in f["dfc_mi"]:
        f["metodo"][k] = "MI"
    for k, v in f["dfc_md"].items():
        if k not in f["dfc"]:
            f["dfc"][k], f["rot"]["dfc"][k], f["metodo"][k] = v, f["rot"]["dfc_md"].get(k, {}), "MD"


def ler_zip(z: zipfile.ZipFile, doc: str, ano: int, emp: dict | None = None, refer: str | None = None) -> dict:
    """Um zip da CVM → "fonte" no MESMO formato do quarterly.ler_zip (serve às funções de lá), com o que a espinha
    usa a mais: DVA, fluxo de caixa pelo método direto, rótulos do balanço e o índice de entregas.
    `refer` = só UM documento do zip (ver `_colher`)."""
    emp = emp or empresas()
    por_cnpj = {v["cnpj"]: t for t, v in emp.items()}
    cnpjs = {c.encode("latin-1") for c in por_cnpj}
    f: dict = {"doc": doc, "ano": ano, "rot": {}, "escalas": set(), "so_individual": set(), "metodo": {}}
    for chave, frag, periodo in DEMOS:
        c, r, e = _colher(z, f"_{frag}_con_", periodo, cnpjs, por_cnpj, refer)
        f[chave], f["rot"][chave] = c, r
        f["escalas"] |= e
    juntar_dfc(f)
    cap = Q._capital(z)
    f["capital"] = {k: v for k, v in cap.items() if k[0] in emp}
    f["receb"] = {k: v for k, v in Q._indice(z).items() if k[0] in emp}
    f["entregas"] = _entregas(z, cnpjs, por_cnpj, doc)
    return f


def abrir(ano: int, doc: str, caches: list[str]) -> zipfile.ZipFile | None:
    """O zip do ano no 1º cache que o tiver (a pasta mais nova vem primeiro)."""
    nome = f"{doc.lower()}_cia_aberta_{ano}.zip"
    for pasta in caches:
        p = os.path.join(pasta, nome)
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            try:
                return zipfile.ZipFile(p)
            except zipfile.BadZipFile:
                Q._log(f"  [espinha] {p}: zip inválido, tentando o próximo cache")
    return None


def colher(anos: list[int], caches: list[str], emp: dict | None = None) -> list[dict]:
    """Todas as fontes, do ano mais RECENTE para o mais antigo, ITR antes do DFP — a ordem do quarterly.run
    (a 1ª fonte que traz uma janela vence: a reapresentação mais nova é a que vale)."""
    emp = emp or empresas()
    fontes = []
    for ano in sorted(anos, reverse=True):
        for doc in ("ITR", "DFP"):
            z = abrir(ano, doc, caches)
            if z is None:
                continue
            fontes.append(ler_zip(z, doc, ano, emp))
            z.close()
    return fontes


def juntar_notas(fontes: list[dict], livro: dict | None) -> int:
    """Põe em cada fonte as janelas de depreciação que o cvm_notes leu nas notas dos documentos DAQUELA fonte (mesmo
    tipo de documento e mesmo ano do zip) → f["notas"] = {(empresa, início, fim): {"d_a": valor, "so_custo": 0|1}}.
    Só documento com a tabela do custo travada ("ok" ou "parcial") e só empresa de NOTAS_DA.
    "so_custo" = 1: as notas daquele documento não trazem a tabela das despesas gerais e administrativas (ITR
    condensado) — a janela tem só a depreciação do custo. → quantas janelas entraram."""
    n = 0
    por: dict[tuple, list[dict]] = {}
    for d in (livro or {}).get("docs", []):
        if d.get("status") in ("ok", "parcial") and d.get("t") in NOTAS_DA:
            por.setdefault((d["doc"], int(d["ano"])), []).append(d)
    for f in fontes:
        f["notas"] = {}
        for d in por.get((f["doc"], f.get("ano")), []):
            for j in d.get("janelas", []):
                if j.get("d_a") is not None:
                    f["notas"][(d["t"], j["ini"], j["fim"])] = {"d_a": float(j["d_a"]),
                                                              "so_custo": 0 if j.get("completo", True) else 1}
                    n += 1
    return n


def ler_livro(caminho: str | None = None) -> dict | None:
    caminho = caminho or LIVRO_NOTAS
    if not os.path.exists(caminho):
        return None
    with open(caminho, encoding="utf-8") as fh:
        return json.load(fh)


def so_originais(fontes: list[dict]) -> list[dict]:
    """As mesmas fontes só com as janelas do PRÓPRIO período de cada documento (o ano do zip), sem as comparações
    do ano anterior: é o número "como foi entregue" (na última versão daquela entrega)."""
    out = []
    for f in fontes:
        g = dict(f)
        ano = str(f["ano"])
        for chave in ("dre", "dfc", "dva", "bpa", "bpp", "notas"):
            if chave in f:
                g[chave] = {k: v for k, v in f[chave].items() if k[2][:4] == ano}
        out.append(g)
    return out


# ── métricas (uma janela → as linhas do dicionário) ──────────────────────────

def _div_pago(contas: dict[str, float], rotulo) -> float | None:
    """Dividendos + JCP pagos (saídas do caixa de financiamento), POSITIVO. Sem linha num fluxo que tem o 6.03 =
    não pagou nada no período (0), e não "não divulgado": senão o trimestre seguinte não subtrai."""
    cods = [c for c in Q._folhas(contas, _DIV, _DIV_NAO, "6.03", rotulo) if (contas.get(c) or 0) < 0]
    if cods:
        return -sum(contas[c] for c in cods)
    return 0.0 if "6.03" in contas else None


def met_dre(contas: dict[str, float], t: str | None = None, individual: bool = False) -> dict:
    m = Q._met_dre(contas, t, individual)                 # receita, custo, bruto, EBIT, financeiro, LAIR + lucro
    m.update({k: contas.get(cd) for k, cd in DRE_FIXO.items()})
    m["other_op"] = Q._soma(contas, ("3.04.04", "3.04.05"))
    return m


def met_dfc(contas: dict[str, float], rotulo) -> dict:
    m = Q._met_dfc(contas, rotulo)                        # caixa operacional, depreciação, capex
    m.update({k: contas.get(cd) for k, cd in DFC_FIXO.items()})
    m["div_paid"] = _div_pago(contas, rotulo)
    return m


def met_dva(contas: dict[str, float]) -> dict:
    """DVA sem receita (7.01 = 0) = demonstração não preenchida — a Aura, emissora estrangeira, entrega tudo zerado.
    Aí as linhas ficam vazias, e não "zero"."""
    if not contas.get("7.01"):
        return {"d_a_dva": None, "jcp_declared": None, "dividends_declared": None}
    da = contas.get("7.04.01")
    return {"d_a_dva": abs(da) if da is not None else None,
            "jcp_declared": contas.get("7.08.04.01"), "dividends_declared": contas.get("7.08.04.02")}


def met_balanco(bpa: dict[str, float], bpp: dict[str, float]) -> dict:
    m = {k: bpa.get(cd) for k, cd in BPA_FIXO.items()}
    m.update({k: bpp.get(cd) for k, cd in BPP_FIXO.items()})
    m["cash"], m["debt"] = Q._soma(bpa, Q.CAIXA), Q._soma(bpp, Q.DIVIDA)
    m["cash_bs"] = bpa.get(CAIXA_BALANCO)                 # só o caixa (1.01.01): confere com o fim do fluxo de caixa
    return m


def _calc(l: dict) -> None:
    """As linhas "calc" do dicionário que dependem só do próprio trimestre. Só com TODAS as partes."""
    def tem(*ks):
        return all(l.get(k) is not None for k in ks)
    l["sga"] = l["selling"] + l["g_and_a"] if tem("selling", "g_and_a") else None
    l["ebitda"] = l["ebit"] + l["d_a"] if tem("ebit", "d_a") else None
    l["fcf"] = l["ocf"] - l["capex"] if tem("ocf", "capex") else None
    l["net_debt"] = l["debt"] - l["cash"] if tem("debt", "cash") else None
    l["wc"] = l["receivables"] + l["inventories"] - l["suppliers"] if tem("receivables", "inventories", "suppliers") else None
    l["equity_parent"] = l["equity"] - (l.get("minorities_bs") or 0.0) if tem("equity") else None


# ── montagem: uma linha por (empresa, trimestre) ─────────────────────────────

def montar(fontes: list[dict], ancoras: dict | None = None, avisos: list[str] | None = None,
           info: dict | None = None) -> list[dict]:
    """Tudo que foi lido → uma linha por (empresa, trimestre) com as chaves do DICIONARIO.
    Trimestre isolado, 4º trimestre e regra do lucro são os do quarterly.py (as mesmas funções)."""
    iso_dre, ytd_dre, iso_dfc, ytd_dfc, iso_dva, ytd_dva = {}, {}, {}, {}, {}, {}
    balanco: dict[tuple, dict] = {}
    doc_de: dict[tuple, str] = {}
    lucro_antigo: set = set()
    caixa_final: dict[tuple, float] = {}
    metodo: dict[tuple, str] = {}
    for f in fontes:
        for origem, chave in ((f["bpa"], "bpa"), (f["bpp"], "bpp")):
            for (t, _, fim), contas in origem.items():
                tri = Q._tri(fim)
                if tri:
                    balanco.setdefault((t, tri), {}).setdefault(chave, contas)
        for (t, ini, fim), contas in f["dfc"].items():    # caixa no FIM da janela (posição, não se subtrai)
            tri = Q._tri(fim)
            if tri and ini[5:10] == "01-01":
                if CAIXA_FINAL_DFC in contas:
                    caixa_final.setdefault((t, tri), contas[CAIXA_FINAL_DFC])
                metodo.setdefault((t, tri), f["metodo"].get((t, ini, fim), "MI"))
    Q._acumular(fontes, "dre", lambda c, rot, t, f: met_dre(c, t, False), iso_dre, ytd_dre, doc_de, lucro_antigo)
    Q._acumular(fontes, "dfc", lambda c, rot, t, f: met_dfc(c, lambda cd: rot.get(cd, "")), iso_dfc, ytd_dfc)
    Q._acumular(fontes, "dva", lambda c, rot, t, f: met_dva(c), iso_dva, ytd_dva)
    iso_n, ytd_n = {}, {}                                 # depreciação das notas (só NOTAS_DA; ver juntar_notas)
    for so_custo in (0, 1):                               # a janela COMPLETA vence, mesmo de um documento mais antigo;
        Q._acumular([{"notas": {k: v for k, v in f["notas"].items() if v.get("so_custo", 0) == so_custo},
                      "rot": {"notas": {}}, "doc": f["doc"], "ano": f.get("ano")}        # a só-custo tapa o que falta
                     for f in fontes if f.get("notas")], "notas",
                    lambda c, rot, t, f: {"d_a": c.get("d_a"), "so_custo": c.get("so_custo", 0)}, iso_n, ytd_n)
    com_acoes = Q.acoes(fontes, ancoras, avisos)
    sem_minor: set = set()
    if info is not None:
        info.update(lucro_antigo=lucro_antigo, sem_minoritarios=sem_minor, ytd_dre=ytd_dre, iso_dre=iso_dre,
                    caixa_final=caixa_final, metodo=metodo)

    chaves = sorted({k for k in iso_dre} | {(t, f"{ano}Q{m // 3}") for (t, ano, m) in ytd_dre})
    linhas = []
    for (t, tri) in chaves:
        dre = Q._isolar(iso_dre, ytd_dre, t, tri)
        if not dre or dre.get("net_revenue") is None:
            continue
        q = int(tri[-1])
        fim = dt.date(int(tri[:4]), q * 3, [31, 30, 30, 31][q - 1])
        l = {k: None for k in CHAVES}
        l.update({"company": t, "quarter": tri, "period_end": fim.isoformat(), "source": doc_de.get((t, tri), "ITR")})
        l.update({k: v for k, v in dre.items() if k in l})
        if l["net_income"] is None and t not in Q.LUCRO_SO_CONSOLIDADO and Q._sem_minoritarios(balanco, t, tri, dre):
            l["net_income"] = dre.get("net_income_consolidated")
            if l["net_income"] is not None:
                sem_minor.add((t, tri))
        for iso, ytd in ((iso_dfc, ytd_dfc), (iso_dva, ytd_dva)):
            parte = Q._isolar(iso, ytd, t, tri)
            if parte is not None:
                l.update({k: v for k, v in parte.items() if k in l})
        l["_d_a_src"] = None
        if l["d_a"] is None and t in NOTAS_DA:            # o fluxo de caixa não traz a linha: vale a das notas
            nota = Q._isolar(iso_n, ytd_n, t, tri)
            if nota and nota.get("d_a") is not None:
                # so_custo ≠ 0: alguma janela usada (o trimestre, ou o ano/os 9 meses do 4T) só tem a parte do custo
                l["d_a"], l["_d_a_src"] = nota["d_a"], "notes" if not nota.get("so_custo") else "notes_cost_only"
        bal = balanco.get((t, tri))
        if bal:
            b = met_balanco(bal.get("bpa", {}), bal.get("bpp", {}))
            l.update({k: v for k, v in b.items() if k in l})
            l["_total_liab_equity"], l["_cash_bs"] = b.get("total_liab_equity"), b.get("cash_bs")
        if (t, tri) in com_acoes:
            l.update(com_acoes[(t, tri)])
        l["_cash_end_dfc"], l["_dfc_method"] = caixa_final.get((t, tri)), metodo.get((t, tri))
        _calc(l)
        linhas.append(l)
    _ltm(linhas)
    return linhas


def _ltm(linhas: list[dict]) -> None:
    """EBITDA de 12 meses e dívida líquida ÷ EBITDA: só com 4 trimestres SEGUIDOS e EBITDA positivo."""
    por = {(l["company"], l["quarter"]): l for l in linhas}
    for (t, tri), l in por.items():
        qs, q = [tri], tri
        for _ in range(3):
            q = Q._tri_anterior(q)
            qs.append(q)
        vals = [(por.get((t, x)) or {}).get("ebitda") for x in qs]
        l["ebitda_ltm"] = sum(vals) if all(v is not None for v in vals) else None
        nd, e = l.get("net_debt"), l["ebitda_ltm"]
        l["nd_ebitda"] = (nd / e) if (nd is not None and e is not None and e > 0) else None


# ── conferências (C1–C6 do plano) ────────────────────────────────────────────

def _dif(a, b) -> float | None:
    return None if a is None or b is None else abs(a - b)


_AVISO_LUCRO = re.compile(r"^(\S+) (\d{4}-\d{2}-\d{2})→(\d{4}-\d{2}-\d{2}) \((\w+)\): 3\.11\.01 (\S+) \+ 3\.11\.02 (\S+) ≠ 3\.11 (\S+) — usado o 3\.11\.01$")


def nota_do_lucro(aviso: str) -> dict:
    """O aviso do quarterly.py "a divisão do lucro não fecha" (registro do robô, em português) vira a nota C4 da
    página: em inglês, como as outras, e presa ao trimestre em que a janela termina. Aviso em formato que não
    conheço passa como veio (e sem trimestre) — antes aparecer torto do que sumir."""
    m = _AVISO_LUCRO.match(aviso.strip())
    if not m:
        return {"company": aviso.split(" ")[0], "quarter": "", "check": "C4", "level": "warn", "detail": aviso}
    t, ini, fim, doc, acion, mino, cons = m.groups()
    en = lambda s: s.replace(".", ",")                  # milhar do robô (ponto) → o da página (vírgula)
    return {"company": t, "quarter": Q._tri(fim) or "", "check": "C4", "level": "warn",
            "detail": f"{doc}, window {ini} to {fim}: shareholders' net income {en(acion)} + minorities {en(mino)} "
                      f"≠ consolidated net income {en(cons)}; the shareholders' line is used as filed"}


def conferir(linhas: list[dict], fontes: list[dict], info: dict) -> list[dict]:
    """→ [{company, quarter, check, level (block|warn|note), detail}]. block = a demonstração daquele trimestre não
    deve ser publicada; warn = publica e marca; note = vira anotação na página."""
    out = []

    def add(l, c, nivel, txt):
        out.append({"company": l["company"], "quarter": l["quarter"], "check": c, "level": nivel, "detail": txt})

    for l in linhas:
        g = l.get
        # C1 balanço fecha (ativo = passivo + patrimônio), tolerância 0,1%
        d = _dif(g("total_assets"), g("_total_liab_equity"))
        if d is not None and d > max(TOL, 0.001 * abs(g("total_assets"))):
            add(l, "C1", "block", f"total assets {g('total_assets'):,.0f} ≠ liabilities + equity {g('_total_liab_equity'):,.0f}")
        # C2 resultado fecha
        for nome, tot, partes in (("gross profit", "gross_profit", ("net_revenue", "cogs")),
                                  ("EBIT", "ebit", ("gross_profit", "opex")),
                                  ("net income", "net_income_consolidated", ("ni_continuing", "ni_discontinued"))):
            if g(tot) is None or g(partes[0]) is None:
                continue
            soma = sum((g(p) or 0.0) for p in partes)
            if abs(g(tot) - soma) > TOL:
                add(l, "C2", "block", f"{nome} {g(tot):,.0f} ≠ sum of its parts {soma:,.0f}")
        # C3 caixa fecha
        if all(g(k) is not None for k in ("chg_cash", "ocf", "cfi", "cff")):
            soma = g("ocf") + g("cfi") + g("cff") + (g("fx_cash") or 0.0)
            if abs(g("chg_cash") - soma) > TOL:
                add(l, "C3", "warn", f"change in cash {g('chg_cash'):,.0f} ≠ operating + investing + financing + FX {soma:,.0f}")
        d = _dif(g("_cash_end_dfc"), g("_cash_bs"))
        if d is not None and d > TOL:
            add(l, "C3", "warn", f"closing cash in the cash-flow statement {g('_cash_end_dfc'):,.0f} ≠ cash in the balance sheet {g('_cash_bs'):,.0f}")
        # C6 depreciação: fluxo de caixa × DVA
        a, b = g("d_a"), g("d_a_dva")
        if a is not None and b is not None and b > 0 and abs(a - b) > max(TOL, 0.02 * abs(b)):
            add(l, "C6", "warn", f"D&A in the cash flow {a:,.0f} vs value-added statement {b:,.0f} ({(a / b - 1) * 100:+.1f}%)")
        if l["net_income"] is None and l["company"] not in Q.LUCRO_SO_CONSOLIDADO:
            add(l, "C4", "note", "profit split not disclosed in this filing: net income to shareholders shown as not disclosed")
    # C2 formulário com os totais em branco: ignorado (vale a entrega anterior do período)
    for f in fontes:
        for (t, ini, fim), contas in sorted(f["dre"].items()):
            if Q.dre_em_branco(contas):
                out.append({"company": t, "quarter": Q._tri(fim) or "", "check": "C2", "level": "note",
                            "detail": f"{f['doc']} {f['ano']}, window {ini} to {fim}: gross profit, EBIT and pre-tax income "
                                      f"left blank in the filing; window ignored, the previous filing of the period stands"})
    # C5 ano em que vale a entrega original (decisão registrada em quarterly.SO_ORIGINAL)
    for (t, ano) in sorted(Q.SO_ORIGINAL):
        if any(l["company"] == t and l["quarter"].startswith(str(ano)) for l in linhas):
            out.append({"company": t, "quarter": f"{ano}Q4", "check": "C5", "level": "note",
                        "detail": f"{ano}: the comparative columns restated in the {ano + 1} filings do not add up "
                                  f"(blank totals and a net income that excludes discontinued operations); "
                                  f"the original {ano} filings are kept for the whole year"})
    # C4 divisão do lucro que não fecha (aviso do quarterly.py)
    for a in Q.avisos_do_lucro(fontes):
        out.append(nota_do_lucro(a))
    for (t, tri) in sorted(info.get("sem_minoritarios") or ()):
        out.append({"company": t, "quarter": tri, "check": "C4", "level": "note",
                    "detail": "no profit split filed; the balance sheet shows no minorities → consolidated = shareholders"})
    # C5 fechamento do ano: 1T + 2T + 3T tem de dar os 9 meses da entrega que vale. Não fecha quando os trimestres
    # vêm de safras diferentes (comparação reapresentada no ano seguinte) e, na Aura, até dentro do mesmo ano: a
    # moeda dela é o dólar, e trimestre e 9 meses são convertidos para real cada um pelo seu câmbio médio (3T26)
    por = {(l["company"], l["quarter"]): l for l in linhas}
    ytd = info.get("ytd_dre") or {}
    for (t, ano, m), acum in sorted(ytd.items()):
        if m != 9:
            continue
        tris = [por.get((t, f"{ano}Q{q}")) for q in (1, 2, 3)]
        if not all(tris):
            continue
        for k in ("net_revenue", "ebit", "net_income"):
            vals = [x.get(k) for x in tris]
            if any(v is None for v in vals) or acum.get(k) is None:
                continue
            if abs(sum(vals) - acum[k]) > TOL:
                out.append({"company": t, "quarter": f"{ano}Q3", "check": "C5", "level": "warn",
                            "detail": f"{k}: Q1 + Q2 + Q3 = {sum(vals):,.0f} vs nine months {acum[k]:,.0f} "
                                      f"(columns that do not add up: restated comparatives from a later filing or, "
                                      f"for a US$ reporter, quarter and nine months translated to R$ separately)"})
    return out


# ── revisões: entrega original × o que vale hoje ─────────────────────────────

def revisoes(vigente: list[dict], original: list[dict]) -> list[dict]:
    """Linhas em que o número de hoje difere do da entrega original em mais de 0,1% (e de R$ 1 mi)."""
    orig = {(l["company"], l["quarter"]): l for l in original}
    out = []
    for l in vigente:
        o = orig.get((l["company"], l["quarter"]))
        if not o:
            continue
        for k in REVISAVEIS:
            a, b = o.get(k), l.get(k)
            if a is None or b is None or abs(b - a) <= max(TOL, 0.001 * abs(a)):
                continue
            out.append({"company": l["company"], "quarter": l["quarter"], "key": k, "original": a, "current": b,
                        "change_pct": ((b / a - 1) * 100) if a else None})
    return out


# ── entregas e instantâneos ──────────────────────────────────────────────────

def entregas(fontes: list[dict]) -> list[dict]:
    """Uma linha por documento (empresa, tipo, data de referência): versão vigente, nº de versões, 1ª e última
    data de entrega, link do documento vigente."""
    por: dict[tuple, list[dict]] = {}
    for f in fontes:
        for e in f["entregas"]:
            por.setdefault((e["t"], e["doc"], e["refer"]), []).append(e)
    out = []
    for (t, doc, refer), es in sorted(por.items()):
        es = sorted({(e["version"], e["received"], e["id"], e["link"]) for e in es})
        ult = es[-1]
        out.append({"company": t, "doc": doc, "refer": refer, "quarter": Q._tri(refer), "version": ult[0],
                    "versions": len({e[0] for e in es}), "first_received": min(e[1] for e in es if e[1]) if any(e[1] for e in es) else "",
                    "last_received": ult[1], "id": ult[2], "link": ult[3]})
    return out


def instantaneos(fontes: list[dict], pasta: str, emp: dict | None = None) -> tuple[int, int]:
    """Guarda as linhas CRUAS do próprio período de cada documento na 1ª vez que aquela versão é vista:
    pasta/<co>/<DOC>_<refer>_v<n>.json.gz. Nunca sobrescreve — é o que preserva o "as first reported" quando a
    companhia reapresenta (o zip da CVM troca a versão antiga pela nova). → (novos, já existentes)."""
    emp = emp or empresas()
    versao = {(e["company"], e["doc"], e["refer"]): e["version"] for e in entregas(fontes)}
    novos = velhos = 0
    for f in fontes:
        ano = str(f["ano"])
        por_doc: dict[tuple, dict] = {}
        for chave in ("dre", "dfc", "dva", "bpa", "bpp"):
            for (t, ini, fim), contas in f[chave].items():
                if fim[:4] != ano:
                    continue
                refer = fim if f["doc"] == "ITR" or fim[5:] == "12-31" else fim
                # no ITR a janela de 3 meses e a acumulada pertencem ao documento do FIM da janela
                d = por_doc.setdefault((t, refer), {})
                rot = f["rot"][chave].get((t, ini, fim), {})
                d.setdefault(chave, []).append({"from": ini, "to": fim,
                                                "lines": [[cd, rot.get(cd, ""), v] for cd, v in sorted(contas.items())]})
        for (t, refer), demos in por_doc.items():
            v = versao.get((t, f["doc"], refer))
            if v is None:
                continue
            p = os.path.join(pasta, emp[t]["co"], f"{f['doc']}_{refer}_v{v}.json.gz")
            if os.path.exists(p):
                velhos += 1
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            corpo = {"co": emp[t]["co"], "doc": f["doc"], "refer": refer, "version": v, "currency": "BRL",
                     "scale": "thousand", "statements": demos}
            with gzip.open(p, "wt", encoding="utf-8") as g:
                json.dump(corpo, g, ensure_ascii=False, separators=(",", ":"))
            novos += 1
    return novos, velhos


# ── pacote por empresa (só fatos públicos) ───────────────────────────────────

def pacotes(linhas: list[dict], confs: list[dict], revs: list[dict], docs: list[dict],
            emp: dict | None = None, gerado: str | None = None) -> dict[str, dict]:
    """{co: pacote}. Formato em colunas (uma lista por chave, alinhada a `quarters`): pequeno e direto de plotar."""
    emp = emp or empresas()
    out = {}
    for t, e in emp.items():
        ls = sorted((l for l in linhas if l["company"] == t), key=lambda l: l["quarter"])
        if not ls:
            continue
        out[e["co"]] = {
            "co": e["co"], "name": e["name"], "regulator": "cvm", "filed_as": t, "currency": "BRL",
            "scale": "thousand", "dictionary_version": VERSAO_DICIONARIO, "generated": gerado or "",
            "quarters": [l["quarter"] for l in ls],
            "source": [l["source"] for l in ls],
            "metrics": {k: [l.get(k) for l in ls] for k in CHAVES},
            "checks": [{k: c[k] for k in ("quarter", "check", "level", "detail")} for c in confs if c["company"] == t],
            "revisions": [{k: r[k] for k in ("quarter", "key", "original", "current", "change_pct")} for r in revs if r["company"] == t],
            "filings": [{k: d[k] for k in ("doc", "refer", "quarter", "version", "versions", "first_received", "last_received", "link")}
                        for d in docs if d["company"] == t],
        }
        if any(l.get("_d_a_src") for l in ls):              # de onde veio a depreciação (a tela escreve isto)
            so_custo = [l["quarter"] for l in ls if l.get("_d_a_src") == "notes_cost_only"]
            texto = NOTA_DA + (" " + NOTA_DA_SO_CUSTO.format(q=", ".join(so_custo)) if so_custo else "")
            out[e["co"]]["metric_notes"] = {"d_a": texto, "ebitda": texto}
            out[e["co"]]["d_a_source"] = [l.get("_d_a_src") for l in ls]
    return out


def dicionario_json() -> list[dict]:
    return [{"key": k, "label": n, "statement": s, "kind": tp, "rule": r} for k, n, s, tp, r in DICIONARIO]


def gravar_site(pacs: dict[str, dict], pasta: str, gerado: str | None = None) -> dict:
    """Os arquivos que a página das empresas lê (PLANO 20.5): `<co>.json` por empresa, `dictionary.json` e o `index.json`
    (o que existe, de quando a quando, e a última entrega — a tela decide o que mostrar sem baixar os nove pacotes).
    Só fato público do regulador. Pacote de empresa que não veio nesta rodada fica como estava (nunca apaga)."""
    os.makedirs(pasta, exist_ok=True)
    indice: dict = {"generated": gerado or "", "dictionary_version": VERSAO_DICIONARIO, "companies": {}}
    velho = os.path.join(pasta, "index.json")
    if os.path.exists(velho):                               # rodada parcial: quem não veio continua no índice
        try:
            with open(velho, encoding="utf-8") as f:
                indice["companies"] = dict(json.load(f).get("companies") or {})
        except (OSError, ValueError):
            pass
    for co, p in sorted(pacs.items()):
        if not p.get("quarters"):
            continue
        with open(os.path.join(pasta, f"{co}.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(p, f, ensure_ascii=False, separators=(",", ":"))
        ult = max(p.get("filings") or [{}], key=lambda d: (d.get("last_received") or "", d.get("quarter") or ""))
        indice["companies"][co] = {
            "name": p["name"], "regulator": p["regulator"], "filed_as": p["filed_as"], "currency": p["currency"],
            "scale": p["scale"], "quarters": len(p["quarters"]), "first": p["quarters"][0], "last": p["quarters"][-1],
            "generated": p.get("generated") or gerado or "",
            "last_filing": {k: ult.get(k) for k in ("doc", "refer", "quarter", "version", "last_received", "link")} if ult else None,
        }
    with open(os.path.join(pasta, "dictionary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(dicionario_json(), f, ensure_ascii=False, separators=(",", ":"))
    with open(velho, "w", encoding="utf-8", newline="\n") as f:
        json.dump(indice, f, ensure_ascii=False, indent=1, sort_keys=True)
    return indice


def ler_pacotes(pasta: str) -> dict[str, dict]:
    """Os pacotes já gravados por uma rodada (`--saida`/pacotes) — para regravar o site sem montar tudo de novo."""
    out = {}
    for n in sorted(os.listdir(pasta)):
        if n.endswith(".json") and n not in ("dictionary.json", "index.json"):
            with open(os.path.join(pasta, n), encoding="utf-8") as f:
                p = json.load(f)
            if isinstance(p, dict) and p.get("co") and p.get("quarters"):
                out[p["co"]] = p
    return out


# ── conferência cruzada: espinha × robô do Quarterly ─────────────────────────

def contra_o_robo(linhas: list[dict], do_robo: list[dict]) -> dict:
    """Para cada (empresa, trimestre, coluna) que o quarterly.py calcula: o número da espinha tem de ser IGUAL.
    → {comparados, diferentes: [...], so_espinha: n, so_robo: [...]} (só_espinha = cobertura nova, ex.: caixa da
    Aura nos trimestres em que ela entrega o fluxo pelo método direto)."""
    esp = {(l["company"], l["quarter"]): l for l in linhas}
    comparados, dif, so_robo, so_esp = 0, [], [], 0
    vistos = set()
    por_empresa: dict[str, int] = {}
    for r in do_robo:
        k = (r["company"], r["quarter"])
        if k[0] not in {l["company"] for l in linhas}:
            continue                                   # holdings fora da cobertura (o robô lê, a espinha não)
        vistos.add(k)
        e = esp.get(k)
        for col in DO_ROBO:
            if col not in r:
                if (e or {}).get(col) is not None:
                    so_esp += 1                    # o robô nem monta a coluna neste trimestre (ex.: fluxo de caixa da Aura)
                continue
            a, b = r[col], (e or {}).get(col)
            if a is None and b is None:
                continue
            if a is None:
                so_esp += 1
                continue
            if b is None:
                so_robo.append({"company": k[0], "quarter": k[1], "key": col, "robot": a})
                continue
            comparados += 1
            por_empresa[k[0]] = por_empresa.get(k[0], 0) + 1
            if abs(a - b) > 1e-6 * max(1.0, abs(a)):
                dif.append({"company": k[0], "quarter": k[1], "key": col, "robot": a, "spine": b})
    extras = sorted(k for k in esp if k not in vistos)
    return {"comparados": comparados, "diferentes": dif, "so_espinha": so_esp, "so_robo": so_robo,
            "trimestres_so_espinha": extras, "por_empresa": por_empresa}


def fontes_do_robo(anos: list[int], caches: list[str]) -> list[dict]:
    """As fontes como o quarterly.py as lê (csv.DictReader no arquivo inteiro) — a 2ª leitura, independente."""
    fontes = []
    for ano in sorted(anos, reverse=True):
        for doc in ("ITR", "DFP"):
            z = abrir(ano, doc, caches)
            if z is None:
                continue
            f = Q.ler_zip(z, doc)
            f["ano"] = ano
            fontes.append(f)
            z.close()
    return fontes


# ── Excel ────────────────────────────────────────────────────────────────────

def excel(pac: dict, caminho: str) -> None:
    """Um Excel por empresa: Quarterly (dicionário × trimestres, R$ mi), Annual, Checks, Revisions, Filings,
    Dictionary. Só leitura humana — a página lê o JSON."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    qs = pac["quarters"]
    negrito, cinza = Font(bold=True), PatternFill("solid", fgColor="F2F2F2")
    nome = {d[0]: d[1] for d in DICIONARIO}
    grupo = {d[0]: d[2] for d in DICIONARIO}

    def escala(k, v):
        if v is None:
            return None
        if k == "nd_ebitda":
            return round(v, 2)
        if k.startswith("shares"):
            return round(v / 1e6, 3)
        return round(v / 1000.0, 1)                      # R$ mil → R$ mi

    ws = wb.active
    ws.title = "Quarterly"
    ws.append(["R$ million (shares in millions; net debt / EBITDA in x)", "key"] + qs)
    for k in CHAVES:
        ws.append([nome[k], k] + [escala(k, v) for v in pac["metrics"][k]])
    ws2 = wb.create_sheet("Annual")
    anos = sorted({q[:4] for q in qs})
    ws2.append(["R$ million — flows: sum of the 4 quarters (only complete years); stocks: year end", "key"] + anos)
    for k in CHAVES:
        if k in ("ebitda_ltm",):
            continue
        linha = [nome[k], k]
        for a in anos:
            idx = [i for i, q in enumerate(qs) if q[:4] == a]
            vals = [pac["metrics"][k][i] for i in idx]
            fim = [pac["metrics"][k][i] for i in idx if qs[i].endswith("Q4")]
            if TIPO[k] == "stock" or grupo[k] in ("balance", "shares", "ratios"):
                linha.append(escala(k, fim[0]) if fim else None)
            else:
                linha.append(escala(k, sum(vals)) if len(vals) == 4 and all(v is not None for v in vals) else None)
        ws2.append(linha)
    for w in (ws, ws2):
        for c in w[1]:
            c.font, c.fill = negrito, cinza
        w.freeze_panes = "C2"
        w.column_dimensions["A"].width, w.column_dimensions["B"].width = 44, 24
        for i in range(3, w.max_column + 1):
            w.column_dimensions[get_column_letter(i)].width = 11
        for row in w.iter_rows(min_row=2, min_col=3):
            for c in row:
                c.number_format = "#,##0.0;[Red]-#,##0.0"
                c.alignment = Alignment(horizontal="right")
    for titulo, cols, dados in (
            ("Checks", ["quarter", "check", "level", "detail"], pac["checks"]),
            ("Revisions", ["quarter", "key", "original", "current", "change_pct"], pac["revisions"]),
            ("Filings", ["doc", "refer", "quarter", "version", "versions", "first_received", "last_received", "link"], pac["filings"])):
        w = wb.create_sheet(titulo)
        w.append(cols)
        for d in dados:
            w.append([d.get(c) for c in cols])
        for c in w[1]:
            c.font, c.fill = negrito, cinza
        for i, c in enumerate(cols, 1):
            w.column_dimensions[get_column_letter(i)].width = 90 if c in ("detail", "link") else 16
    w = wb.create_sheet("Dictionary")
    w.append(["key", "label", "statement", "kind", "rule"])
    for d in DICIONARIO:
        w.append(list(d))
    for c in w[1]:
        c.font, c.fill = negrito, cinza
    for i, larg in enumerate((24, 44, 14, 8, 70), 1):
        w.column_dimensions[get_column_letter(i)].width = larg
    wb.save(caminho)


# ── linha de comando ─────────────────────────────────────────────────────────

def _limpa(l: dict) -> dict:
    return {k: v for k, v in l.items() if not k.startswith("_")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Espinha de dados das empresas (CVM): dicionário único + conferências.")
    ap.add_argument("--cache", action="append", required=True, help="pasta com os zips da CVM (a mais nova primeiro)")
    ap.add_argument("--anos", type=int, nargs="*", help="padrão: 2010 até o ano corrente")
    ap.add_argument("--saida", required=True, help="pasta de saída (pacotes, relatório, Excel)")
    ap.add_argument("--baixar", type=int, nargs="*", help="anos a baixar de novo para o 1º cache antes de montar")
    ap.add_argument("--conferir-robo", action="store_true", help="monta também pelo quarterly.py e exige diferença zero")
    ap.add_argument("--excel", action="store_true", help="grava um Excel por empresa")
    ap.add_argument("--sem-ancoras", action="store_true", help="não lê as âncoras de ações do banco (só leitura)")
    ap.add_argument("--do-dia", metavar="PASTA", help="lê também as entregas que o zip ainda não tem (lista da B3 + "
                    "pacote do sistema da CVM, ver cvm_enet.py); PASTA = onde os pacotes baixados ficam guardados")
    ap.add_argument("--notas", metavar="ARQ", help="livro da depreciação lida nas notas explicativas (cvm_notes.py); "
                    "padrão: _shared/cvm_notes_ledger.json")
    ap.add_argument("--sem-notas", action="store_true", help="não usa o livro das notas (Aura fica sem depreciação)")
    ap.add_argument("--site", metavar="PASTA", help="grava também os arquivos que a página das empresas lê "
                    "(company-data/: um .json por empresa + dictionary.json + index.json)")
    a = ap.parse_args(argv)
    hoje = Q.hoje_sp()
    anos = a.anos or list(range(2010, hoje.year + 1))
    for ano in a.baixar or []:
        for doc, url in (("ITR", Q.CVM_ITR), ("DFP", Q.CVM_DFP)):
            b = Q.baixar(url.format(y=ano))
            if b:
                os.makedirs(a.cache[0], exist_ok=True)
                with open(os.path.join(a.cache[0], f"{doc.lower()}_cia_aberta_{ano}.zip"), "wb") as f:
                    f.write(b)
    emp = empresas()
    ancoras = None
    if not a.sem_ancoras:
        try:
            ancoras = Q.ancoras_de_acoes()
        except Exception as e:  # noqa: BLE001
            Q._log(f"  [espinha] âncoras de ações indisponíveis ({e}) — seguindo sem")
    fontes = colher(anos, a.cache, emp)
    if not fontes:
        Q._log("  [espinha] nenhum zip encontrado nos caches")
        return 1
    n_notas = 0 if a.sem_notas else juntar_notas(fontes, ler_livro(a.notas))
    fontes_zip, do_dia, avisos_dia = fontes, [], []
    if a.do_dia:
        import cvm_enet as E              # aqui dentro: o cvm_enet importa este módulo
        do_dia = E.novidades(emp, fontes_zip, hoje, a.do_dia, avisos=avisos_dia)
        fontes = do_dia + fontes_zip      # a entrega do dia é a mais nova: entra na frente
        for f in do_dia:
            e = f["entregas"][0]
            Q._log(f"  [espinha] do dia: {e['t']} {e['doc']} {e['refer']} v{e['version']} ({e['received_at']})")
            if e["t"] in NOTAS_DA and not a.sem_notas:      # a depreciação da entrega do dia: notas do MESMO pacote
                import cvm_notes as N
                dre = {(ini, fim): c for (t, ini, fim), c in f["dre"].items() if t == e["t"]}
                try:
                    r = N.ler_documento(N.textos_do_pacote(os.path.join(a.do_dia, str(e["id"]), "pacote.zip")), dre)
                except Exception as err:  # noqa: BLE001 — sem notas a entrega entra do mesmo jeito, sem depreciação
                    r = {"status": f"erro: {err}", "janelas": []}
                f["notas"] = {(e["t"], j["ini"], j["fim"]): {"d_a": float(j["d_a"]),
                                                             "so_custo": 0 if j.get("completo", True) else 1}
                              for j in r["janelas"] if j.get("d_a") is not None}
                n_notas += len(f["notas"])
                Q._log(f"  [espinha] do dia: notas de {e['t']} {e['refer']}: {r['status']}")
        for av in avisos_dia:
            Q._log(f"  [espinha] do dia, NÃO lido: {av}")
    descartes: list[str] = []
    info: dict = {}
    linhas = montar(fontes, ancoras, descartes, info)
    confs = conferir(linhas, fontes, info)
    originais = montar(so_originais(fontes), ancoras, [], {})
    revs = revisoes(linhas, originais)
    docs = entregas(fontes)
    os.makedirs(a.saida, exist_ok=True)
    novos, velhos = instantaneos(fontes, os.path.join(a.saida, "snapshots"), emp)
    pacs = pacotes(linhas, confs, revs, docs, emp, hoje.isoformat())
    os.makedirs(os.path.join(a.saida, "pacotes"), exist_ok=True)
    for co, p in pacs.items():
        with open(os.path.join(a.saida, "pacotes", f"{co}.json"), "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False, separators=(",", ":"))
        if a.excel:
            excel(p, os.path.join(a.saida, f"{co}_spine.xlsx"))
    with open(os.path.join(a.saida, "pacotes", "dictionary.json"), "w", encoding="utf-8") as f:
        json.dump(dicionario_json(), f, ensure_ascii=False, indent=1)
    if a.site:
        gravar_site(pacs, a.site, hoje.isoformat())
    escalas = sorted(set().union(*(f["escalas"] for f in fontes)))
    resumo = {"gerado": hoje.isoformat(), "anos": [min(anos), max(anos)], "empresas": len(pacs),
              "trimestres": len(linhas), "por_empresa": {emp[t]["co"]: sum(1 for l in linhas if l["company"] == t) for t in emp},
              "moeda_escala": sorted({(m, e) for _, m, e in escalas}),
              "conferencias": {c: {n: sum(1 for x in confs if x["check"] == c and x["level"] == n)
                                   for n in ("block", "warn", "note")} for c in ("C1", "C2", "C3", "C4", "C5", "C6")},
              "revisoes": len(revs), "entregas": len(docs),
              "entregas_reapresentadas": sum(1 for d in docs if d["versions"] > 1 or d["version"] > 1),
              "instantaneos": {"novos": novos, "ja_existiam": velhos}, "acoes_descartadas": descartes,
              "notas": {"janelas_lidas": n_notas,
                        "trimestres_com_depreciacao_das_notas": sum(1 for l in linhas if l.get("_d_a_src")),
                        "trimestres_so_com_a_parte_do_custo": sorted(f"{emp[l['company']]['co']} {l['quarter']}" for l in linhas
                                                                    if l.get("_d_a_src") == "notes_cost_only"),
                        "trimestres_sem_depreciacao": sorted(f"{emp[l['company']]['co']} {l['quarter']}" for l in linhas
                                                             if l["company"] in NOTAS_DA and l.get("d_a") is None)}}
    if a.do_dia:
        resumo["do_dia"] = {"entregas": [{k: f["entregas"][0][k] for k in ("t", "doc", "refer", "version", "received_at", "id")}
                                         for f in do_dia], "nao_lidas": avisos_dia}
    if a.conferir_robo:
        # o robô só lê os zips: a comparação é com a espinha montada dos MESMOS zips (sem a entrega do dia)
        robo = Q.montar(fontes_do_robo(anos, a.cache), ancoras, [])
        resumo["contra_o_robo"] = contra_o_robo(montar(fontes_zip, ancoras, [], {}) if do_dia else linhas, robo)
    with open(os.path.join(a.saida, "resumo.json"), "w", encoding="utf-8") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=1, default=str)
    with open(os.path.join(a.saida, "linhas.json"), "w", encoding="utf-8") as f:
        json.dump({"linhas": [_limpa(l) for l in linhas], "conferencias": confs, "revisoes": revs, "entregas": docs},
                  f, ensure_ascii=False, separators=(",", ":"))
    Q._log(f"  [espinha] {len(linhas)} trimestres de {len(pacs)} empresas; conferências: "
           + ", ".join(f"{c} {sum(v.values())}" for c, v in resumo["conferencias"].items())
           + f"; {len(revs)} revisões; instantâneos novos {novos}")
    if a.conferir_robo:
        r = resumo["contra_o_robo"]
        Q._log(f"  [espinha × robô] {r['comparados']} números comparados, {len(r['diferentes'])} diferentes, "
               f"{len(r['so_robo'])} só no robô, {r['so_espinha']} só na espinha")
        return 0 if not r["diferentes"] and not r["so_robo"] else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
