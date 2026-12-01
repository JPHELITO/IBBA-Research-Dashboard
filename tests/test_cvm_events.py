# -*- coding: utf-8 -*-
"""Testes do robô de eventos da CVM (update_cvm_events.py).

As fixtures são os TEXTOS REAIS (extraídos do PDF) de documentos públicos protocolados
na CVM: os calendários anuais de Vale, Gerdau, CSN, Klabin (2026) e Usiminas (2027), nos
dois layouts que a CVM gera, e os comunicados do Vale Day 2026, VBM Day, Irani Day 2026 e
do webinar de resultados 4T24 da Irani. Testar contra o documento de verdade é o que
garante que o robô aguenta a fonte como ela é.

Rodar:  python -m pytest tests/test_cvm_events.py -q
"""
import datetime as dt
import os
import sys

import pytest

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "..", "_shared"))
import update_cvm_events as cvm   # noqa: E402

FIX = os.path.join(BASE, "fixtures", "cvm")
D = dt.date
CATS = {"earn": "cat-earn", "call": "cat-call", "pub": "cat-pub"}


def txt(name):
    p = os.path.join(FIX, name)
    if not os.path.exists(p):
        pytest.skip(f"fixture ausente: {p}")
    with open(p, encoding="utf-8") as f:
        return f.read()


# ───────────────────────── calendário anual ─────────────────────────

def test_calendario_layout_na_mesma_linha_vale():
    c = cvm.parse_calendar(txt("cal_vale_2026.txt"))
    assert c["year"] == 2026 and c["fy"] == 2025
    assert c["dfp"] == D(2026, 2, 12)
    assert c["itr"] == {1: D(2026, 4, 28), 2: D(2026, 7, 30), 3: D(2026, 10, 29)}
    assert c["agm"] == D(2026, 4, 30)                     # realização, não o envio do edital
    assert c["calls"] == {"FY": D(2026, 2, 13), 1: D(2026, 4, 29),
                          2: D(2026, 7, 31), 3: D(2026, 10, 30)}


def test_calendario_layout_em_linhas_separadas_csn():
    c = cvm.parse_calendar(txt("cal_csn_2026.txt"))
    assert c["dfp"] == D(2026, 3, 11) and c["fy"] == 2025
    assert c["itr"][3] == D(2026, 11, 12)                 # "Alterações efetuadas" não entra
    assert c["agm"] == D(2026, 4, 24)
    assert c["calls"] == {} and c["meetings"] == []


def test_ignora_itr_traduzido_para_o_ingles_klabin():
    c = cvm.parse_calendar(txt("cal_klabin_2026.txt"))
    assert c["itr"] == {1: D(2026, 5, 6), 2: D(2026, 8, 5), 3: D(2026, 10, 28)}


def test_reuniao_publica_logo_apos_o_itr_vira_call_gerdau():
    items = cvm.calendar_items(cvm.parse_calendar(txt("cal_gerdau_2026.txt")))
    calls = {i["period"]: i["date"] for i in items if i["kind"] == "call"}
    assert calls == {"4Q25": D(2026, 2, 24), "1Q26": D(2026, 4, 28),
                     "2Q26": D(2026, 8, 5), "3Q26": D(2026, 10, 27)}   # = calls reais
    assert not [i for i in items if i["kind"] == "meet"]


def test_reuniao_longe_do_resultado_vira_evento_usiminas_2027():
    c = cvm.parse_calendar(txt("cal_usiminas_2027.txt"))
    assert c["year"] == 2027 and c["fy"] == 2026
    items = cvm.calendar_items(c)
    meet = [i for i in items if i["kind"] == "meet"]
    assert meet == [{"kind": "meet", "period": None, "date": D(2027, 11, 25),
                     "label": "Belo Horizonte"}]
    assert {"kind": "earn", "period": "4Q26", "date": D(2027, 2, 5),
            "label": "ITR/DFP"} in items                  # DFP de 2027 = resultado de 2026


def test_periodo():
    assert cvm.period_of(2026, "FY") == "4Q25"
    assert cvm.period_of(2026, 3) == "3Q26"


# ───────────────────────── comunicados ─────────────────────────

@pytest.mark.parametrize("arq, entrega, data, hora", [
    ("notice_vale_day_2026.txt", D(2026, 11, 24), D(2026, 12, 1), "12:00"),
    ("notice_vbm_day_2026.txt", D(2026, 3, 24), D(2026, 3, 31), "10:00"),
    # sem fuso escrito, empresa brasileira: "terá início às 9h"
    ("notice_irani_day_2026.txt", D(2026, 5, 21), D(2026, 5, 28), "09:00"),
    # "no dia 24 de fevereiro" sem ano; "às 12:00 horas"
    ("notice_irani_webinar_4t24.txt", D(2025, 2, 21), D(2025, 2, 24), "12:00"),
])
def test_data_e_hora_do_evento(arq, entrega, data, hora):
    ev = cvm.extract_event(txt(arq), entrega)
    assert ev and ev["date"] == data and ev["time"] == hora


def test_nao_pega_a_data_do_link_nem_a_do_cabecalho():
    # Vale Day: 24/11 (cabeçalho) e 30/11 ("a partir do dia 30 de novembro") NÃO são o evento
    ev = cvm.extract_event(txt("notice_vale_day_2026.txt"), D(2026, 11, 24))
    assert ev["date"] == D(2026, 12, 1)
    assert "December 1" in ev["sentence"]                 # frase em inglês tem preferência


def test_texto_sem_evento_nao_inventa():
    assert cvm.extract_event("Rio de Janeiro, 24 de novembro de 2026 – A companhia informa "
                             "a renúncia do diretor.", D(2026, 11, 24)) is None


def test_hora_de_nova_york_sozinha_nao_vale():
    t = "O evento será em 5 de dezembro de 2026, às 10h, horário de Nova York."
    assert cvm.extract_time(t) is None


@pytest.mark.parametrize("assunto, nome", [
    ("Vale informa sobre o Vale Day 2026", "Vale Day 2026"),
    ("Cancelamento Gerdau Investor Day", "Gerdau Investor Day"),
    ("Adiamento Klabin Day e atualização ocorrência Otacílio Costa", "Klabin Day"),
    ("Comunicado ao mercado informando sobre o Webinar de Resultados 4T24/2024",
     "Webinar de Resultados 4T24/2024"),
    ("Analyst &amp Investor Tour 2026", "Analyst & Investor Tour 2026"),
])
def test_nome_do_evento(assunto, nome):
    assert cvm.event_name(assunto) == nome


@pytest.mark.parametrize("assunto, evento", [
    ("Vale informa sobre o Vale Day 2026", True),
    ("Irani Day 2026", True),
    ("Comunicado ao mercado informando sobre o Webinar de Resultados 4T24/2024", True),
    # "Investidores" do cargo do diretor de RI NÃO é evento (falso positivo real, dez/2025)
    ("Renúncia ao cargo do Diretor Vice-Presidente de Finanças e Relações com Investidores",
     False),
    ("Vale apresenta pedido de registro do Programa de Panda Bonds na China", False),
])
def test_assunto_de_evento(assunto, evento):
    assert bool(cvm.EVENT_RX.search(assunto)) is evento


# ───────────────────────── regras de gravação ─────────────────────────

def _row(cod="4170", link="https://x/frm?numProtocolo=1593038&numSequencia=1", **kw):
    r = {"Codigo_CVM": cod, "Nome_Companhia": "VALE S.A.", "Data_Entrega": "2026-11-24",
         "Assunto": "Vale informa sobre o Vale Day 2026", "Link_Download": link,
         "Protocolo_Entrega": "004170IPE241120260171181833-51", "Versao": "1"}
    r.update(kw)
    return r


def test_protocolo_curto_do_link():
    assert cvm._prot(_row()) == "1593038"


def test_comunicado_vira_evento_publico_com_hora():
    kind, ev = cvm.plan_notice(_row(), txt("notice_vale_day_2026.txt"), [], CATS,
                               D(2026, 11, 25), hidden=True)
    assert kind == "new"
    assert ev["title"] == "VALE | Vale Day 2026" and ev["category_id"] == "cat-pub"
    assert ev["start_date"] == "2026-12-01" and ev["start_time"] == "12:00"
    assert ev["all_day"] is False and ev["is_visible"] is False
    assert ev["source"] == "cvm" and ev["external_id"] == "ipe:1593038"


def test_comunicado_ja_gravado_nao_repete():
    ex = [{"external_id": "ipe:1593038", "source": "cvm", "company": "VALE"}]
    assert cvm.plan_notice(_row(), "x", ex, CATS, D(2026, 11, 25), False)[0] == "skip"


def test_evento_seu_no_mesmo_dia_manda():
    ex = [{"company": "VALE", "start_date": "2026-12-01", "category_id": "cat-pub",
           "source": None, "title": "VALE | Vale Day"}]
    kind, _ = cvm.plan_notice(_row(), txt("notice_vale_day_2026.txt"), ex, CATS,
                              D(2026, 11, 25), False)
    assert kind == "skip"


def test_webinar_de_resultados_vira_conference_call():
    r = _row(cod="2429", Nome_Companhia="IRANI PAPEL E EMBALAGEM S.A.",
             Data_Entrega="2025-02-21",
             Assunto="Comunicado ao mercado informando sobre o Webinar de Resultados 4T24/2024")
    kind, ev = cvm.plan_notice(r, txt("notice_irani_webinar_4t24.txt"), [], CATS,
                               D(2025, 2, 22), False)
    assert kind == "new" and ev["category_id"] == "cat-call"
    assert ev["title"] == "RANI3 | 4Q24 Conference Call" and ev["start_time"] == "12:00"


def test_cancelamento_oculta_so_o_do_robo():
    r = _row(cod="3980", Nome_Companhia="GERDAU S.A.", Data_Entrega="2026-11-18",
             Assunto="Cancelamento Gerdau Investor Day")
    robo = {"id": "a", "company": "GGBR4.SA", "category_id": "cat-pub", "source": "cvm",
            "start_date": "2026-12-04", "is_visible": True,
            "title": "GGBR4 | Public meeting with analysts (Investor Day)"}
    outro = {"id": "b", "company": "GGBR4.SA", "category_id": "cat-pub", "source": "cvm",
             "start_date": "2026-12-20", "is_visible": True, "title": "GGBR4 | AGM"}
    kind, hits = cvm.plan_notice(r, None, [robo, outro], CATS, D(2026, 11, 19), False)
    assert kind == "cancel" and hits == [robo]


def _cal(nome, ticker, cod):
    return (ticker, cvm.parse_calendar(txt(nome)),
            {"Codigo_CVM": cod, "Data_Entrega": "2026-07-30", "Link_Download": "https://x"})


def test_call_do_calendario_e_respeita_a_sua():
    hoje = D(2026, 8, 1)
    sua = {"id": "m1", "company": "VALE", "category_id": "cat-call", "source": None,
           "title": "VALE | 3Q26 Conference Call", "start_date": "2026-10-30"}
    new, upd, retire, div = cvm.plan_calendar([_cal("cal_vale_2026.txt", "VALE", "4170")],
                                              [sua], CATS, hoje, hidden=False)
    titulos = {n["title"] for n in new}
    assert "VALE | 3Q26 Conference Call" not in titulos      # a sua manda
    assert "VALE | Annual Shareholders' Meeting (AGM)" not in titulos   # passado
    assert not [n for n in new if "Earnings Release" in n["title"]]     # Vale = robô da B3
    assert div == []


def test_divergencia_e_saida_da_copia_do_robo():
    hoje = D(2026, 8, 1)
    sua = {"id": "m1", "company": "VALE", "category_id": "cat-call", "source": None,
           "title": "VALE | 3Q26 Conference Call", "start_date": "2026-10-31"}
    dele = {"id": "r1", "company": "VALE", "category_id": "cat-call", "source": "cvm",
            "external_id": "cal:VALE:2026:call:3Q26", "start_date": "2026-10-30",
            "is_visible": True, "title": "VALE | 3Q26 Conference Call"}
    _n, _u, retire, div = cvm.plan_calendar([_cal("cal_vale_2026.txt", "VALE", "4170")],
                                            [sua, dele], CATS, hoje, False)
    assert div == [("VALE", "3Q26 call", "2026-10-31", "2026-10-30")]
    assert dele in retire


def test_cadeado_e_data_que_mudou():
    hoje = D(2026, 8, 1)
    travado = {"id": "r1", "company": "VALE", "category_id": "cat-pub", "source": "cvm",
               "external_id": "cal:VALE:2026:call:3Q26", "start_date": "2026-11-05",
               "is_visible": True, "locked": True, "title": "x"}
    velho = {"id": "r2", "company": "VALE", "category_id": "cat-pub", "source": "cvm",
             "external_id": "cal:VALE:2026:meet:2026-12-09", "start_date": "2026-12-09",
             "is_visible": True, "title": "VALE | Public meeting with analysts (SP)"}
    new, upd, retire, _d = cvm.plan_calendar([_cal("cal_vale_2026.txt", "VALE", "4170")],
                                             [travado, velho], CATS, hoje, False)
    assert not [n for n in new + upd if n["external_id"] == travado["external_id"]]
    assert velho in retire                 # sumiu do calendário mais novo → sai
    assert travado not in retire


def test_csn_ganha_earnings_release_porque_a_b3_nao_tem():
    new, *_ = cvm.plan_calendar([_cal("cal_csn_2026.txt", "CSNA3.SA", "4030")], [], CATS,
                                D(2026, 8, 1), False)
    assert [(n["title"], n["start_date"]) for n in new if "Earnings" in n["title"]] == \
        [("CSNA3 | 2Q26 Earnings Release (CVM)", "2026-08-12"),
         ("CSNA3 | 3Q26 Earnings Release (CVM)", "2026-11-12")]


# ───────────────────────── calendário MZ do site de RI ─────────────────────────
import json  # noqa: E402


def mzrows(nome):
    return json.loads(txt(nome))


def test_mz_irani_traz_data_e_hora():
    calls = cvm.mz_calls("RANI3.SA", mzrows("mz_irani.json"), D(2026, 7, 1))
    assert calls["2Q26"]["date"] == D(2026, 7, 31) and calls["2Q26"]["time"] == "12:00"
    assert calls["3Q26"]["date"] == D(2026, 10, 30) and calls["3Q26"]["time"] == "12:00"
    # conferência de banco (J. Safra, Itaú BBA) não é call de resultado
    assert all("Conference" not in v["desc"] and "Commodities" not in v["desc"] for v in calls.values())


def test_mz_gerdau_e_aura_so_data():
    g = cvm.mz_calls("GGBR4.SA", mzrows("mz_gerdau.json"), D(2026, 7, 1))
    assert (g["2Q26"]["date"], g["2Q26"]["time"]) == (D(2026, 8, 5), None)
    assert (g["3Q26"]["date"], g["3Q26"]["time"]) == (D(2026, 10, 27), None)
    a = cvm.mz_calls("AUGO", mzrows("mz_aura.json"), D(2026, 7, 1))     # "Q3 2026/9M 2026 Conference Call"
    assert a["3Q26"]["date"] == D(2026, 11, 6) and "2Q26" in a


def test_mz_trimestre():
    assert cvm.mz_period("Teleconferência de Resultados 3T26", D(2026, 10, 29)) == "3Q26"
    assert cvm.mz_period("Q4 2025/2025 Earnings Call", D(2026, 2, 27)) == "4Q25"
    assert cvm.mz_period("Webinar de Apresentação dos Resultados do 2025", D(2026, 2, 23)) == "4Q25"


def test_mz_manda_na_data_e_hora_da_call_do_calendario_cvm():
    mz = {"VALE": {"3Q26": {"date": D(2026, 10, 30), "time": "11:00", "desc": "x", "link": "l"}}}
    new, *_ = cvm.plan_calendar([_cal("cal_vale_2026.txt", "VALE", "4170")], [], CATS,
                                D(2026, 8, 1), False, mz)
    call = [n for n in new if n["title"] == "VALE | 3Q26 Conference Call"][0]
    assert call["start_time"] == "11:00" and call["all_day"] is False
    assert call["external_id"] == "cal:VALE:2026:call:3Q26"          # mesma chave: não duplica


def test_call_so_no_mz_entra_e_a_sua_continua_mandando():
    mz = {"AUGO": {"4Q26": {"date": D(2027, 2, 26), "time": None, "desc": "x", "link": "l"}}}
    new, *_ = cvm.plan_calendar([], [], CATS, D(2026, 12, 1), False, mz)
    assert [(n["title"], n["start_date"], n["external_id"]) for n in new] == \
        [("AUGO | 4Q26 Conference Call", "2027-02-26", "cal:AUGO:2027:call:4Q26")]
    sua = {"id": "m", "company": "AUGO", "category_id": "cat-call", "source": None,
           "title": "AUGO | 4Q26 Conference Call", "start_date": "2027-02-26"}
    assert cvm.plan_calendar([], [sua], CATS, D(2026, 12, 1), False, mz)[0] == []


# ───────────────────────── hora da call no RELEASE (3T26 reais) ─────────────────────────
# Esperado = o que o usuário cadastrou à mão (e o que o release diz).

@pytest.mark.parametrize("tk, entrega, data, hora", [
    ("GGBR4", D(2026, 10, 26), D(2026, 10, 27), "12:00"),   # "27 de outubro (terça-feira) 12:00 BRT"
    ("KLBN11", D(2026, 10, 28), D(2026, 10, 29), "11:00"),  # "29/10/2026 (5a feira) 11h00 (Brasília)"
    ("VALE3", D(2026, 10, 29), D(2026, 10, 30), "11:00"),   # NY 10:00 vem antes; vale a de Brasília
    ("RANI3", D(2026, 10, 30), D(2026, 10, 30), "12:00"),
    ("SUZB3", D(2026, 11, 5), D(2026, 11, 6), "10:00"),     # "November 6th, 2026"
    ("AURA33", D(2026, 11, 5), D(2026, 11, 6), "11:00"),    # "11h (Brasília)"
    ("CSNA3", D(2026, 11, 13), D(2026, 11, 13), "11:30"),   # data ANTES da palavra "Webinar"
    ("CMIN3", D(2026, 11, 13), D(2026, 11, 13), "10:00"),
])
def test_hora_da_call_no_release(tk, entrega, data, hora):
    t = json.loads(txt("releases_3t26.json"))[tk]
    assert cvm.call_from_release(t, entrega) == (data, hora)


def test_release_sem_hora_nao_chuta_usiminas():
    t = json.loads(txt("releases_3t26.json"))["USIM5"]
    assert cvm.call_from_release(t, D(2026, 10, 30)) is None


def test_trimestre_do_release():
    assert cvm.release_period("Resultados 3T26 …", D(2026, 10, 26)) == "3Q26"
    assert cvm.release_period("sem código", D(2027, 2, 12)) == "4Q26"     # pela data de entrega
    assert cvm.release_period("sem código", D(2026, 8, 4)) == "2Q26"


def test_release_completa_a_hora_e_nao_perde_depois():
    rel = {"GGBR4.SA": {"4Q26": {"date": D(2027, 2, 24), "time": "12:00", "from": "release",
                                 "desc": "release of 23/02/2027", "link": "l"}}}
    dele = {"id": "r", "company": "GGBR4.SA", "category_id": "cat-call", "source": "cvm",
            "external_id": "cal:GGBR4.SA:2027:call:4Q26", "start_date": "2027-02-24",
            "start_time": None, "is_visible": True, "title": "GGBR4 | 4Q26 Conference Call"}
    new, upd, *_ = cvm.plan_calendar([], [dele], CATS, D(2027, 2, 23), False, rel)
    assert new == [] and upd[0]["start_time"] == "12:00" and upd[0]["all_day"] is False
    # rodada seguinte, só com o MZ (sem hora) para a mesma data: a hora do release fica
    com_hora = {**dele, "start_time": "12:00:00", "description": "x release"}
    mz = {"GGBR4.SA": {"4Q26": {"date": D(2027, 2, 24), "time": None, "desc": "y", "link": "l"}}}
    new, upd, *_ = cvm.plan_calendar([], [com_hora], CATS, D(2027, 2, 23), False, mz)
    assert new == [] and upd == []


def test_a_sua_sem_hora_recebe_aviso_e_nao_e_mexida():
    rel = {"VALE": {"3Q26": {"date": D(2026, 10, 30), "time": "11:00", "from": "release",
                             "desc": "r", "link": "l"}}}
    sua = {"id": "m", "company": "VALE", "category_id": "cat-call", "source": None,
           "title": "VALE | 3Q26 Conference Call", "start_date": "2026-10-30", "start_time": None}
    new, upd, _r, div = cvm.plan_calendar([], [sua], CATS, D(2026, 10, 29), False, rel)
    assert new == [] and upd == []
    assert div == [("VALE", "3Q26 call (horário)", "2026-10-30 sem hora", "2026-10-30 11:00")]


# ───────────────────────── Usiminas: convite + página do Zoom ─────────────────────────

def test_hora_na_pagina_do_zoom_usiminas_3t26():
    z = txt("zoom_usim_3t26.html")
    assert cvm.zoom_schedule(z) == dt.datetime(2026, 10, 30, 12, 0)     # = cadastro manual (12h)
    assert cvm.zoom_schedule("<html>This webinar has ended</html>") is None


def test_convite_traz_data_e_o_link_do_zoom():
    p = os.path.join(FIX, "usim_convite_1t26.pdf")
    if not os.path.exists(p):
        pytest.skip("fixture ausente")
    pdf = open(p, "rb").read()
    import io as _io
    import pypdf
    text = " ".join((pg.extract_text() or "") for pg in pypdf.PdfReader(_io.BytesIO(pdf)).pages)
    links = cvm.pdf_links(pdf)
    assert any("zoom.us/webinar/register" in u for u in links)
    zoom_ok = lambda u: 'scheduleTime: ["Apr 24, 2026 10:00 AM"]'                 # noqa: E731
    assert cvm.invite_call(text, links, D(2026, 4, 1), zoom_ok)[:2] == (D(2026, 4, 24), "10:00")
    # Zoom de outra data (link reaproveitado) → fica só a data do convite, sem hora
    zoom_outro = lambda u: 'scheduleTime: ["Jan 10, 2026 10:00 AM"]'              # noqa: E731
    assert cvm.invite_call(text, links, D(2026, 4, 1), zoom_outro)[:2] == (D(2026, 4, 24), None)


@pytest.mark.parametrize("titulo, per", [
    ("Convite para live de Resultados 3T25", ("3", "25")),
    ("Convite para live de Resultados 1T26", ("1", "26")),
])
def test_titulo_do_convite(titulo, per):
    assert cvm._INVITE_TITLE.search(titulo).groups() == per
