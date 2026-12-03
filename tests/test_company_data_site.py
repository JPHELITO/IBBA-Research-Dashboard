# -*- coding: utf-8 -*-
"""Os arquivos que a página das empresas lê (company-data/): inteiros e coerentes entre si.

São fato público do regulador, gerados por `_shared/company_spine.py --site`. Este teste não confere NÚMEROS (isso é da
espinha, contra o robô e contra o leitor do dia); confere a FORMA, para uma rodada parcial ou um arquivo cortado não
chegar ao site: índice ↔ arquivos, séries do tamanho dos trimestres, chaves dentro do dicionário único, trimestres em
ordem, links das entregas e o que a página usa (company-page.js) presente em todo pacote.
"""
import json
import math
import os
import re

import pytest

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PASTA = os.path.join(RAIZ, "company-data")
# as linhas que a tela desenha (STM e KEY do company-page.js): têm de existir no dicionário e em todo pacote
DA_TELA = ["net_revenue", "cogs", "gross_profit", "selling", "g_and_a", "other_op", "impairment", "equity_income", "ebit",
           "d_a", "ebitda", "fin_result", "pretax", "taxes", "net_income_consolidated", "ni_minorities", "net_income",
           "ocf", "capex", "fcf", "cfi", "cff", "div_paid", "chg_cash", "cash", "receivables", "inventories", "ppe",
           "total_assets", "suppliers", "debt", "net_debt", "equity", "nd_ebitda"]


def _ler(nome):
    with open(os.path.join(PASTA, nome + ".json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def indice():
    return _ler("index")


@pytest.fixture(scope="module")
def dicionario():
    return _ler("dictionary")


def test_indice_e_arquivos_batem(indice):
    arquivos = {f[:-5] for f in os.listdir(PASTA) if f.endswith(".json")} - {"index", "dictionary"}
    assert arquivos == set(indice["companies"]), "empresa no índice sem arquivo (ou arquivo fora do índice)"
    assert len(arquivos) >= 9


def test_cadastro_conhece_todas(indice):
    with open(os.path.join(RAIZ, "_shared", "company_registry.json"), encoding="utf-8") as f:
        cad = {c["co"]: c for c in json.load(f)["companies"]}
    for co, info in indice["companies"].items():
        assert co in cad and cad[co].get("covered"), co
        assert cad[co].get("regulator") == info["regulator"], co


def test_dicionario_unico(dicionario):
    chaves = [d["key"] for d in dicionario]
    assert len(chaves) == len(set(chaves))
    for d in dicionario:
        assert d["label"] and d["statement"] in ("income", "cash", "distribution", "balance", "shares", "ratios"), d
        assert d["kind"] in ("flow", "calc", "stock"), d
    assert set(DA_TELA) <= set(chaves), sorted(set(DA_TELA) - set(chaves))


def test_cada_pacote_inteiro(indice, dicionario):
    chaves = {d["key"] for d in dicionario}
    for co, info in indice["companies"].items():
        p = _ler(co)
        q = p["quarters"]
        assert p["co"] == co and p["regulator"] == info["regulator"] and p["currency"] == info["currency"], co
        assert q and all(re.fullmatch(r"\d{4}Q[1-4]", x) for x in q), co
        assert q == sorted(set(q)), co + ": trimestres fora de ordem ou repetidos"
        assert info["quarters"] == len(q) and info["first"] == q[0] and info["last"] == q[-1], co
        assert set(p["metrics"]) <= chaves, (co, sorted(set(p["metrics"]) - chaves))
        assert set(DA_TELA) <= set(p["metrics"]), (co, sorted(set(DA_TELA) - set(p["metrics"])))
        for k, serie in p["metrics"].items():
            assert len(serie) == len(q), (co, k)
            assert all(v is None or (isinstance(v, (int, float)) and math.isfinite(v)) for v in serie), (co, k)
        assert p["metrics"]["net_revenue"][-1] is not None, co + ": último trimestre sem receita"
        for campo in ("source", "d_a_source"):
            if p.get(campo) is not None:
                assert len(p[campo]) == len(q), (co, campo)


def test_entregas_revisoes_e_notas(indice):
    for co in indice["companies"]:
        p = _ler(co)
        q = set(p["quarters"])
        assert p["filings"], co
        soltas = 0
        for f in p["filings"]:
            assert f["doc"] in ("ITR", "DFP") and f["version"] >= 1, (co, f)
            assert re.match(r"https?://(www\.)?rad\.cvm\.gov\.br/", f["link"] or ""), (co, f.get("link"))
            if f["quarter"] is None:
                # o regulador às vezes registra a entrega com data de referência que não fecha trimestre (Aura: DFP
                # "2019-01-01"). O arquivo guarda o fato; a página só lista entrega ligada a um trimestre da série.
                assert not re.search(r"-(03-31|06-30|09-30|12-31)$", f["refer"]), (co, f)
                soltas += 1
            else:
                assert f["quarter"] in q, (co, f)
        assert soltas <= 1, co + ": entregas demais sem trimestre"
        assert any(f["quarter"] == p["quarters"][-1] for f in p["filings"]), co + ": último trimestre sem entrega"
        for r in p.get("revisions") or []:
            assert r["quarter"] in q and r["key"] in p["metrics"], (co, r)
        for c in p.get("checks") or []:
            assert c["quarter"] in q and c["detail"], (co, c)
