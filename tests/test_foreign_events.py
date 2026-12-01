# -*- coding: utf-8 -*-
"""Testes do robô de eventos das ESTRANGEIRAS (update_foreign_events.py).

Fixtures = respostas REAIS das fontes (01/12/2026), sem e-mails de contato: comunicados da TMX
(Hudbay, Lundin, Capstone, Ero, Aclara), o calendário MZ da Ternium, os eventos do site da
CMPC, o post de call da Southern Copper e o convite em PDF da Grupo México.
Os horários esperados são os que o usuário cadastrou À MÃO para o 3T26 — o robô tem de bater.

Rodar:  python -m pytest tests/test_foreign_events.py -q
"""
import datetime as dt
import json
import os
import sys

import pytest

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "..", "_shared"))
import update_foreign_events as ext   # noqa: E402

FIX = os.path.join(BASE, "fixtures", "foreign")
D = dt.date
CATS = {"earn": "cat-earn", "call": "cat-call", "pub": "cat-pub"}


def raw(name):
    p = os.path.join(FIX, name)
    if not os.path.exists(p):
        pytest.skip(f"fixture ausente: {p}")
    with open(p, encoding="utf-8") as f:
        return f.read()


def notice(name, ticker, filed):
    t = raw(name)
    head, body = t.split("\n", 1)
    return {(x["kind"], x["period"]): x for x in
            ext.notice_findings(ticker, head, head + ". " + body, filed, "link", "tmx:1")}


# ───────────────────────── hora e fuso ─────────────────────────

@pytest.mark.parametrize("texto, esperado", [
    ("from 9:00 am to 12:00 pm ET at", (9, 0, "America/New_York")),            # intervalo
    ("Time: 7:00 AM PCT | 9:00 AM EST", (9, 0, "America/New_York")),           # NY manda
    ("12:30 p.m. ET (9:30 a.m. PT; 1:30 p.m. BRT)", (13, 30, "America/Sao_Paulo")),  # BRT manda
    ("a la 11:00 a.m. (Hora de México)", (11, 0, "America/Mexico_City")),
    ("at 1:30 p.m. Vancouver time", (13, 30, "America/Vancouver")),
    ("held at 10:00am (AWST) on", (10, 0, "Australia/Perth")),
    ("beginning at 9:00 a.m. The Investor Day", None),                          # sem fuso: não chuta
])
def test_hora_com_fuso(texto, esperado):
    assert ext.find_time(texto) == esperado


def test_conversao_respeita_horario_de_verao():
    assert ext.to_brt(D(2026, 6, 17), 9, 0, "America/New_York") == (D(2026, 6, 17), "10:00")   # EDT
    assert ext.to_brt(D(2027, 2, 17), 8, 0, "America/New_York") == (D(2027, 2, 17), "10:00")   # EST
    assert ext.to_brt(D(2026, 11, 4), 10, 0, "Australia/Perth") == (D(2026, 11, 3), "23:00")   # vira o dia


@pytest.mark.parametrize("texto, ref, per", [
    ("Third Quarter 2026 Results", None, "3Q26"),
    ("4th Quarter & FY 2026 Conference Call - 8:00 am ET", None, "4Q26"),
    ("Fourth Quarter and Full Year 2025 Operating and Financial Results", None, "4Q25"),
    ("SCC Conference Call 3Q26 details", None, "3Q26"),
    ("resultados del Tercer Trimestre del 2026", None, "3Q26"),
    ("Capstone Copper to Release Third Quarter Results on October 29", D(2026, 10, 29), "3Q26"),
    ("to Release Fourth Quarter Results", D(2027, 2, 18), "4Q26"),
    ("Q3 2026 results", None, "3Q26"),
])
def test_trimestre(texto, ref, per):
    assert ext.period_from(texto, ref) == per


# ───────────────────────── comunicados (TMX) = os manuais do 3T26 ─────────────────────────

@pytest.mark.parametrize("arq, ticker, filed, call, hora, release", [
    ("tmx_hbm_3q26_call.txt", "HBM.TO", D(2026, 10, 15), D(2026, 11, 12), "13:00", D(2026, 11, 12)),
    ("tmx_lun_3q26_call.txt", "LUN.TO", D(2026, 10, 15), D(2026, 11, 5), "11:00", D(2026, 11, 4)),
    # "followed by an investor conference call the same day at 5:00 pm ET (Friday, October 30 …
    #  Australian Eastern Time)" — a call é no dia 29, não no 30 da Austrália
    ("tmx_cs_3q26_release.txt", "CS.TO", D(2026, 10, 5), D(2026, 10, 29), "18:00", D(2026, 10, 29)),
    ("tmx_ero_3q26_release.txt", "ERO.TO", D(2026, 10, 1), D(2026, 11, 3), "12:30", D(2026, 11, 2)),
])
def test_call_e_release_batem_com_o_cadastro_manual(arq, ticker, filed, call, hora, release):
    f = notice(arq, ticker, filed)
    assert f[("call", "3Q26")]["date"] == call and f[("call", "3Q26")]["time"] == hora
    assert f[("earn", "3Q26")]["date"] == release and f[("earn", "3Q26")]["time"] is None


def test_capital_markets_day_e_investor_day():
    ero = notice("tmx_ero_cmd_2026.txt", "ERO.TO", D(2026, 9, 1))[("event", None)]
    assert (ero["date"], ero["time"], ero["title"]) == (D(2026, 9, 14), "13:30", "2026 Capital Markets Day")
    lun = notice("tmx_lun_cmd_2026.txt", "LUN.TO", D(2026, 6, 10))[("event", None)]
    assert (lun["date"], lun["time"]) == (D(2026, 6, 17), "10:00")
    ara = notice("tmx_ara_investor_day.txt", "ARA.TO", D(2026, 10, 1))[("event", None)]
    assert (ara["date"], ara["time"], ara["title"]) == (D(2026, 10, 20), None, "2026 Investor Day")


def test_assembleia_nao_pega_a_data_do_comunicado():
    agm = notice("tmx_lun_agm_2026.txt", "LUN.TO", D(2026, 4, 1))[("agm", None)]
    assert (agm["date"], agm["time"]) == (D(2026, 5, 7), "17:30")        # 1:30 p.m. Vancouver


def test_grupo_mexico_convite_em_espanhol():
    t = raw("gmex_3t26_invitacion.txt")
    f = ext.notice_findings("GMEXICOB.MX", "Conferencia telefónica resultados 3T26", t,
                            D(2026, 10, 15), "link", "gmex:x")
    call = [x for x in f if x["kind"] == "call"][0]
    assert (call["period"], call["date"], call["time"]) == ("3Q26", D(2026, 10, 22), "14:00")


def test_convite_velho_na_home_nao_vira_evento_do_ano_seguinte():
    t = raw("gmex_3t26_invitacion.txt")
    f = ext.notice_findings("GMEXICOB.MX", "Conferencia telefónica resultados 3T26", t,
                            D(2026, 11, 30), "link", "gmex:x")
    assert not [x for x in f if x["kind"] == "call"]


def test_southern_copper_post_de_call():
    t = raw("scco_3q26_call_details.html")
    head, body = t.split("\n", 1)
    f = ext.notice_findings("SCCO", head, head + ". " + ext._txt(body), D(2026, 10, 20), "l", "scco:x")
    call = [x for x in f if x["kind"] == "call"][0]
    assert (call["period"], call["date"], call["time"]) == ("3Q26", D(2026, 10, 22), "12:00")


# ───────────────────────── calendários estruturados ─────────────────────────

def test_ternium_pelo_calendario_mz():
    rows = json.loads(raw("mz_ternium_calendar.json"))
    f = {(x["kind"], x["period"]): x for x in ext.mz_findings("TX", rows, D(2026, 10, 1))}
    assert (f[("call", "3Q26")]["date"], f[("call", "3Q26")]["time"]) == (D(2026, 11, 4), "10:00")
    assert f[("earn", "3Q26")]["date"] == D(2026, 11, 3)
    assert (f[("call", "4Q26")]["date"], f[("call", "4Q26")]["time"]) == (D(2027, 2, 17), "10:00")


def test_cmpc_release_nao_vira_call():
    rows = json.loads(raw("cmpc_events.json"))["data"]
    f = {(x["kind"], x["period"]): x for x in ext.cmpc_findings(rows, D(2026, 10, 1))}
    assert (f[("call", "3Q26")]["date"], f[("call", "3Q26")]["time"]) == (D(2026, 11, 6), "10:00")
    assert f[("earn", "3Q26")]["date"] == D(2026, 11, 5) and f[("earn", "3Q26")]["time"] is None
    assert ("call", "4Q26") not in f and f[("earn", "4Q26")]["date"] == D(2027, 1, 28)


# ───────────────────────── regras de gravação ─────────────────────────

def _achado(**kw):
    a = {"ticker": "TX", "kind": "call", "period": "4Q26", "date": D(2027, 2, 17), "time": "10:00",
         "note": "", "link": "l", "src": "mz", "structured": True, "filed": D(2026, 12, 1)}
    a.update(kw)
    return a


def test_cria_com_hora_e_categoria_certa():
    new, upd, ret, div = ext.plan([_achado()], [], CATS, D(2026, 12, 1), False, {"TX"})
    assert len(new) == 1 and new[0]["title"] == "TX | 4Q26 Conference Call"
    assert new[0]["category_id"] == "cat-call" and new[0]["start_time"] == "10:00"
    assert new[0]["all_day"] is False and new[0]["source"] == "ir"


def test_o_seu_manda_e_a_divergencia_e_avisada():
    sua = {"id": "m", "company": "TX", "category_id": "cat-call", "source": None,
           "title": "TX | 4Q26 Conference Call", "start_date": "2027-02-18"}
    new, upd, ret, div = ext.plan([_achado()], [sua], CATS, D(2026, 12, 1), False, {"TX"})
    assert new == [] and div and div[0][:4] == ("TX", "4Q26 call", "2027-02-18", "2027-02-17")


def test_cadeado_e_mudanca_de_horario():
    travado = {"id": "r", "company": "TX", "category_id": "cat-call", "source": "ir", "locked": True,
               "external_id": "TX:call:4Q26", "start_date": "2027-02-18", "is_visible": True, "title": "x"}
    assert ext.plan([_achado()], [travado], CATS, D(2026, 12, 1), False, {"TX"})[:2] == ([], [])
    velho = {**travado, "locked": False, "start_time": "09:00:00", "start_date": "2027-02-17",
             "title": "TX | 4Q26 Conference Call"}
    new, upd, *_ = ext.plan([_achado()], [velho], CATS, D(2026, 12, 1), False, {"TX"})
    assert new == [] and upd[0]["start_time"] == "10:00"


def test_sumiu_do_calendario_da_empresa_sai():
    some = {"id": "r", "company": "TX", "category_id": "cat-pub", "source": "ir", "is_visible": True,
            "external_id": "TX:event:2026-12-10", "start_date": "2026-12-10", "title": "TX | Investor Day",
            "description": "Investor Day\n\nSource: company IR calendar."}
    _n, _u, ret, _d = ext.plan([_achado()], [some], CATS, D(2026, 12, 1), False, {"TX"})
    assert some in ret
    # a fonte não respondeu nesta rodada → não tira nada
    _n, _u, ret, _d = ext.plan([], [some], CATS, D(2026, 12, 1), False, set())
    assert ret == []
