#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""update_cvm_events.py — documentos das empresas na CVM → Executive Calendar.

POR QUE EXISTE (01/12/2026): o Vale Day caiu no dia sem estar no calendário. O robô da
B3 (update_b3_calendar.py) só enxerga a data de ENTREGA do ITR/DFP — investor days,
reuniões com analistas e assembleias não estão na planilha da B3. Estão na CVM.

FONTE: a base aberta da CVM com TODOS os documentos "eventuais" das companhias
  https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_AAAA.zip
  (um CSV por ano, todas as empresas; chega com ~1 dia útil de atraso). Cada linha
  tem categoria, assunto e o link do PDF no sistema da CVM. Sem login, sem chave.

DUAS COISAS SÃO LIDAS
  1. "Calendário de Eventos Corporativos" — cada empresa manda 1×/ano (e reenvia quando
     muda algo). Dele saem:
       • a data da APRESENTAÇÃO DE RESULTADOS (= dia da call) → categoria Conference Call;
       • a "Lista de Reuniões Públicas com Analistas" (a Gerdau põe lá as calls; a
         Usiminas, a reunião anual em BH) → call, se cair 0–4 dias depois de um ITR/DFP,
         senão evento público da empresa;
       • a data da ASSEMBLEIA GERAL ORDINÁRIA → evento público da empresa;
       • as datas de ITR/DFP SÓ da CSN — é a única nossa que a planilha da B3 não cobre
         (segmento tradicional). As outras o robô da B3 já faz; repetir aqui duplicaria.
     O PDF vem em dois layouts (rótulo e data na mesma linha, ou em linhas separadas);
     o leitor anda pelo texto e associa cada data ao rótulo que veio antes — serve aos dois.
  2. "Comunicado ao Mercado" / "Fato Relevante" cujo ASSUNTO fala de evento (Day,
     investor, analistas, APIMEC, tour, webcast...). Abre o PDF e procura a data e a
     hora do evento. Ex. real: "Vale informa sobre o Vale Day 2026", protocolado em
     24/11, dizia "1º de dezembro de 2026 ... a partir das 12h00, horário de Brasília".
     Cancelamento/adiamento (ex.: "Cancelamento Gerdau Investor Day", 18/11/2026) não
     cria nada: oculta o evento do robô, se houver, e avisa por e-mail.

REGRAS (as mesmas do robô da B3)
  • NUNCA mexe em evento cadastrado à mão. Se você já tem a call (empresa+trimestre), o
    robô não cria a dele — e se a dele já existia, ela sai (a sua manda).
  • Cadeado fechado (`locked`) = o evento é seu; o robô não encosta.
  • Se não tiver certeza da data no comunicado, NÃO inventa: manda e-mail com o link.
  • Só futuro. Passado nunca é mexido.
  • Não usa IA nenhuma (as IAs grátis da produção são só para os takes).

Modos:
  python _shared/update_cvm_events.py --dry-run          # mostra o que faria
  python _shared/update_cvm_events.py --update           # grava no Supabase
  ... --hidden   cria os eventos novos OCULTOS (só admin vê) — ou CVM_HIDDEN=true
  ... --force    reprocessa mesmo sem documento novo
  ... --today AAAA-MM-DD   finge que hoje é outro dia (teste)

Env: SUPABASE_URL, SUPABASE_SERVICE_KEY (obrigatórios p/ gravar), SMTP_USER, SMTP_PASS.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import io
import json
import os
import re
import sys
import unicodedata
import zipfile

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import notify
except Exception:                                   # e-mail é acessório, nunca fatal
    notify = None

IPE_URL = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{year}.zip"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
      "Accept-Language": "pt-BR,pt;q=0.9"}

SOURCE_KEY = "cvm_events"           # chave em update_log / notify.once
SOURCE_TAG = "cvm"                  # valor da coluna `source`
SUPA = os.environ.get("SUPABASE_URL", "").rstrip("/")
SERVICE = os.environ.get("SUPABASE_SERVICE_KEY", "")
LOG = "  [CVM]"

# CÓDIGO CVM → ticker EXATO como já está no calendário (mesma convenção dos eventos
# cadastrados à mão; a Vale é 'VALE', sem sufixo — ver update_b3_calendar.py).
CVM_TO_TICKER = {
    "4170":  "VALE",        # VALE S.A.
    "4030":  "CSNA3.SA",    # CIA SIDERURGICA NACIONAL
    "25585": "CMIN3.SA",    # CSN MINERAÇÃO S.A.
    "3980":  "GGBR4.SA",    # GERDAU S.A.
    "14320": "USIM5.SA",    # USIMINAS
    "13986": "SUZB3.SA",    # SUZANO S.A.
    "12653": "KLBN11.SA",   # KLABIN S.A.
    "2429":  "RANI3.SA",    # IRANI PAPEL E EMBALAGEM
    "80187": "AUGO",        # AURA MINERALS INC (BDR; manda comunicados à CVM)
}
# Empresas cujos ITR/DFP este robô cria como "Earnings Release". Só as que a B3 NÃO
# traz — as demais já vêm do update_b3_calendar.py e duplicariam.
EARNINGS_FROM_CVM = {"CSNA3.SA"}

# Assunto de comunicado que fala de EVENTO.
EVENT_RX = re.compile(
    r"\bday\b|investor day|investor tour|dia do investidor|"
    r"encontros? (anual )?com (investidores|analistas|o mercado)|"
    r"reuni[aã]o (anual |p[uú]blica )?com (investidores|analistas|o mercado|participantes)|"
    r"reuni[aã]o p[uú]blica|apimec|\btour\b|webinar|webcast|teleconfer|"
    r"confer[eê]ncia (de|com)|\bevento\b", re.I)
# ("investidor" sozinho NÃO: casa "Diretor de Relações com Investidores" — a renúncia do
#  diretor de RI da Usiminas em 18/12/2025 entrava como evento.)
# ...e o que indica que o evento caiu ou mudou de data.
CANCEL_RX = re.compile(r"cancel|adiament|adiad|antecip|postpon|reagend|remarca|nova data|"
                       r"altera[cç][aã]o d[ae] data", re.I)
# Assuntos que NÃO são aviso prévio de evento (apresentação já feita etc.).
SKIP_SUBJECT_RX = re.compile(r"disponibiliza|calend[aá]rio de eventos|apresenta[cç][aã]o (de resultados|institucional)|"
                             r"resultados? d[oe] \d|release de resul", re.I)

NOTICE_LOOKBACK_DAYS = 60           # comunicados mais velhos que isso não interessam


# ═══════════════════════ utilidades ══════════════════════════════════════════

def _fold(s: str) -> str:
    """Minúsculo e sem acento (para comparar rótulos)."""
    s = unicodedata.normalize("NFKD", str(s or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _clean(s: str) -> str:
    s = html.unescape(str(s or "")).replace("&amp", "&")
    return re.sub(r"\s+", " ", s).strip()


def short(ticker: str) -> str:
    return ticker.split(".")[0]


# ═══════════════════════ 1. a base da CVM ════════════════════════════════════

def download_ipe(year: int) -> bytes | None:
    try:
        r = requests.get(IPE_URL.format(year=year), headers=UA, timeout=180)
        if r.status_code == 404:
            return None                              # arquivo do ano ainda não existe
        r.raise_for_status()
        return r.content
    except Exception as e:
        print(f"{LOG} falha ao baixar a base {year} ({e}).")
        return None


def read_ipe(zip_bytes: bytes) -> list[dict]:
    """CSV da CVM (latin-1, ';') → lista de dicts, só das nossas empresas."""
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
    rows = csv.DictReader(io.TextIOWrapper(z.open(name), encoding="latin-1"), delimiter=";")
    return [r for r in rows if (r.get("Codigo_CVM") or "").strip() in CVM_TO_TICKER]


def _prot(r: dict) -> str:
    """Número do protocolo do documento (o `numProtocolo` do link da CVM — curto e
    estável entre versões). O campo Protocolo_Entrega do CSV é um código longo
    ('004170IPE241120260171181833-51'); só serve de reserva."""
    m = re.search(r"numProtocolo=(\d+)", r.get("Link_Download") or "")
    return m.group(1) if m else (r.get("Protocolo_Entrega") or "").strip()


def _ver(r: dict) -> int:
    try:
        return int(r.get("Versao") or 0)
    except ValueError:
        return 0


def latest_calendars(rows: list[dict], min_year: int,
                     today: dt.date | None = None) -> list[dict]:
    """Versão mais recente do Calendário de Eventos Corporativos por (empresa, ano)."""
    best: dict = {}
    for r in rows:
        if today and (r.get("Data_Entrega") or "")[:10] > today.isoformat():
            continue                                 # (simulação com --today)
        if not _fold(r.get("Categoria")).startswith("calendario de eventos"):
            continue
        year = int((r.get("Data_Referencia") or "0")[:4] or 0)
        if year < min_year:
            continue
        k = (r["Codigo_CVM"].strip(), year)
        key = (r.get("Data_Entrega") or "", _ver(r), r.get("Protocolo_Entrega") or "")
        if k not in best or key > best[k][0]:
            best[k] = (key, r)
    return [v[1] for v in best.values()]


def event_notices(rows: list[dict], today: dt.date) -> list[dict]:
    """Comunicados/fatos relevantes recentes cujo assunto fala de evento."""
    since = (today - dt.timedelta(days=NOTICE_LOOKBACK_DAYS)).isoformat()
    best: dict = {}
    for r in rows:
        cat = _fold(r.get("Categoria"))
        if not (cat.startswith("comunicado ao mercado") or cat.startswith("fato relevante")):
            continue
        if _fold(r.get("Tipo")).startswith("apresenta"):       # slides do próprio dia
            continue
        if not (since <= (r.get("Data_Entrega") or "")[:10] <= today.isoformat()):
            continue
        assunto = _clean(r.get("Assunto"))
        if not EVENT_RX.search(assunto) or SKIP_SUBJECT_RX.search(assunto):
            continue
        p = _prot(r)
        if p not in best or _ver(r) > _ver(best[p]):
            best[p] = r
    return sorted(best.values(), key=lambda r: r.get("Data_Entrega") or "")


def pdf_text(url: str) -> str | None:
    """Texto do PDF do sistema da CVM. None em falha — nunca levanta."""
    try:
        import pypdf
        r = requests.get(url, headers=UA, timeout=90)
        r.raise_for_status()
        if not r.content.startswith(b"%PDF"):
            print(f"{LOG} documento não é PDF: {url}")
            return None
        return "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(io.BytesIO(r.content)).pages)
    except Exception as e:
        print(f"{LOG} falha ao ler o PDF ({e}): {url}")
        return None


# ═══════════════════════ 2. ler o calendário anual ═══════════════════════════

_DMY = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


def _dmy(m) -> dt.date | None:
    try:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def parse_calendar(text: str) -> dict:
    """Texto do PDF → {'year', 'itr': {1: d,...}, 'dfp': d, 'fy': 2025, 'agm': d,
                       'calls': {'FY'|1|2|3: d}, 'meetings': [(rótulo, d), ...]}

    Anda pelas datas em ordem; o texto entre a data anterior e a atual é o RÓTULO
    dela. Isso cobre os dois layouts que a CVM gera ("rótulo 12/02/2026" na mesma
    linha, ou rótulo numa linha e data na seguinte).
    """
    out = {"year": None, "itr": {}, "dfp": None, "fy": None, "agm": None,
           "calls": {}, "meetings": []}
    m = re.search(r"Data de refer[eê]ncia:\s*(\d{4})", text)
    if m:
        out["year"] = int(m.group(1))
    cut = re.search(r"Altera[cç][oõ]es efetuadas", text)
    body = text[:cut.start()] if cut else text

    section, prev_end = None, 0
    for m in _DMY.finditer(body):
        label_raw = body[prev_end:m.start()]
        prev_end = m.end()
        label = _fold(label_raw)
        d = _dmy(m)
        if not d:
            continue
        # cabeçalhos de seção (a ordem importa: "traduzidas" antes de "trimestrais")
        if "demonstracoes financeiras anuais" in label or "– dfp" in label or "- dfp" in label:
            section = "dfp"
        elif "formulario de referencia" in label:
            section = "fr"
        elif "codigo brasileiro de governanca" in label:
            section = "cbgc"
        elif "traduzidas" in label:
            section = "itr_en"
        elif "informacoes trimestrais" in label:
            section = "itr"
        elif "assembleia geral ordinaria" in label:
            section = "ago"
        elif "assembleia geral extraordinaria" in label:
            section = "age"
        elif "apresentacao publica" in label:
            section = "call"
        elif "reunioes publicas com analistas" in label or "reuniao publica com analistas" in label:
            section = "meet"

        q = re.search(r"([1-4])\s*[ºo°]?\s*trimestre", label)
        if section == "dfp":
            if re.search(r"findo em\s*$", label.strip()) or (d.month == 12 and d.day == 31
                                                                and out["fy"] is None):
                out["fy"] = d.year                   # 31/12/AAAA = exercício, não entrega
            elif out["dfp"] is None:
                out["dfp"] = d
        elif section == "itr" and q:
            out["itr"].setdefault(int(q.group(1)), d)
        elif section == "ago" and "realizacao" in label:
            out["agm"] = d
        elif section == "call":
            if q:
                out["calls"].setdefault(int(q.group(1)), d)
            elif "exercicio social" in label:
                out["calls"].setdefault("FY", d)
        elif section == "meet":
            name = _clean(re.sub(r"(?i)lista de reuni[oõ]es p[uú]blicas com analistas", "",
                                 label_raw)) or "Public meeting with analysts"
            out["meetings"].append((name, d))
    return out


def period_of(year: int, q) -> str:
    """('FY' ou 1–3) + ano do calendário → rótulo do trimestre ('4Q25', '3Q26')."""
    if q == "FY":
        return f"4Q{str(year - 1)[2:]}"
    return f"{q}Q{str(year)[2:]}"


def calendar_items(cal: dict) -> list[dict]:
    """Calendário lido → itens normalizados {kind, period|None, date, label}.

    kind: 'call' | 'earn' | 'agm' | 'meet'. As reuniões da lista que caem 0–4 dias
    depois de um ITR/DFP (ou se chamam "resultados"/"teleconferência") viram call.
    """
    y = cal.get("year")
    if not y:
        return []
    items, call_periods = [], set()
    releases = [(period_of(y, q), d) for q, d in cal["itr"].items()]
    if cal.get("dfp"):
        releases.append((period_of(y, "FY"), cal["dfp"]))

    for q, d in cal["calls"].items():
        p = period_of(y, q)
        call_periods.add(p)
        items.append({"kind": "call", "period": p, "date": d, "label": "results presentation"})

    for name, d in cal["meetings"]:
        near = [p for p, r in releases if 0 <= (d - r).days <= 4]
        if near:            # 0–4 dias depois de um ITR/DFP = a call daquele trimestre
            p = near[0]
            if p not in call_periods:
                call_periods.add(p)
                items.append({"kind": "call", "period": p, "date": d, "label": name})
            continue
        items.append({"kind": "meet", "period": None, "date": d, "label": name})

    for p, d in releases:
        items.append({"kind": "earn", "period": p, "date": d, "label": "ITR/DFP"})
    if cal.get("agm"):
        items.append({"kind": "agm", "period": None, "date": cal["agm"], "label": "AGM"})
    return items


# ═══════════════════════ 3. ler o comunicado ═════════════════════════════════

_MES_PT = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
           "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11,
           "dezembro": 12}
_MES_EN = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
           "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
           "december": 12}
_PT = "|".join(["janeiro", "fevereiro", "mar[cç]o", "abril", "maio", "junho", "julho",
                "agosto", "setembro", "outubro", "novembro", "dezembro"])
_EN = "|".join(m.capitalize() for m in _MES_EN)

_RX_PT = re.compile(rf"\b(\d{{1,2}})\s*(?:º|°|o)?\s+de\s+({_PT})(?:\s+de\s+(\d{{4}}))?", re.I)
_MES_ES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
           "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11,
           "diciembre": 12}
# espanhol (Grupo México, CMPC, Copec): "22 de octubre del 2026"
_RX_ES = re.compile(r"\b(\d{1,2})\s+de\s+(" + "|".join(_MES_ES) + r")(?:\s+(?:de|del)\s+(\d{4}))?\b", re.I)
_RX_EN1 = re.compile(rf"\b({_EN})\s+(\d{{1,2}})(?:\s*(?:st|nd|rd|th))?\b(?:\s*,?\s*(\d{{4}}))?")
_RX_EN2 = re.compile(rf"\b(\d{{1,2}})(?:\s*(?:st|nd|rd|th))?\s+(?:of\s+)?({_EN})(?:,?\s+(\d{{4}}))?")

# perto da data → é a data DO EVENTO
_POS = re.compile(r"realiza|promover|promove|ocorrer|acontecer|reuni[aã]o|encontro|evento|"
                  r"webinar|teleconfer|transmiss|"
                  r"will be held|will hold|will host|to be held|take place|held on|hosts?\b|"
                  r"\bday\b|\btour\b|confer[eê]ncia|webcast|apimec|investor", re.I)
# logo antes da data → é OUTRA data (quando o link sai, prazo, data do documento)
_NEG = re.compile(r"a partir d|as of|starting|dispon[ií]ve|available|divulga|publica|"
                  r"released|prazo|\baté\b|\buntil\b|\bby\b|inscri|regist", re.I)
_JUST_BEFORE = re.compile(r"(?:\bno dia|\bo dia|\bem|\bon)\s*$", re.I)
_LETTERHEAD = re.compile(r"(rio de janeiro|s[aã]o paulo|belo horizonte|porto alegre|"
                         r"toronto|curitiba|florian[oó]polis),?\s*$", re.I)


def find_dates(text: str, ref_year: int) -> list[tuple[dt.date, int, int]]:
    """Todas as datas por extenso (PT/EN) e dd/mm/aaaa → [(data, início, fim)]."""
    found = []

    def add(y, mo, d, s, e):
        try:
            found.append((dt.date(int(y) if y else ref_year, mo, int(d)), s, e))
        except ValueError:
            pass

    for m in _RX_PT.finditer(text):
        add(m.group(3), _MES_PT[_fold(m.group(2))], m.group(1), m.start(), m.end())
    for m in _RX_ES.finditer(text):
        add(m.group(3), _MES_ES[m.group(2).lower()], m.group(1), m.start(), m.end())
    for m in _RX_EN1.finditer(text):
        add(m.group(3), _MES_EN[m.group(1).lower()], m.group(2), m.start(), m.end())
    for m in _RX_EN2.finditer(text):
        add(m.group(3), _MES_EN[m.group(2).lower()], m.group(1), m.start(), m.end())
    for m in _DMY.finditer(text):
        d = _dmy(m)
        if d:
            found.append((d, m.start(), m.end()))
    # sem ano escrito e antes do documento → é do ano seguinte (dez → jan)
    return found


def _sentence(text: str, s: int, e: int) -> str:
    a = max(text.rfind(". ", 0, s), text.rfind("\n\n", 0, s))
    b = text.find(". ", e)
    frag = text[a + 1 if a >= 0 else 0: (b + 1) if b >= 0 else len(text)]
    return _clean(frag)[:400]


def extract_event(text: str, filed: dt.date) -> dict | None:
    """Data/hora do evento num comunicado → {date, time, sentence, score} ou None.

    Pontua cada data pelo que está em volta: verbo/palavra de evento perto soma;
    "a partir do dia", "disponível em", "até" logo antes subtrai; a data do próprio
    documento (cabeçalho "Rio de Janeiro, 24 de novembro") e datas passadas saem.
    O texto vem em PT e EN — a mesma data nas duas versões reforça a escolha.
    """
    scores: dict = {}
    where: dict = {}
    for d, s, e in find_dates(text, filed.year):
        if d < filed and (d.month < filed.month) and "de 2" not in text[s:e]:
            d = d.replace(year=d.year + 1)           # "5 de janeiro" num comunicado de dez
        if d <= filed or d > filed + dt.timedelta(days=400):
            continue
        before = text[max(0, s - 160):s]
        if _LETTERHEAD.search(text[max(0, s - 40):s]):
            continue
        sc = 0.0
        if _POS.search(before):
            sc += 2
        if _POS.search(text[e:e + 80]):
            sc += 1
        if _NEG.search(text[max(0, s - 45):s]):
            sc -= 4
        elif _JUST_BEFORE.search(text[max(0, s - 14):s]):
            sc += 1                                  # "no dia 24 de fevereiro", "on December 1"
        scores[d] = scores.get(d, 0) + sc + 0.5
        # guarda a frase — a em inglês tem preferência (a dashboard é em inglês)
        frase = _sentence(text, s, e)
        en = bool(_RX_EN1.search(text[s:e]) or _RX_EN2.search(text[s:e]))
        if d not in where or (en and sc > 0 and not where[d][1]):
            where[d] = (frase, en, s, e)
    if not scores:
        return None
    best = max(scores, key=lambda d: (scores[d], -d.toordinal()))
    if scores[best] < 2:
        return None
    frase, _en, s, e = where[best]
    return {"date": best, "time": extract_time(text), "sentence": frase,
            "score": scores[best]}


_RX_H = re.compile(r"\b(\d{1,2})\s*h\s*(\d{2})?\b(?!\s*\d)", re.I)
_RX_COLON = re.compile(r"\b(\d{1,2}):(\d{2})\s*(a\.?\s?m\.?|p\.?\s?m\.?)?", re.I)
_BRT = re.compile(r"bras[ií]lia|\bbrt\b|\bbrst\b", re.I)


def extract_time(text: str) -> str | None:
    """Primeira hora seguida (até ~45 caracteres) de 'Brasília'/'BRT'. 'HH:MM' ou None."""
    cands = []
    for m in _RX_H.finditer(text):
        cands.append((m.start(), int(m.group(1)), int(m.group(2) or 0), None, m.end()))
    for m in _RX_COLON.finditer(text):
        cands.append((m.start(), int(m.group(1)), int(m.group(2)), m.group(3), m.end()))
    for _s, hh, mm, ampm, e in sorted(cands):
        if not _BRT.search(text[e:e + 45]):
            continue
        if ampm and ampm.lower().startswith("p") and hh < 12:
            hh += 12
        if ampm and ampm.lower().startswith("a") and hh == 12:
            hh = 0
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    # Sem fuso escrito: comunicado de empresa brasileira em PT ("terá início às 9h",
    # Irani Day 2026) — só se o texto não citar NENHUM outro fuso (senão a hora pode ser
    # a de Nova York/Londres).
    if _OTHER_TZ.search(text):
        return None
    for s0, hh, mm, ampm, e in sorted(cands):
        if _START.search(text[max(0, s0 - 30):s0]) and 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    return None


_OTHER_TZ = re.compile(r"(?i:nova york|nova iorque|new york|londres|london|toronto|eastern time)"
                       r"|\b(?:ET|EST|EDT|GMT|BST|UTC)\b")
_START = re.compile(r"(?:in[ií]cio|come[cç]a|come[cç]ar[aá]|a partir d)\w*\s+(?:previsto\s+)?"
                    r"(?:[àa]s?|das?)\s*$|\b[àa]s\s*$", re.I)


_LEAD = re.compile(r"^(?:cancelamento|adiamento|reagendamento|altera[cç][aã]o(?: da data)?)"
                   r"(?:\s+d[oa]s?)?\s+", re.I)
_DAY_NAME = re.compile(r"((?:[A-Z][\w&.\-]*\s+)*(?:[A-Z][\w&.\-]*\s+)?Day(?:\s+\d{4})?)")


def event_name(assunto: str) -> str:
    """Assunto do comunicado → nome curto do evento ('Vale Day 2026')."""
    a = _LEAD.sub("", _clean(assunto))
    m = _DAY_NAME.search(a)
    if m and len(m.group(1).split()) <= 6:
        return m.group(1).strip()
    a = re.sub(r"(?i)^\s*(?:[\w.]+\s+)?(?:informa|comunica|anuncia|convida|divulga)\s+"
               r"(?:sobre\s+)?(?:(?:o|a|os|as)\s+)?", "", a)
    a = re.sub(r"(?i)^comunicado ao mercado\s*[-–:|]?\s*", "", a)
    a = re.sub(r"(?i)^(?:informando|informa|referente [àa]?)\s*(?:sobre|a respeito d[aoe])?\s*"
               r"(?:(?:o|a|os|as)\s+)?", "", a)
    return (a[:1].upper() + a[1:])[:80] if a else "Corporate event"


# ═══════════════════════ 3b. calendário MZ do site de RI ════════════════════════
# A MZ hospeda o RI de várias das nossas; o calendário de eventos de cada site lê
# api.mziq.com/mzevents/events/calendar/<id>/pt-br (público, JSON). O id está no HTML da página
# "Calendário de eventos" (fmId / COMPANIES[0].id). Medido em 01/12/2026:
#   • Gerdau, Klabin, Aura: DATA de todas as calls, SEM hora;
#   • Irani: data E hora (event_starttime "12:00") do webinar de resultados;
#   • Usiminas: só divulgação de resultados e a reunião pública (sem call no calendário);
#   • CSN parou em 2022 e CSN Mineração tem 3 eventos → fora; Vale e Suzano não usam MZ.
# A hora vem do campo event_starttime ou escrita na descrição ("11h00", "10:00"); o site é
# brasileiro, então a hora é a de Brasília.
MZ_IDS = {
    "GGBR4.SA": "21e1d193-5cab-456d-8bb8-f00a49a43c1c",   # ri.gerdau.com
    "KLBN11.SA": "1c41fa99-efe7-4e72-81dd-5b571f5aa376",  # ri.klabin.com.br
    "USIM5.SA": "5dcf459c-823d-4c02-ac4b-a2aa54a63486",   # ri.usiminas.com
    "RANI3.SA": "516eff19-62b9-464f-af20-6d866d6fefd5",   # ri.irani.com.br
    "AUGO": "7e088be0-b725-4cba-ab5e-4969a4ac92af",       # auraminerals.com/investidores
}
MZ_PAGE = {"GGBR4.SA": "https://ri.gerdau.com/servicos-de-ri/calendario-de-eventos/",
           "KLBN11.SA": "https://ri.klabin.com.br/para-o-investidor/calendario-ri/",
           "USIM5.SA": "https://ri.usiminas.com/servicos-de-ri/agenda-de-ri/",
           "RANI3.SA": "https://ri.irani.com.br/servicos-aos-investidores/calendario-de-eventos/",
           "AUGO": "https://www.auraminerals.com/investidores/eventos/"}
_MZ_CALL = re.compile(r"confer[eê]ncia|webinar|webcast|conference call|earnings call|"
                      r"\bcall\b|teleconfer|videoconfer", re.I)
_MZ_NOT_CALL = re.compile(r"investment conference|confer[eê]ncia de commodities|\bitaú\b|"
                          r"\bsafra\b|\bbtg\b|\bbofa\b|\bjp ?morgan\b|\bmorgan stanley\b|"
                          r"\bgoldman\b|\bubs\b|\bbradesco\b|\bsantander\b|\bxp\b", re.I)


def mz_period(desc: str, d: dt.date) -> str | None:
    """'3T26' / '3Q26' / 'Q3 2026' / 'Resultados do 2025' (= 4Q25) → '3Q26'."""
    m = re.search(r"\b([1-4])\s*[TQ]\s*(\d{2})\b", desc)
    if m:
        return f"{m.group(1)}Q{m.group(2)}"
    m = re.search(r"\bQ([1-4])\s*(\d{4})\b", desc)
    if m:
        return f"{m.group(1)}Q{m.group(2)[2:]}"
    m = re.search(r"\b(?:do|of|full[ -]year|ano(?: de)?)\s+(\d{4})\b", desc, re.I)
    if m and d.year == int(m.group(1)) + 1 and d.month <= 4:
        return f"4Q{m.group(1)[2:]}"
    return None


def mz_calls(ticker: str, rows: list, today: dt.date) -> dict:
    """Linhas do calendário MZ → {'3Q26': {date, time, desc, link}} (só calls de resultado)."""
    out = {}
    for r in rows if isinstance(rows, list) else []:
        desc = _clean(r.get("descricao"))
        try:
            d = dt.datetime.strptime(r.get("data") or "", "%m/%d/%Y").date()
        except ValueError:
            continue
        if d < today or not _MZ_CALL.search(desc) or _MZ_NOT_CALL.search(desc):
            continue
        if (r.get("type") or "").startswith("divulgacao") and not re.search(r"call|confer|webinar|webcast", desc, re.I):
            continue
        per = mz_period(desc, d)
        if not per:
            continue
        hora = None
        st = (r.get("event_starttime") or "").strip()
        m = re.match(r"^(\d{1,2}):(\d{2})", st) or re.search(r"\b(\d{1,2})\s*[h:]\s*(\d{2})?\b(?!\s*/)", desc)
        if m and 6 <= int(m.group(1)) <= 22:
            hora = f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"
        out.setdefault(per, {"date": d, "time": hora, "desc": desc, "link": MZ_PAGE.get(ticker, "")})
    return out


def fetch_mz(today: dt.date) -> dict:
    out = {}
    for ticker, cid in MZ_IDS.items():
        try:
            r = requests.get(f"https://api.mziq.com/mzevents/events/calendar/{cid}/pt-br",
                             headers=UA, timeout=30)
            r.raise_for_status()
            calls = mz_calls(ticker, r.json(), today)
            if calls:
                out[ticker] = calls
        except Exception as e:
            print(f"{LOG} MZ {ticker}: falhou ({e}) — sigo sem ele.")
    return out


# ═══════════════════════ 4. Supabase ═════════════════════════════════════════

def _hdr(extra: dict | None = None) -> dict:
    h = {"apikey": SERVICE, "Authorization": f"Bearer {SERVICE}",
         "Content-Type": "application/json"}
    h.update(extra or {})
    return h


def _get(path: str, params: str = "") -> list | None:
    """None em FALHA (≠ lista vazia). Falha de leitura ABORTA a rodada — gravar às
    cegas duplicaria eventos ou passaria por cima da curadoria manual."""
    try:
        r = requests.get(f"{SUPA}/rest/v1/{path}?{params}", headers=_hdr(), timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"{LOG} leitura '{path}' falhou ({e}).")
        return None


def categories() -> dict | None:
    rows = _get("exec_calendar_categories", "select=id,name,kind")
    if rows is None:
        return None
    by = {r.get("kind"): r["id"] for r in rows if r.get("kind")}
    return {"earn": by.get("earnings"), "call": by.get("conf_call"),
            "pub": by.get("company_public")}


def last_fingerprint() -> str | None:
    rows = _get("update_log", f"select=detail&source=eq.{SOURCE_KEY}&method=eq.fingerprint"
                              "&order=id.desc&limit=1")
    return rows[0].get("detail") if rows else None


def save_fingerprint(fp: str) -> None:
    try:
        requests.post(f"{SUPA}/rest/v1/update_log", headers=_hdr({"Prefer": "return=minimal"}),
                      data=json.dumps({"source": SOURCE_KEY, "method": "fingerprint",
                                       "detail": fp}), timeout=20)
    except Exception as e:
        print(f"{LOG} não consegui gravar a marca ({e}).")


def push(rows: list) -> int:
    """Upsert pela chave natural (source, external_id). Lotes com as MESMAS chaves
    (exigência do PostgREST) — por isso novos e atualizações vão separados."""
    if not rows:
        return 0
    try:
        r = requests.post(f"{SUPA}/rest/v1/exec_calendar_events?on_conflict=source,external_id",
                          headers=_hdr({"Prefer": "resolution=merge-duplicates,return=minimal"}),
                          data=json.dumps(rows), timeout=60)
        r.raise_for_status()
        return len(rows)
    except Exception as e:
        print(f"{LOG} gravação falhou ({e}): {getattr(getattr(e, 'response', None), 'text', '')}")
        return 0


def hide(ev_id: str) -> None:
    """Some do calendário sem apagar."""
    try:
        requests.patch(f"{SUPA}/rest/v1/exec_calendar_events?id=eq.{ev_id}",
                       headers=_hdr({"Prefer": "return=minimal"}),
                       data=json.dumps({"is_visible": False}), timeout=30)
    except Exception as e:
        print(f"{LOG} não consegui ocultar {ev_id} ({e}).")


# ═══════════════════════ 5. montar os eventos ════════════════════════════════

_Q_IN_TITLE = re.compile(r"\|\s*([1-4]Q\d{2})\b", re.I)


def _mine(e: dict) -> bool:
    return e.get("source") == SOURCE_TAG


def _manual(e: dict) -> bool:
    return not e.get("source")


def plan_calendar(cals: list[tuple[str, dict, dict]], existing: list, cats: dict,
                  today: dt.date, hidden: bool, mz: dict | None = None):
    """cals = [(ticker, calendário lido, linha da CVM)] →
       (novos, atualizar, ocultar, divergências).

    `mz` = calls do calendário MZ do site de RI ({ticker: {'3Q26': {date, time, desc}}}): é o
    calendário vivo da empresa, então a DATA e a HORA de lá mandam na call do mesmo trimestre;
    e call que só está no MZ (Aura, que não manda calendário à CVM; trimestres que a Klabin e
    a Irani não põem lá) entra com a mesma chave — nunca duplica."""
    mz = mz or {}
    new, upd, retire, diverge = [], [], [], []
    by_ext = {e.get("external_id"): e for e in existing if _mine(e)}
    seen: set = set()

    def manual_for(ticker, cat_id, period):
        out = []
        for e in existing:
            m = _Q_IN_TITLE.search(e.get("title") or "")
            if (m and _manual(e) and e.get("company") == ticker
                    and e.get("category_id") == cat_id and m.group(1).upper() == period):
                out.append(e)
        return out

    jobs = [(ticker, cal["year"], row, it) for ticker, cal, row in cals for it in calendar_items(cal)]
    # calls que só existem no MZ entram como itens "sem calendário da CVM"
    have = {(t, it["period"]) for t, _y, _r, it in jobs if it["kind"] == "call"}
    for ticker, calls in mz.items():
        for per, m in calls.items():
            if (ticker, per) not in have:
                y = 2000 + int(per[2:]) + (1 if per.startswith("4Q") else 0)   # ano do calendário
                jobs.append((ticker, y, None, {"kind": "call", "period": per, "date": m["date"],
                                               "label": "MZ"}))

    for ticker, y, row, it in jobs:
        filed = (row or {}).get("Data_Entrega") or "?"
        link = ([{"label": "CVM corporate calendar", "url": row.get("Link_Download") or ""}]
                if row else [])
        kind, per, d = it["kind"], it["period"], it["date"]
        hora = None
        if kind == "earn" and ticker not in EARNINGS_FROM_CVM:
            continue
        if kind == "call":
            ext, cat = f"cal:{ticker}:{y}:call:{per}", cats["call"]
            title = f"{short(ticker)} | {per} Conference Call"
            m = mz.get(ticker, {}).get(per)
            if m and m.get("from") == "invite":
                d, hora = m["date"], m.get("time")
                link = link + [{"label": "Webinar registration", "url": m.get("link") or ""}]
                desc = (f"Results call per the company's invitation ({m.get('desc')}); time from the "
                        f"webinar registration page. Time in Brasília.")
            elif m and m.get("from") == "release":
                d, hora = m["date"], m.get("time")
                link = link + [{"label": "Earnings release (CVM)", "url": m.get("link") or ""}]
                desc = (f"Results call date and time as stated in the company's earnings release "
                        f"filed with CVM ({m.get('desc')}). Time in Brasília.")
            elif m:
                d, hora = m["date"], m.get("time")
                link = link + [{"label": "Company IR calendar", "url": m.get("link") or ""}]
                desc = (f"Results call per the company's IR calendar (\"{m.get('desc')}\")."
                        + (" Time in Brasília." if hora else " Time not announced yet."))
            else:
                desc = (f"Results presentation date from the company's annual corporate events "
                        f"calendar filed with CVM ({filed}). Time not announced yet.")
        elif kind == "earn":
            ext, cat = f"cal:{ticker}:{y}:earn:{per}", cats["earn"]
            title = f"{short(ticker)} | {per} Earnings Release (CVM)"
            desc = (f"Scheduled filing date of the {'DFP' if per.startswith('4Q') else 'ITR'} "
                    f"per the company's annual corporate events calendar filed with CVM "
                    f"({filed}).")
        elif kind == "agm":
            ext, cat = f"cal:{ticker}:{y}:agm", cats["pub"]
            title = f"{short(ticker)} | Annual Shareholders' Meeting (AGM)"
            desc = (f"Annual General Meeting date per the company's corporate events "
                    f"calendar filed with CVM ({filed}).")
        else:
            ext, cat = f"cal:{ticker}:{y}:meet:{d.isoformat()}", cats["pub"]
            title = f"{short(ticker)} | Public meeting with analysts ({it['label']})"
            desc = (f"Public meeting with analysts listed in the company's corporate events "
                    f"calendar filed with CVM ({filed}).")
        if not cat or d < today:
            continue
        seen.add(ext)
        mine = by_ext.get(ext)
        if mine and mine.get("locked"):
            continue                               # cadeado: é seu
        # já tem o seu para (empresa, trimestre)? o robô não cria — e o dele sai
        if per and kind in ("call", "earn"):
            man = manual_for(ticker, cat, per)
            if man:
                sua_h = (man[0].get("start_time") or "")[:5] or None
                if man[0].get("start_date") != d.isoformat():
                    diverge.append((short(ticker), f"{per} {kind}", man[0].get("start_date"),
                                    d.isoformat() + (f" {hora}" if hora else "")))
                elif hora and sua_h != hora:          # mesma data, hora diferente ou faltando
                    diverge.append((short(ticker), f"{per} {kind} (horário)",
                                    f"{man[0].get('start_date')} {sua_h or 'sem hora'}",
                                    f"{d.isoformat()} {hora}"))
                if mine and mine.get("is_visible"):
                    retire.append(mine)
                continue
        # nunca perder uma hora já conhecida para a MESMA data (o calendário da CVM e o MZ não
        # têm hora; o release, lido numa rodada anterior, tinha)
        if hora is None and mine and mine.get("start_date") == d.isoformat() and mine.get("start_time"):
            hora = (mine.get("start_time") or "")[:5]
            desc = mine.get("description") or desc
        base = {"title": title, "category_id": cat, "start_date": d.isoformat(),
                "all_day": hora is None, "start_time": hora, "company": ticker,
                "description": desc, "links": link, "source": SOURCE_TAG, "external_id": ext}
        if mine:
            if (mine.get("start_date") != d.isoformat() or mine.get("title") != title
                    or ((mine.get("start_time") or "")[:5] or None) != hora):
                upd.append(base)
        else:
            new.append({**base, "is_visible": not hidden})

    # sumiu do calendário mais novo da empresa (mudou de data/foi retirado) → oculta
    tickers_years = {(t, c["year"]) for t, c, _r in cals}
    for e in existing:
        ext = e.get("external_id") or ""
        if not (_mine(e) and ext.startswith("cal:") and e.get("is_visible")
                and not e.get("locked")):
            continue
        parts = ext.split(":")
        if len(parts) < 3 or (parts[1], int(parts[2]) if parts[2].isdigit() else 0) \
                not in tickers_years:
            continue
        if ext not in seen and (e.get("start_date") or "") >= today.isoformat():
            retire.append(e)
    return new, upd, retire, diverge


def plan_notice(row: dict, text: str | None, existing: list, cats: dict, today: dt.date,
                hidden: bool):
    """Um comunicado → ('new', evento) | ('cancel', [eventos a ocultar]) |
       ('unread', motivo) | ('skip', motivo)."""
    ticker = CVM_TO_TICKER[row["Codigo_CVM"].strip()]
    ext = f"ipe:{_prot(row)}"
    assunto = _clean(row.get("Assunto"))
    name = event_name(assunto)
    if any(e.get("external_id") == ext for e in existing):
        return "skip", "já no calendário"

    if CANCEL_RX.search(assunto):
        # eventos do ROBÔ dessa empresa que tenham alguma palavra do nome do evento
        # (tirando ano, "day" e o nome da própria empresa: "Gerdau Investor Day" → "investor")
        empresa = set(_fold(row.get("Nome_Companhia")).replace("-", " ").split())
        chave = {w for w in re.findall(r"[a-z]{4,}", _fold(name))
                 if w not in empresa and w not in {"day", "dias"}} or {"day"}
        hits = [e for e in existing if e.get("company") == ticker
                and e.get("category_id") == cats["pub"]
                and (e.get("start_date") or "") >= today.isoformat()
                and any(w in _fold(e.get("title")) for w in chave)]
        return "cancel", hits

    if text is None:
        return "unread", "não consegui abrir o PDF"
    filed = dt.date.fromisoformat(row["Data_Entrega"][:10])
    ev = extract_event(text, filed)
    if not ev:
        return "unread", "não achei a data do evento com segurança no texto"
    if ev["date"] < today:
        return "skip", f"evento já passou ({ev['date']})"
    # já tem algo dessa empresa nesse dia (seu, ou do calendário anual)? não repete
    if any(e.get("company") == ticker and e.get("start_date") == ev["date"].isoformat()
           and e.get("category_id") in (cats["pub"], cats["call"]) for e in existing):
        return "skip", "já há evento dessa empresa nesse dia"
    # aviso de call/webinar de RESULTADOS ("Webinar de Resultados 4T24") → Conference Call
    cat, title = cats["pub"], f"{short(ticker)} | {name}"
    mper = re.search(r"\b([1-4])\s*[TQ]\s*(\d{2})\b", assunto)
    if re.search(r"resultad|earnings", assunto, re.I) and mper:
        per = f"{mper.group(1)}Q{mper.group(2)}"
        cat, title = cats["call"], f"{short(ticker)} | {per} Conference Call"
        if any(e.get("company") == ticker and e.get("category_id") == cat
               and per in (e.get("title") or "") for e in existing):
            return "skip", f"a call do {per} já está no calendário"
    when = f"{ev['date'].strftime('%d/%m/%Y')}"
    return "new", {
        "title": title,
        "category_id": cat,
        "start_date": ev["date"].isoformat(),
        "all_day": ev["time"] is None,
        "start_time": ev["time"],
        "company": ticker,
        "description": (ev["sentence"] + f"\n\nSource: notice filed with CVM on "
                        f"{filed.strftime('%d/%m/%Y')} (\"{assunto}\")."),
        "links": [{"label": "CVM notice", "url": row.get("Link_Download") or ""}],
        "is_visible": not hidden,
        "source": SOURCE_TAG,
        "external_id": ext,
        "_when": when,
    }


# ═══════════════════════ 5b. hora da call no RELEASE de resultados ═════════════
# Pedido do usuário (01/12/2026), porque o MZ quase nunca tem hora. O release traz a hora da call:
#   Gerdau  "Videoconferência 27 de outubro (terça-feira) 12:00 BRT"
#   Klabin  "Teleconferência 29/10/2026 (5a feira) 11h00 (Brasília)"
#   Vale    "Vale will host a webcast on Friday 30th October, 2026 10:00 a.m. (New York) … 11:00 a.m. (Brasília)"
#   Suzano  "Earnings Conference Call (3Q26) Date: November 6th, 2026 … 10h00 (Brasília)"
#   Aura    "Teleconferência de Resultados … Data: 6 de novembro de 2026 Horário: 11h (Brasília)"
#   Irani   "WEBINAR DE RESULTADOS … 30 de outubro de 2026, às 12h00 (Brasília)"
#   CSN/CMIN "13 de novembro de 2026 11h30 (horário de Brasília) … Webinar" (data ANTES da palavra)
#   Usiminas: não traz a hora no release (medido no 3T26).
# De onde vem o release em TEMPO REAL: a tabela mw_filings (Market Watch lê o Plantão de Notícias
# da B3 a cada 30 min; categoria "Dados Financeiros - Press-release"), com o link do PDF na CVM.
# Antecedência medida no 3T26: Gerdau/Vale/Suzano/Aura soltam na noite anterior (~15–18 h antes);
# Klabin 1 dia antes; Usiminas/Irani/CSN/CMIN às 8h do próprio dia (~2 h antes) — por isso a
# rodada leve (--releases) a cada 30 min em dia útil.

MW_TO_TICKER = {"VALE3": "VALE", "CSNA3": "CSNA3.SA", "CMIN3": "CMIN3.SA", "GGBR4": "GGBR4.SA",
                "USIM5": "USIM5.SA", "SUZB3": "SUZB3.SA", "KLBN11": "KLBN11.SA", "RANI3": "RANI3.SA",
                "AURA33": "AUGO"}
_CALL_WORDS = re.compile(r"teleconfer|videoconfer|webcast|conference call|earnings call|webinar|"
                         r"confer[eê]ncia de resultados", re.I)
_BRT_TIME = re.compile(r"\b(\d{1,2})(?:[:h](\d{2})|h)\s*(a\.?\s?m\.?|p\.?\s?m\.?)?\s*\(?\s*"
                       r"(?:hor[aá]rio\s+de\s+)?(?:bras[ií]lia|BRT)\b", re.I)


def call_from_release(text: str, filed: dt.date) -> tuple[dt.date, str] | None:
    """Texto do release → (data, 'HH:MM' de Brasília) da call. Só aceita hora marcada como de
    Brasília/BRT, com palavra de call por perto e uma data até 10 dias depois do release."""
    for m in _BRT_TIME.finditer(text):
        if not _CALL_WORDS.search(text[max(0, m.start() - 450):m.end() + 250]):
            continue
        hh, mm = int(m.group(1)), int(m.group(2) or 0)
        ap = (m.group(3) or "").lower()
        if ap.startswith("p") and hh < 12:
            hh += 12
        if not (6 <= hh <= 22 and 0 <= mm <= 59):
            continue
        ok = lambda d: filed <= d <= filed + dt.timedelta(days=10)   # noqa: E731
        antes = [d if ok(d) else (d.replace(year=d.year + 1) if ok(d.replace(year=d.year + 1)) else None)
                 for d, _s, _e in find_dates(text[max(0, m.start() - 230):m.start()], filed.year)]
        antes = [d for d in antes if d]
        depois = [d for d, _s, _e in find_dates(text[m.end():m.end() + 120], filed.year) if ok(d)]
        d = antes[-1] if antes else (depois[0] if depois else None)
        if d:
            return d, f"{hh:02d}:{mm:02d}"
    return None


def release_period(text: str, filed: dt.date) -> str:
    """Trimestre do release: '3T26'/'3Q26' no começo do texto; senão, pela data de entrega
    (release sai depois do fim do trimestre: jan–mar = 4º tri do ano anterior)."""
    m = re.search(r"\b([1-4])\s*[TQ]\s*(\d{2})\b", text[:4000])
    if m:
        return f"{m.group(1)}Q{m.group(2)}"
    q = (filed.month - 1) // 3
    return f"4Q{(filed.year - 1) % 100:02d}" if q == 0 else f"{q}Q{filed.year % 100:02d}"


def _release_seen() -> set:
    rows = _get("update_log", f"select=detail&source=eq.{SOURCE_KEY}&method=eq.release"
                              "&order=id.desc&limit=300") or []
    return {r.get("detail") for r in rows}


def mark_releases(prots: list) -> None:
    for p in prots:
        try:
            requests.post(f"{SUPA}/rest/v1/update_log", headers=_hdr({"Prefer": "return=minimal"}),
                          data=json.dumps({"source": SOURCE_KEY, "method": "release", "detail": str(p)}),
                          timeout=20)
        except Exception as e:
            print(f"{LOG} não consegui marcar o release {p} ({e}).")


def scan_releases(today: dt.date, force: bool = False) -> tuple[dict, list]:
    """Releases das nossas empresas nos últimos 4 dias (mw_filings) → ({ticker: {per: call}},
    protocolos lidos). Release já lido numa rodada anterior não é baixado de novo."""
    import pypdf
    import market_watch as mw
    desde = (today - dt.timedelta(days=4)).isoformat()
    rows = _get("mw_filings", "select=company,published_at,category,cvm_url"
                              f"&published_at=gte.{desde}&category=ilike.*press-release*"
                              "&order=published_at.desc&limit=100")
    if rows is None:
        return {}, []
    seen = set() if force else _release_seen()
    out, prots = {}, []
    for r in rows:
        ticker = MW_TO_TICKER.get((r.get("company") or "").upper())
        prot = mw.cvm_protocol_from_url(r.get("cvm_url"))
        if not ticker or not prot or str(prot) in seen or str(prot) in prots:
            continue
        pdf = mw.fetch_cvm_pdf(prot)
        if not pdf:
            print(f"{LOG} release {short(ticker)} {prot}: PDF indisponível — tento na próxima rodada.")
            continue
        try:
            text = re.sub(r"\s+", " ", " ".join((p.extract_text() or "")
                                                for p in pypdf.PdfReader(io.BytesIO(pdf)).pages))
        except Exception as e:
            print(f"{LOG} release {short(ticker)} {prot}: não li o PDF ({e}).")
            continue
        filed = dt.date.fromisoformat((r.get("published_at") or "")[:10])
        prots.append(str(prot))
        got = call_from_release(text, filed)
        per = release_period(text, filed)
        if not got:
            print(f"{LOG} release {short(ticker)} {per}: sem hora de call (Brasília) no texto.")
            continue
        d, hora = got
        print(f"{LOG} release {short(ticker)} {per}: call {d.strftime('%d/%m')} às {hora}.")
        if d >= today:
            out.setdefault(ticker, {})[per] = {
                "date": d, "time": hora, "from": "release",
                "desc": f"release of {filed.strftime('%d/%m/%Y')}",
                "link": r.get("cvm_url") or ""}
    return out, prots


# ── Usiminas: CONVITE no site de RI + página de inscrição do Zoom ─────────────────────
# Pedido do usuário (01/12/2026): "agora pega a hora da call da Usiminas também". A Usiminas é a
# única cujo release NÃO traz a hora, e o calendário MZ dela não lista a call. Medido:
#  • ela publica no site de RI (file manager da MZ, categoria "central-de-downloads") um PDF
#    "Convite para live de Resultados 3T25" ~3 semanas antes (3T24 01/10, 3T25 02/10, 1T26 24/04 —
#    mas NÃO publicou o do 2T26 nem o do 3T26). O texto traz a data, não a hora;
#  • dentro do PDF há o link de inscrição do Zoom (us06web.zoom.us/webinar/register/WN_…), e a
#    página do Zoom, enquanto a call não acontece, mostra scheduleTime: ["Oct 30, 2026 12:00 PM"]
#    (hora de Brasília — 3T26 conferido com o cadastro manual). Depois da call a página diz
#    "has ended" e some a hora.
#  • o YouTube não serve: a transmissão é criada na hora da call (publishDate = início).
FM_API = "https://apicatalog.mziq.com/filemanager/company/{cid}/filter/categories/year/meta"
INVITES = {"USIM5.SA": ("5dcf459c-823d-4c02-ac4b-a2aa54a63486", ["central-de-downloads"])}
_INVITE_TITLE = re.compile(r"convite.*?resultados?\s*(?:d[oa]\s+)?([1-4])\s*[TQ]\s*(\d{2})", re.I)


def zoom_schedule(html_text: str) -> dt.datetime | None:
    """Página de inscrição do Zoom → data e hora agendadas (hora local do webinar)."""
    m = re.search(r'scheduleTime:\s*\[\s*"([^"]+)"', html_text or "")
    if not m:
        return None
    try:
        return dt.datetime.strptime(m.group(1).strip(), "%b %d, %Y %I:%M %p")
    except ValueError:
        return None


def pdf_links(pdf: bytes) -> list[str]:
    import pypdf
    out = []
    for p in pypdf.PdfReader(io.BytesIO(pdf)).pages:
        for a in (p.get("/Annots") or []):
            act = a.get_object().get("/A")
            uri = act.get_object().get("/URI") if act else None
            if uri and str(uri) not in out:
                out.append(str(uri))
    return out


def invite_call(text: str, links: list[str], published: dt.date, zoom_html_fn) -> tuple | None:
    """Convite → (data, hora|None, link do Zoom). Data do texto; hora da página do Zoom, só se a
    data do Zoom bater com a do convite (senão o link é de outra live)."""
    datas = [d for d, _s, _e in find_dates(text, published.year)
             if published <= d <= published + dt.timedelta(days=60)]
    zoom = next((u for u in links if "zoom.us/webinar/register" in u or "zoom.us/j/" in u), None)
    sched = zoom_schedule(zoom_html_fn(zoom)) if zoom else None
    if sched and (not datas or sched.date() in datas):
        return sched.date(), sched.strftime("%H:%M"), zoom
    if datas:
        return datas[0], None, zoom
    return None


def _zoom_html(url: str) -> str:
    try:
        r = requests.get(url, headers=UA, timeout=30)
        return r.text if r.ok else ""
    except Exception:
        return ""


def fetch_invites(today: dt.date) -> dict:
    """Convites recentes (últimos 60 dias) → {ticker: {per: call}} — só call futura."""
    import pypdf
    out = {}
    for ticker, (cid, categorias) in INVITES.items():
        docs = []
        for ano in sorted({today.year, (today + dt.timedelta(days=45)).year}):
            try:
                r = requests.post(FM_API.format(cid=cid), timeout=30,
                                  headers={**UA, "Content-Type": "application/json"},
                                  data=json.dumps({"year": ano, "categories": categorias,
                                                   "language": "pt_BR", "published": True}))
                r.raise_for_status()
                docs += ((r.json() or {}).get("data") or {}).get("document_metas") or []
            except Exception as e:
                print(f"{LOG} convites {short(ticker)} {ano}: falhou ({e})")
        for d in docs:
            m = _INVITE_TITLE.search(d.get("file_title") or "")
            pub = (d.get("file_published_date") or "")[:10]
            if not m or not pub:
                continue
            pub_d = dt.date.fromisoformat(pub)
            if pub_d < today - dt.timedelta(days=60):
                continue
            per = f"{m.group(1)}Q{m.group(2)}"
            url = d.get("permalink") or d.get("file_url") or ""
            try:
                pdf = requests.get(url, headers=UA, timeout=60).content
                text = re.sub(r"\s+", " ", " ".join((p.extract_text() or "")
                                                    for p in pypdf.PdfReader(io.BytesIO(pdf)).pages))
                links = pdf_links(pdf)
            except Exception as e:
                print(f"{LOG} convite {short(ticker)} {per}: PDF falhou ({e})")
                continue
            got = invite_call(text, links, pub_d, _zoom_html)
            if not got or got[0] < today:
                continue
            dia, hora, zoom = got
            print(f"{LOG} convite {short(ticker)} {per}: call {dia.strftime('%d/%m')}"
                  + (f" às {hora}" if hora else " (sem hora no Zoom)"))
            out.setdefault(ticker, {})[per] = {"date": dia, "time": hora, "from": "invite",
                                               "desc": d.get("file_title"), "link": zoom or url}
    return out


def merge_calls(base: dict, extra: dict) -> dict:
    """Junta as calls do release por cima das do MZ (o release é o mais recente e tem hora)."""
    for t, calls in extra.items():
        base.setdefault(t, {}).update(calls)
    return base


def read_existing() -> list | None:
    return _get("exec_calendar_events",
                "select=id,title,company,category_id,start_date,start_time,description,source,"
                "external_id,is_visible,locked&company=not.is.null")


def run_releases(today: dt.date, write: bool, hidden: bool, force: bool) -> None:
    """Rodada leve: só a hora das calls que acabaram de sair nos releases."""
    rel, prots = scan_releases(today, force)
    if not prots:
        print(f"{LOG} nenhum release novo das nossas empresas.")
        return
    cats = categories()
    existing = read_existing()
    if not cats or existing is None:
        print(f"{LOG} não consegui ler categorias/eventos — tento na próxima rodada.")
        return
    new, upd, _ret, diverge = plan_calendar([], existing, cats, today, hidden, rel)
    for n in new:
        print(f"    + {n['start_date']} {n.get('start_time') or 'dia todo':>8}  {n['title']}")
    for u in upd:
        print(f"    ~ {u['start_date']} {u.get('start_time') or 'dia todo':>8}  {u['title']}")
    for t, p, meu, ele in diverge:
        print(f"    ! {t} {p}: você tem {meu}, o release diz {ele} (não mexi)")
    if not write:
        print(f"{LOG} sem --update: nada foi gravado.")
        return
    timed = [n for n in new if not n["all_day"]]
    allday = [{k: v for k, v in n.items() if k != "start_time"} for n in new if n["all_day"]]
    n_new = push(timed) + push(allday)
    n_upd = push([u for u in upd if not u["all_day"]]) + \
        push([{**u, "start_time": None} for u in upd if u["all_day"]])
    mark_releases(prots)
    if n_new or n_upd:
        _mail("new_data", f"Hora das calls (release): {n_new + n_upd} evento(s)",
              "Os releases de resultado trouxeram a hora da call (já em Brasília):\n\n"
              + "\n".join(f"  {x['start_date']} {x.get('start_time')}  {x['title']}" for x in new + upd),
              period="rel:" + ",".join(prots))
    for t, p, meu, ele in diverge:
        _mail("divergence", f"Call {t} {p}: o release diz {ele}",
              f"{t} {p}: você tem {meu}; o release de resultados diz {ele} (Brasília).\n"
              "Não mexi no seu evento — se quiser a hora no calendário, ajuste no admin.",
              period=f"{t}|{p}|{ele}")
    _signal(CVM_NEW_DATA="true" if (n_new or n_upd) else "false")
    print(f"{LOG} {n_new} novo(s), {n_upd} atualizado(s) pela hora do release.")


# ═══════════════════════ 6. e-mail e sinais ══════════════════════════════════

def _mail(kind: str, subject: str, body: str, period: str) -> None:
    if not notify:
        print(f"{LOG} (sem notify) {subject}")
        return
    try:
        notify.once(SOURCE_KEY, period, kind, subject, body)
    except Exception as e:
        print(f"{LOG} e-mail falhou (ignorado): {e}")


def _signal(**kv) -> None:
    path = os.environ.get("GITHUB_ENV")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")
    except Exception:
        pass


# ═══════════════════════ 7. orquestração ═════════════════════════════════════

def main() -> None:
    ap = argparse.ArgumentParser(description="Documentos da CVM → Executive Calendar")
    ap.add_argument("--update", action="store_true", help="grava no Supabase")
    ap.add_argument("--dry-run", action="store_true", help="mostra tudo, não grava nada")
    ap.add_argument("--force", action="store_true", help="reprocessa mesmo sem documento novo")
    ap.add_argument("--hidden", action="store_true", help="cria os eventos novos ocultos")
    ap.add_argument("--today", help="AAAA-MM-DD (teste)")
    ap.add_argument("--releases", action="store_true",
                    help="só a hora da call nos releases recentes (rodada leve, a cada 30 min)")
    a = ap.parse_args()
    write = a.update and not a.dry_run
    # CVM_HIDDEN=true (no workflow) = semana de experiência: o que é novo entra oculto.
    a.hidden = a.hidden or os.environ.get("CVM_HIDDEN", "").lower() == "true"
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    _signal(CVM_NEW_DATA="false")

    if not SUPA or not SERVICE:
        print(f"{LOG} faltam SUPABASE_URL/SUPABASE_SERVICE_KEY — nada a fazer.")
        return
    if a.releases:
        run_releases(today, write, a.hidden, a.force)
        return

    # ── base da CVM (o ano corrente; em jan/fev também o anterior, p/ os comunicados
    #    de dezembro que anunciam eventos de janeiro) ─────────────────────────────
    rows: list = []
    years = [today.year - 1, today.year] if today.month <= 2 else [today.year]
    for y in years:
        z = download_ipe(y)
        if z:
            rows += read_ipe(z)
    if not rows:
        print(f"{LOG} base da CVM indisponível — tento de novo na próxima rodada.")
        return
    cal_rows = latest_calendars(rows, min_year=today.year, today=today)
    notices = event_notices(rows, today)
    print(f"{LOG} {len(rows)} documentos das nossas empresas · {len(cal_rows)} calendário(s) "
          f"anuais · {len(notices)} comunicado(s) de evento nos últimos {NOTICE_LOOKBACK_DAYS} dias")

    mz = fetch_mz(today)
    print(f"{LOG} calendário MZ: " + (", ".join(f"{short(t)} {len(v)} call(s)" for t, v in mz.items())
                                      or "nenhuma call futura"))
    merge_calls(mz, fetch_invites(today))          # convite + Zoom (Usiminas): por cima do MZ
    rel, rel_prots = scan_releases(today)
    merge_calls(mz, rel)                            # release: por cima de tudo
    fp_src = sorted(f"{_prot(r)}.{r.get('Versao')}" for r in cal_rows + notices)
    fp_src += sorted(f"{t}|{p}|{v['date']}|{v['time']}" for t, c in mz.items() for p, v in c.items())
    fp = hashlib.sha256("|".join(fp_src).encode()).hexdigest()[:16] + f"|{today}"
    prev = last_fingerprint()
    # A data entra na marca: um evento que "vira passado" não muda nada, mas um dia novo
    # pode tornar elegível um comunicado que ontem não era — 1 reprocesso/dia é barato.
    if not (a.force or a.dry_run) and prev == fp:
        print(f"{LOG} nada novo desde a última rodada.")
        return

    cats = categories()
    if not cats or not cats.get("pub") or not cats.get("call"):
        print(f"{LOG} não achei as categorias (company_public/conf_call) — abortando.")
        return
    existing = read_existing()
    if existing is None:
        print(f"{LOG} não consegui ler os eventos atuais — abortando sem gravar.")
        return

    # ── calendários anuais ───────────────────────────────────────────────────
    cals = []
    for r in cal_rows:
        t = pdf_text(r.get("Link_Download") or "")
        if not t:
            continue
        c = parse_calendar(t)
        if not c.get("year"):
            print(f"{LOG} calendário sem ano legível: {r.get('Nome_Companhia')}")
            continue
        cals.append((CVM_TO_TICKER[r["Codigo_CVM"].strip()], c, r))
    new, upd, retire, diverge = plan_calendar(cals, existing, cats, today, a.hidden, mz)

    # ── comunicados ──────────────────────────────────────────────────────────
    unread, cancels = [], []
    for r in notices:
        assunto = _clean(r.get("Assunto"))
        if any(e.get("external_id") == f"ipe:{_prot(r)}" for e in existing):
            continue
        text = None if CANCEL_RX.search(assunto) else pdf_text(r.get("Link_Download") or "")
        kind, res = plan_notice(r, text, existing, cats, today, a.hidden)
        if kind == "new":
            # o calendário anual desta mesma rodada já trouxe esse dia? fica o do comunicado
            # (tem hora e o nome do evento) e o do calendário sai.
            new = [n for n in new if not (n.get("company") == res["company"]
                                          and n.get("start_date") == res["start_date"]
                                          and n["external_id"].startswith("cal:")
                                          and n.get("category_id") == cats["pub"])]
            if not any(n.get("external_id") == res["external_id"] for n in new):
                new.append(res)
        elif kind == "cancel":
            cancels.append((r, res))
            retire += [e for e in res if _mine(e) and not e.get("locked") and e.get("is_visible")]
        elif kind == "unread":
            unread.append((r, res))
        else:
            print(f"{LOG} pulei '{assunto}' ({r.get('Nome_Companhia')}): {res}")

    # ── relatório ────────────────────────────────────────────────────────────
    print(f"\n  == hoje {today} ==")
    for n in sorted(new, key=lambda x: x["start_date"]):
        hora = n.get("start_time") or "dia todo"
        print(f"    + {n['start_date']} {hora:>8}  {n['title']}"
              + ("  (oculto)" if not n["is_visible"] else ""))
    for u in upd:
        print(f"    ~ {u['start_date']}  {u['title']} (data/título atualizados)")
    for e in retire:
        print(f"    - ocultar: {e.get('title')} ({e.get('start_date')})")
    for t, p, meu, cvm in diverge:
        print(f"    ! {t} {p}: você tem {meu}, o calendário na CVM diz {cvm} (não mexi)")
    for r, motivo in unread:
        print(f"    ? {r.get('Data_Entrega')} {r.get('Nome_Companhia')}: "
              f"'{_clean(r.get('Assunto'))}' — {motivo}")
    for r, hits in cancels:
        print(f"    x {r.get('Data_Entrega')} {r.get('Nome_Companhia')}: "
              f"'{_clean(r.get('Assunto'))}' — {len(hits)} evento(s) no calendário")
    if not (new or upd or retire or diverge or unread or cancels):
        print("    (nada a fazer)")

    if not write:
        print(f"\n{LOG} sem --update (ou com --dry-run): nada foi gravado.")
        return

    # ── grava ────────────────────────────────────────────────────────────────
    for n in new:
        n.pop("_when", None)
    timed = [n for n in new if not n["all_day"]]
    allday = [{k: v for k, v in n.items() if k != "start_time"} for n in new if n["all_day"]]
    n_new = push(timed) + push(allday)
    # PostgREST exige as MESMAS chaves num lote: com hora e sem hora vão separados
    n_upd = push([u for u in upd if not u["all_day"]]) +         push([{**u, "start_time": None} for u in upd if u["all_day"]])
    for e in {e["id"]: e for e in retire}.values():
        hide(e["id"])
    save_fingerprint(fp)
    mark_releases(rel_prots)
    print(f"{LOG} {n_new} novo(s), {n_upd} atualizado(s), {len(retire)} ocultado(s).")

    # ── avisos (só para o João — padrão do notify) ───────────────────────────
    if n_new or n_upd or retire:
        linhas = [f"  + {n['start_date']} {n.get('start_time') or ''}  {n['title']}"
                  for n in sorted(new, key=lambda x: x["start_date"])]
        linhas += [f"  ~ {u['start_date']}  {u['title']} (mudou)" for u in upd]
        linhas += [f"  - saiu: {e.get('title')} ({e.get('start_date')})" for e in retire]
        aviso = ("\n\nOs novos entraram OCULTOS (só admin vê) — confira no /agenda.html."
                 if a.hidden else "")
        _mail("new_data", f"CVM — calendário de eventos: {n_new} novo(s)",
              "O robô leu os documentos das empresas na CVM e mexeu no calendário:\n\n"
              + "\n".join(linhas) + aviso, period=fp)
    for r, motivo in unread:
        _mail("review", f"CVM — evento sem data legível: {_clean(r.get('Assunto'))[:60]}",
              f"{r.get('Nome_Companhia')} protocolou em {r.get('Data_Entrega')}:\n"
              f"  \"{_clean(r.get('Assunto'))}\"\n  {r.get('Link_Download')}\n\n"
              f"Motivo: {motivo}. Não criei nada — se for evento, cadastre no /admin.",
              period=f"ipe:{_prot(r)}")
    for r, hits in cancels:
        meus = [e for e in hits if not _mine(e)]
        _mail("review", f"CVM — evento cancelado/adiado: {_clean(r.get('Assunto'))[:60]}",
              f"{r.get('Nome_Companhia')} protocolou em {r.get('Data_Entrega')}:\n"
              f"  \"{_clean(r.get('Assunto'))}\"\n  {r.get('Link_Download')}\n\n"
              + ("Ocultei o(s) evento(s) do robô ligado(s) a ele.\n" if any(_mine(e) for e in hits)
                 else "")
              + ("".join(f"Você tem '{e.get('title')}' em {e.get('start_date')} — NÃO mexi.\n"
                         for e in meus)),
              period=f"ipe:{_prot(r)}")
    for t, p, meu, cvm in diverge:
        _mail("divergence", f"CVM — {t} {p}: data diferente da sua",
              f"{t} {p}: você tem {meu}; o calendário que a empresa mandou à CVM diz {cvm}.\n"
              "Não mexi no seu evento.", period=f"{t}|{p}|{cvm}")
    _signal(CVM_NEW_DATA="true" if (n_new or n_upd or retire) else "false")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                       # nunca derruba o workflow
        import traceback
        traceback.print_exc()
        print(f"{LOG} erro inesperado (ignorado): {e}")
    sys.exit(0)
