#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""update_foreign_events.py — eventos das empresas ESTRANGEIRAS da cobertura → Executive Calendar.

Irmão do update_cvm_events.py (as brasileiras). Pedido do usuário em 01/12/2026: "agora puxa os
eventos das empresas estrangeiras também". Nenhuma delas está na CVM; cada uma avisa num lugar:

  EMPRESA            FONTE (medida em 01/12/2026)                         O QUE TRAZ
  Hudbay, Lundin,    TMX Money (dona da bolsa de Toronto): JSON público   "to Host Conference Call",
  Capstone, Ero,     com os comunicados por ticker + o texto inteiro      "to Release … Results on …",
  Aclara             (getNewsForSymbol / getNewsStoryById)                Capital Markets/Investor Day,
                                                                          data da assembleia
  Ternium, Copec     calendário do site de RI (plataforma MZ):            release, call COM hora,
                     api.mziq.com/mzevents/events/calendar/<id>/en         investor day, assembleia
  CMPC               site de RI (Strapi): cmpcadmin.investor-relations.co call com hora (UTC)
                     /api/events
  Southern Copper    site (WordPress): post "SCC Conference Call 3Q26      data e hora da call
                     details" (wp-json)
  Grupo México       PDF "Invitación Conferencia Telefónica 3T26" na home  data e hora da call
                     de gmexico.com
  Viridis            ASX (anúncios por empresa): "Notice of Annual         assembleia, webinar
                     General Meeting", "Investor Webinar …" (PDF)

HORA: sempre gravada no horário de BRASÍLIA (como os eventos manuais). O comunicado diz "11:00 a.m.
ET", "1:30 p.m. Vancouver time", "11:00 a.m. (Hora de México)", "10:00am (AWST)"... → converte
pelo fuso da cidade NA DATA do evento (horário de verão incluso). Se houver hora em BRT escrita,
ela manda. Sem fuso escrito = dia inteiro (não chuta).

REGRAS (as mesmas dos robôs da B3 e da CVM): nunca mexe em evento cadastrado à mão (call/release
do mesmo trimestre que você já pôs = o seu manda, e o do robô sai); cadeado fechado = intocável;
só futuro; sem IA. Fontes que são um CALENDÁRIO (MZ, CMPC) também tiram do nosso o que sumiu de lá.

Modos:  --dry-run · --update · --force · --hidden (ou FOREIGN_HIDDEN=true) · --today AAAA-MM-DD
Env:    SUPABASE_URL, SUPABASE_SERVICE_KEY, SMTP_USER, SMTP_PASS.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import io
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import update_cvm_events as cvm   # noqa: E402  (leitor de datas, nomes de evento)

try:
    import notify
except Exception:
    notify = None

SOURCE_KEY = "foreign_events"
SOURCE_TAG = "ir"                   # coluna `source` (≠ 'b3', 'cvm'; null = manual)
SUPA = os.environ.get("SUPABASE_URL", "").rstrip("/")
SERVICE = os.environ.get("SUPABASE_SERVICE_KEY", "")
LOG = "  [EXT]"
BRT = ZoneInfo("America/Sao_Paulo")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/html;q=0.9, */*;q=0.8"}
LOOKBACK_DAYS = 150                 # aviso de assembleia sai ~5 semanas antes; folga

# ticker no calendário (igual aos eventos manuais) → rótulo curto do título
SHORT = {"GMEXICOB.MX": "GMEX"}

TMX = {"HBM": "HBM.TO", "LUN": "LUN.TO", "CS": "CS.TO", "ERO": "ERO.TO", "ARA": "ARA.TO"}
TMX_NAMES = {"HBM.TO": "Hudbay", "LUN.TO": "Lundin Mining", "CS.TO": "Capstone Copper",
             "ERO.TO": "Ero Copper", "ARA.TO": "Aclara"}
MZ = {"TX": "26222bb0-872f-427a-b21d-8309ac422ffa",          # investors.ternium.com/events
      "COPEC.SN": "2c7d0209-3b35-4923-b572-0641f3455454"}    # investor.empresascopec.cl
MZ_LINK = {"TX": "https://investors.ternium.com/events/",
           "COPEC.SN": "https://investor.empresascopec.cl/en/investor-services/calendar/"}
CMPC_API = "https://cmpcadmin.investor-relations.co/api/events"
SCCO_API = "https://southerncoppercorp.com/eng/wp-json/wp/v2/posts"
GMEX_HOME = "https://www.gmexico.com/"
ASX_API = "https://asx.api.markitdigital.com/asx-research/1.0/markets/announcements"
ASX_PDF = "https://cdn-api.markitdigital.com/apiman-gateway/ASX/asx-research/1.0/file/{key}"
ASX = {"VMM.AX": "692151730"}


def short(t: str) -> str:
    return SHORT.get(t, t.split(".")[0])


def _txt(h: str) -> str:
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h or "")
    h = re.sub(r"(?s)/\*.*?\*/", " ", h)                          # CSS solto do newswire
    h = re.sub(r"[.#]?[\w-]+\s*\{[^{}]*\}", " ", h)                # regras CSS coladas no texto
    t = html.unescape(re.sub(r"<[^>]+>", " ", h)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


# ═══════════════════════ hora e fuso ═════════════════════════════════════════

_TZ = [
    (r"\bBRT\b|\bBRST\b|bras[ií]lia", "America/Sao_Paulo"),
    (r"\b(?:ET|EST|EDT)\b|eastern|new york|nueva york|nova york", "America/New_York"),
    (r"\b(?:PT|PST|PDT|PCT)\b|pacific|vancouver", "America/Vancouver"),
    (r"toronto", "America/Toronto"),
    (r"\blima\b", "America/Lima"),
    (r"hora de m[eé]xico|mexico city|ciudad de m[eé]xico|\bCDMX\b|hora del centro", "America/Mexico_City"),
    (r"santiago|hora de chile|chile time|\bCLS?T\b", "America/Santiago"),
    (r"\bAWST\b|perth", "Australia/Perth"),
    (r"\bAE[SD]T\b|sydney|melbourne", "Australia/Sydney"),
    (r"brisbane", "Australia/Brisbane"),
    (r"\blondon\b|\blondres\b|\bBST\b|\bGMT\b", "Europe/London"),
    (r"\bUTC\b", "UTC"),
]
_TZ_RX = [(re.compile(p, re.I), z) for p, z in _TZ]
_T_AMPM = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?)(?![a-z])", re.I)
_T_24 = re.compile(r"\b(\d{1,2})[:h](\d{2})\b(?!\s*[ap]\.?\s?m)", re.I)


def find_time(text: str, start: int = 0) -> tuple[int, int, str] | None:
    """Primeira hora COM fuso a partir de `start` → (hh, mm, zona). Hora em BRT ganha de
    qualquer outra que esteja no mesmo trecho (o Ero escreve "12:30 p.m. ET (1:30 p.m. BRT)")."""
    cands = []
    for m in _T_AMPM.finditer(text, start):
        hh, mm = int(m.group(1)), int(m.group(2) or 0)
        ap = m.group(3).lower()
        if ap.startswith("p") and hh < 12:
            hh += 12
        if ap.startswith("a") and hh == 12:
            hh = 0
        cands.append((m.start(), m.end(), hh, mm))
    for m in _T_24.finditer(text, start):
        cands.append((m.start(), m.end(), int(m.group(1)), int(m.group(2))))
    found = []
    cands.sort()
    for i, (s, e, hh, mm) in enumerate(cands):
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            continue
        # o fuso tem de vir ANTES da próxima hora ("7:00 AM PCT | 9:00 AM EST": o EST é da 2ª)
        nxt = cands[i + 1][0] if i + 1 < len(cands) else len(text)
        tail = text[e:min(e + 45, nxt)]
        hits = [(rx.search(tail).start(), z) for rx, z in _TZ_RX if rx.search(tail)]
        if not hits and i + 1 < len(cands) and re.fullmatch(r"\s*(?:to|until|-|–|a|al|até)\s*", tail, re.I):
            # intervalo "from 9:00 am to 12:00 pm ET": o fuso escrito no fim vale para o início
            n_s, n_e = cands[i + 1][:2]
            nxt2 = cands[i + 2][0] if i + 2 < len(cands) else len(text)
            t2 = text[n_e:min(n_e + 45, nxt2)]
            hits = [(rx.search(t2).start(), z) for rx, z in _TZ_RX if rx.search(t2)]
        if hits:
            found.append((s, hh, mm, min(hits)[1]))
    if not found:
        return None
    first = found[0]
    near = [x for x in found if x[0] - first[0] < 120]       # o mesmo trecho
    # Preferência: Brasília escrita > hora de Nova York (é a que o mercado usa; quando o texto
    # se contradiz — Lundin 3Q26: "7:00 AM PCT | 9:00 AM EST" — a de NY é a certa) > a primeira.
    for zona in ("America/Sao_Paulo", "America/New_York"):
        for s, hh, mm, z in near:
            if z == zona:
                return hh, mm, z
    return first[1], first[2], first[3]


def to_brt(d: dt.date, hh: int, mm: int, zone: str) -> tuple[dt.date, str]:
    """Hora local de `zone` na data d → (data, 'HH:MM') em Brasília."""
    local = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=ZoneInfo(zone))
    b = local.astimezone(BRT)
    return b.date(), b.strftime("%H:%M")


# ═══════════════════════ trimestre ═══════════════════════════════════════════

_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4,
        "primer": 1, "segundo": 2, "tercer": 3, "cuarto": 4}
_RX_Q = [
    re.compile(r"\b(first|second|third|fourth|1st|2nd|3rd|4th|primer|segundo|tercer|cuarto)\s+"
               r"(?:quarter|trimestre)(?:\s*(?:&|and|y)\s*(?:full[\s-]year|fy|first\s+\w+\s+months"
               r"|first\s+half)[\w\s]*?)?(?:\s+(?:of\s+|del?\s+)?(\d{4}))?", re.I),
    re.compile(r"\bQ([1-4])[\s-]*(\d{4}|\d{2})?\b"),
    re.compile(r"\b([1-4])\s*[QT][\s-]*(\d{4}|\d{2})\b"),
]


def period_from(text: str, ref: dt.date | None = None) -> str | None:
    """'Third Quarter 2026' / 'Q3 2026' / '3Q-2026' / '4th Quarter & FY 2026' / 'Tercer Trimestre del
    2026' / '3T26' → '3Q26'. Sem ano: o do resultado (o 4º tri sai no começo do ano seguinte)."""
    for rx in _RX_Q:
        m = rx.search(text or "")
        if not m:
            continue
        g1 = m.group(1).lower()
        q = _ORD.get(g1) or int(g1)
        y = m.group(2)
        if y:
            yy = int(y) % 100
        elif ref:
            yy = (ref.year - 1 if (q == 4 and ref.month <= 5) else ref.year) % 100
        else:
            continue
        return f"{q}Q{yy:02d}"
    return None


# ═══════════════════════ leitura das fontes ══════════════════════════════════
# Cada leitor devolve uma lista de "achados":
#   {ticker, kind: call|earn|agm|event, period, date, time(BRT|None), title?, note, link,
#    key (estável por fonte), src, structured (bool: fonte-calendário)}

def _dates_after(text: str, pos: int, filed: dt.date, span: int = 170):
    out = []
    seg = text[pos:pos + span]
    for d, s, e in cvm.find_dates(seg, filed.year):
        # sem ano escrito e antes do documento → ano seguinte ("January 28" num aviso de dezembro).
        # Com ano escrito, data antes do documento é passado e sai (convite velho na home).
        if d < filed and not re.search(r"\d{4}", seg[s:e]):
            d = d.replace(year=d.year + 1)
        if d >= filed:
            out.append((d, pos + s, pos + e))
    return sorted(out, key=lambda x: x[1])


_KW_CALL = re.compile(r"conference call|webcast|earnings call|results call|conferencia telef", re.I)
_KW_REL = re.compile(r"\b(?:release|publish|issue|report|announce)\w*\b", re.I)
_TIMING = re.compile(r"(before|after)\s+(?:the\s+)?market\s+(open|close)", re.I)


def parse_results_notice(text: str, filed: dt.date) -> dict:
    """Comunicado "vai divulgar resultados / fazer a call" → {period, call:(d,t), release:(d,nota)}."""
    out = {"period": None, "call": None, "release": None}
    for m in _KW_REL.finditer(text):
        ds = _dates_after(text, m.end(), filed, span=200)
        if ds and re.search(r"result", text[m.start():ds[0][1] + 60], re.I):
            d = ds[0][0]
            tm = _TIMING.search(text[max(0, ds[0][1] - 80):ds[0][2] + 60]) or _TIMING.search(text[:900])
            out["release"] = (d, f"{tm.group(1).lower()} market {tm.group(2).lower()}" if tm else None)
            break
    for m in _KW_CALL.finditer(text):
        # "followed by an investor conference call the same day at 5:00 pm Eastern Time (Friday,
        # October 30, 8:00 am Australian Eastern Time)" — Capstone 3Q26: a data seguinte é a da
        # Austrália; a call é no dia do resultado.
        if out["release"] and re.match(r"[^.]{0,40}\b(?:the )?same (?:day|evening)\b", text[m.end():]):
            out["call"] = _with_time(text, out["release"][0], m.end())
            break
        ds = _dates_after(text, m.end(), filed)
        if ds:
            d, _s, e = ds[0]
            out["call"] = _with_time(text, d, e)
            break
    out["period"] = period_from(text, (out["release"] or out["call"] or (filed,))[0])
    return out


def _with_time(text: str, d: dt.date, pos: int, span: int = 260) -> tuple[dt.date, str | None]:
    """Data do evento + a hora COM fuso que vier logo depois dela (até `span` caracteres),
    já em Brasília. Sem hora com fuso por perto → (d, None)."""
    t = find_time(text[pos:pos + span])
    return to_brt(d, *t) if t else (d, None)


def _pos_of(text: str, d: dt.date, filed: dt.date) -> int:
    for d2, _s, e in cvm.find_dates(text, filed.year):
        if d2 == d or (d2.month, d2.day) == (d.month, d.day):
            return e
    return 0


def _tmx_post(query: str, variables: dict) -> dict:
    r = requests.post("https://app-money.tmx.com/graphql", json={"query": query, "variables": variables},
                      headers={**UA, "Content-Type": "application/json"}, timeout=30)
    r.raise_for_status()
    return (r.json() or {}).get("data") or {}


_TMX_LIST = ("query n($symbol: String!, $page: Int!, $limit: Int!, $locale: String!) "
             "{ news: getNewsForSymbol(symbol: $symbol, page: $page, limit: $limit, locale: $locale) "
             "{ headline datetime newsid } }")
_TMX_STORY = "query s($id: String!) { s: getNewsStoryById(newsid: $id) { headline story } }"
_TMX_EVENT = re.compile(r"\bto (?:host|hold|release|report)\b|conference call|webcast details|call details|"
                        r"investor day|capital markets day|annual (?:general )?meeting|date of annual|"
                        r"investor (?:event|webinar|tour)|site (?:visit|tour)|results call", re.I)
_TMX_SKIP = re.compile(r"voting results|results of (?:the )?(?:annual )?meeting|highlights|reports? on voting", re.I)
_AGM = re.compile(r"annual (?:general )?meeting|\bAGM\b|asamblea|annual shareholders", re.I)


def read_tmx(today: dt.date) -> tuple[list, list]:
    found, unread = [], []
    for sym, ticker in TMX.items():
        try:
            items = _tmx_post(_TMX_LIST, {"symbol": sym, "page": 1, "limit": 40, "locale": "en"}).get("news") or []
        except Exception as e:
            print(f"{LOG} TMX {sym}: falhou ({e})")
            continue
        seen = set()
        for it in items:
            head = cvm._clean(it.get("headline"))
            filed = dt.date.fromisoformat((it.get("datetime") or "1900-01-01")[:10])
            if filed < today - dt.timedelta(days=LOOKBACK_DAYS) or filed > today:
                continue
            if not _TMX_EVENT.search(head) or _TMX_SKIP.search(head):
                continue
            k = re.sub(r"[^a-z0-9]+", " ", head.lower())[:80]
            if k in seen:                                   # mesmo release por 2 newswires
                continue
            seen.add(k)
            try:
                st = _tmx_post(_TMX_STORY, {"id": str(it["newsid"])}).get("s") or {}
            except Exception as e:
                print(f"{LOG} TMX {sym} {it.get('newsid')}: texto falhou ({e})")
                continue
            text = head + ". " + _txt(st.get("story") or "")
            link = f"https://money.tmx.com/en/quote/{sym}/news/{it['newsid']}"
            got = notice_findings(ticker, head, text, filed, link, f"tmx:{it['newsid']}")
            if got:
                found += got
            elif filed >= today - dt.timedelta(days=10):        # só aviso recente vira e-mail
                unread.append((ticker, head, link))
    return found, unread


def notice_findings(ticker, head, text, filed, link, key) -> list:
    """Um comunicado em texto (TMX, ASX, Grupo México, Southern) → achados."""
    out = []
    is_results = bool(re.search(r"result|earnings|quarter|trimestre", head, re.I)) or \
        bool(_KW_CALL.search(head))
    if _AGM.search(head):
        # "its Annual Meeting will be held on Thursday, May 7, 2026 at 1:30 p.m. Vancouver time":
        # a 1ª data DEPOIS do documento logo após uma menção à assembleia (a do cabeçalho
        # "VANCOUVER, April 1, 2026" é a data do próprio comunicado e fica de fora).
        for m in _AGM.finditer(text):
            ds = [x for x in _dates_after(text, m.end(), filed, span=200) if x[0] > filed]
            if ds:
                dd, hhmm = _with_time(text, ds[0][0], ds[0][2])
                out.append({"ticker": ticker, "kind": "agm", "period": None, "date": dd, "time": hhmm,
                            "note": "Annual meeting of shareholders", "link": link, "key": key + ":agm"})
                break
    if is_results:
        r = parse_results_notice(text, filed)
        if r["period"]:
            if r["call"]:
                out.append({"ticker": ticker, "kind": "call", "period": r["period"], "date": r["call"][0],
                            "time": r["call"][1], "note": "", "link": link, "key": key + ":call"})
            if r["release"]:
                out.append({"ticker": ticker, "kind": "earn", "period": r["period"],
                            "date": r["release"][0], "time": None,
                            "note": (f"Results release ({r['release'][1]})." if r["release"][1] else ""),
                            "link": link, "key": key + ":earn"})
    if not out and not is_results:
        ev = cvm.extract_event(text, filed)
        if ev:
            d, hhmm = _with_time(text, ev["date"], _pos_of(text, ev["date"], filed))
            out.append({"ticker": ticker, "kind": "agm" if _AGM.search(head) else "event",
                        "period": None, "date": d, "time": hhmm,
                        "title": event_title(head, ticker), "note": ev["sentence"], "link": link,
                        "key": key + ":event"})
    for o in out:
        o.update(src=key.split(":")[0], structured=False, filed=filed)
    return out


def event_title(head: str, ticker: str) -> str:
    h = cvm._clean(head)
    if h.isupper():
        h = h.title()
    name = TMX_NAMES.get(ticker, "")
    for w in filter(None, [name, name.split(" ")[0] if name else "", short(ticker)]):
        h = re.sub(rf"^\s*{re.escape(w)}\b[\s:,-]*", "", h, flags=re.I)
    h = re.sub(r"^(?:is\s+)?(?:pleased\s+to\s+)?(?:to\s+host|to\s+hold|announces|will\s+host|hosts|"
               r"provides|invites\s+you\s+to)\s+(?:its\s+|the\s+)?", "", h, flags=re.I)
    h = h.strip(" -–:")
    return (h[:1].upper() + h[1:])[:90] if h else "Corporate event"


# ── MZ (Ternium, Copec) ─────────────────────────────────────────────────────

_MZ_SKIP = re.compile(r"quiet period|blackout|dividend|record date|ex-?div|summary of|filing of", re.I)


def read_mz(today: dt.date) -> tuple[list, list, set]:
    found, ok = [], set()
    for ticker, cid in MZ.items():
        try:
            r = requests.get(f"https://api.mziq.com/mzevents/events/calendar/{cid}/en", headers=UA, timeout=30)
            r.raise_for_status()
            rows = r.json()
            ok.add(ticker)
        except Exception as e:
            print(f"{LOG} MZ {ticker}: falhou ({e})")
            continue
        found += mz_findings(ticker, rows, today)
    return found, [], ok


def mz_findings(ticker: str, rows: list, today: dt.date) -> list:
    """Linhas do calendário MZ ({data 'MM/DD/YYYY', descricao, type, detalhes}) → achados."""
    found = []
    for row in rows:
        desc = cvm._clean(row.get("descricao"))
        try:
            d = dt.datetime.strptime(row.get("data") or "", "%m/%d/%Y").date()
        except ValueError:
            continue
        if d < today or _MZ_SKIP.search(desc):
            continue
        typ = (row.get("type") or "").lower()
        t = find_time(desc)
        dd, hhmm = to_brt(d, *t) if t else (d, None)
        per = period_from(desc, d)
        link = MZ_LINK[ticker]
        m = re.search(r'href="([^"]+)"', row.get("detalhes") or "")
        if m:
            link = m.group(1)
        if per and (typ == "webcast" or _KW_CALL.search(desc) or re.search(r"\bcall\b", desc, re.I)):
            kind = "call"
        elif per and (typ.startswith("divulgacao") or re.search(r"result|release", desc, re.I)):
            kind = "earn"
        elif _AGM.search(desc):
            kind = "agm"
        else:
            kind = "event"
        note = desc + (f" ({re.search(r'after|before', desc, re.I).group(0).lower()} market)"
                       if kind == "earn" and re.search(r"after|before", desc, re.I) else "")
        found.append({"ticker": ticker, "kind": kind, "period": per if kind in ("call", "earn") else None,
                      "date": dd, "time": hhmm, "title": desc[:80], "note": note, "link": link,
                      "key": f"mz:{kind}:{per or d.isoformat()}", "src": "mz", "structured": True,
                      "filed": today})
    return found


# ── CMPC (Strapi) ───────────────────────────────────────────────────────────

def read_cmpc(today: dt.date) -> tuple[list, list, set]:
    found = []
    try:
        r = requests.get(CMPC_API, params={"sort": "start_date:desc", "pagination[pageSize]": 40,
                                           "locale": "en"}, headers=UA, timeout=30)
        r.raise_for_status()
        rows = (r.json() or {}).get("data") or []
    except Exception as e:
        print(f"{LOG} CMPC: falhou ({e})")
        return [], [], set()
    return cmpc_findings(rows, today), [], {"CMPC.SN"}


def cmpc_findings(rows: list, today: dt.date) -> list:
    """Eventos do site de RI da CMPC (Strapi: name, type, start_date em UTC) → achados."""
    found = []
    for row in rows:
        try:
            st = dt.datetime.fromisoformat((row.get("start_date") or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        b = st.astimezone(BRT)
        if b.date() < today:
            continue
        name = cvm._clean(row.get("name"))
        per = period_from(name, b.date())
        timed = not (st.hour == 0 and st.minute == 0)
        typ = (row.get("type") or "").lower()
        if per and (typ == "results" or re.search(r"release", name, re.I)):
            kind = "earn"        # "4Q26 Earnings Release" (type Results), depois do fechamento
        elif per and re.search(r"presentation|conference|call|webcast", f"{name} {typ}", re.I):
            kind = "call"        # "3Q26 Earnings Presentation" (type Conference call)
        else:
            kind = "agm" if _AGM.search(name) else "event"
        loc = row.get("location") or ""
        note = name + (f" ({b.strftime('%H:%M')} Brasília)" if kind == "earn" and timed else "")
        found.append({"ticker": "CMPC.SN", "kind": kind, "period": per if kind in ("call", "earn") else None,
                      "date": b.date(), "time": b.strftime("%H:%M") if (timed and kind != "earn") else None,
                      "title": name, "note": note, "link": loc if loc.startswith("http") else "https://ir.cmpc.com/",
                      "key": f"cmpc:{row.get('documentId') or row.get('id')}", "src": "cmpc",
                      "structured": True, "filed": today})
    return found


# ── Southern Copper (WordPress) ─────────────────────────────────────────────

def read_scco(today: dt.date) -> tuple[list, list]:
    found, unread = [], []
    try:
        r = requests.get(SCCO_API, params={"per_page": 15, "_fields": "date,slug,title,content,link"},
                         headers=UA, timeout=30)
        r.raise_for_status()
        posts = r.json()
    except Exception as e:
        print(f"{LOG} SCCO: falhou ({e})")
        return [], []
    for p in posts:
        title = cvm._clean(html.unescape((p.get("title") or {}).get("rendered") or ""))
        filed = dt.date.fromisoformat((p.get("date") or "1900-01-01")[:10])
        if not re.search(r"conference call .*details", title, re.I) or filed > today:
            continue
        text = title + ". " + _txt((p.get("content") or {}).get("rendered") or "")
        got = notice_findings("SCCO", title, text, filed, p.get("link") or "", f"scco:{p.get('slug')}")
        got = [g for g in got if g["kind"] == "call"]
        if got:
            found += got
        elif filed >= today - dt.timedelta(days=10):
            unread.append(("SCCO", title, p.get("link")))
    return found, unread


# ── Grupo México (PDF do convite na home) ───────────────────────────────────

def read_gmex(today: dt.date) -> tuple[list, list]:
    import pypdf
    found, unread = [], []
    try:
        home = requests.get(GMEX_HOME, headers=UA, timeout=30).text
    except Exception as e:
        print(f"{LOG} GMEX: falhou ({e})")
        return [], []
    for href in sorted(set(re.findall(r'href="([^"]+\.pdf)"', home, re.I))):
        if not re.search(r"invitaci|invitation|conferencia|conference", html.unescape(href), re.I):
            continue
        url = requests.compat.urljoin(GMEX_HOME, html.unescape(href))
        try:
            b = requests.get(url, headers=UA, timeout=60).content
            text = "\n".join((pg.extract_text() or "") for pg in pypdf.PdfReader(io.BytesIO(b)).pages)
        except Exception as e:
            print(f"{LOG} GMEX: PDF falhou ({e})")
            continue
        text = re.sub(r"\s+", " ", text)
        name = re.sub(r"[^A-Za-z0-9]+", "_", url.rsplit("/", 1)[-1])
        got = notice_findings("GMEXICOB.MX", "Conferencia telefónica resultados " + url.rsplit("/", 1)[-1],
                              text, today - dt.timedelta(days=1), url, f"gmex:{name}")
        got = [g for g in got if g["kind"] == "call"]
        found += got
        # convite que fica na home depois da call (data já passada) não é "ilegível"
        if not got and not cvm.find_dates(text, today.year):
            unread.append(("GMEXICOB.MX", url.rsplit("/", 1)[-1], url))
    return found, unread


# ── Viridis (ASX) ───────────────────────────────────────────────────────────

_ASX_EVENT = re.compile(r"notice of (?:annual )?general meeting|annual general meeting details|webinar|"
                        r"investor (?:day|briefing|call)|conference call|site (?:visit|tour)", re.I)


def read_asx(today: dt.date) -> tuple[list, list]:
    import pypdf
    found, unread = [], []
    for ticker, xid in ASX.items():
        try:
            r = requests.get(ASX_API, params={"xids": xid, "itemsPerPage": 50}, headers=UA, timeout=30)
            r.raise_for_status()
            items = ((r.json() or {}).get("data") or {}).get("items") or []
        except Exception as e:
            print(f"{LOG} ASX {ticker}: falhou ({e})")
            continue
        for it in items:
            head = cvm._clean(it.get("headline"))
            filed = dt.date.fromisoformat((it.get("date") or "1900-01-01")[:10])
            if filed < today - dt.timedelta(days=LOOKBACK_DAYS) or filed > today:
                continue
            if not _ASX_EVENT.search(head) or re.search(r"presentation\b(?!\s+day)", head, re.I):
                continue
            url = ASX_PDF.format(key=it.get("documentKey") or "")
            try:
                b = requests.get(url, headers=UA, timeout=60).content
                text = re.sub(r"\s+", " ", "\n".join((pg.extract_text() or "")
                                                    for pg in pypdf.PdfReader(io.BytesIO(b)).pages[:4]))
            except Exception as e:
                print(f"{LOG} ASX {ticker}: PDF falhou ({e})")
                continue
            if _AGM.search(head) or re.search(r"general meeting", head, re.I):
                head = "Annual General Meeting"
            got = notice_findings(ticker, head, head + ". " + text, filed, url,
                                  f"asx:{it.get('documentKey')}")
            if got:
                found += got
            elif filed >= today - dt.timedelta(days=10):
                unread.append((ticker, head, url))
    return found, unread


# ═══════════════════════ Supabase ════════════════════════════════════════════

def _hdr(extra=None):
    h = {"apikey": SERVICE, "Authorization": f"Bearer {SERVICE}", "Content-Type": "application/json"}
    h.update(extra or {})
    return h


def _get(path, params=""):
    try:
        r = requests.get(f"{SUPA}/rest/v1/{path}?{params}", headers=_hdr(), timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"{LOG} leitura '{path}' falhou ({e}).")
        return None


def push(rows):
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


def hide(ev_id):
    try:
        requests.patch(f"{SUPA}/rest/v1/exec_calendar_events?id=eq.{ev_id}",
                       headers=_hdr({"Prefer": "return=minimal"}), data=json.dumps({"is_visible": False}),
                       timeout=30)
    except Exception as e:
        print(f"{LOG} não consegui ocultar {ev_id} ({e}).")


# ═══════════════════════ montar ══════════════════════════════════════════════

_Q_IN_TITLE = re.compile(r"\|\s*([1-4]Q\d{2})\b", re.I)


def plan(found: list, existing: list, cats: dict, today: dt.date, hidden: bool, structured_ok: set):
    """achados → (novos, atualizar, ocultar, divergências)."""
    new, upd, retire, diverge, seen = [], [], [], [], set()
    mine = {e.get("external_id"): e for e in existing if e.get("source") == SOURCE_TAG}

    def manual(ticker, cat, per=None, date=None):
        out = []
        for e in existing:
            if e.get("source") or e.get("company") != ticker or e.get("category_id") != cat:
                continue
            m = _Q_IN_TITLE.search(e.get("title") or "")
            if per and m and m.group(1).upper() == per:
                out.append(e)
            elif date and e.get("start_date") == date:
                out.append(e)
        return out

    # um evento por (empresa, tipo, trimestre/data): calendário estruturado ganha do comunicado
    best: dict = {}
    for f in sorted(found, key=lambda f: (not f["structured"], f.get("time") is None)):
        k = (f["ticker"], f["kind"], f["period"] or f["date"].isoformat())
        best.setdefault(k, f)

    for (ticker, kind, ident), f in best.items():
        d = f["date"]
        if d < today:
            continue
        if kind == "call":
            ext, cat = f"{ticker}:call:{f['period']}", cats["call"]
            title = f"{short(ticker)} | {f['period']} Conference Call"
        elif kind == "earn":
            ext, cat = f"{ticker}:earn:{f['period']}", cats["earn"]
            title = f"{short(ticker)} | {f['period']} Earnings Release"
        elif kind == "agm":
            ext, cat = f"{ticker}:agm:{d.year}", cats["pub"]
            title = f"{short(ticker)} | Annual Shareholders' Meeting (AGM)"
        else:
            ext, cat = f"{ticker}:event:{d.isoformat()}", cats["pub"]
            title = f"{short(ticker)} | {f.get('title') or 'Corporate event'}"
        if not cat:
            continue
        seen.add(ext)
        m0 = mine.get(ext)
        if m0 and m0.get("locked"):
            continue
        man = manual(ticker, cat, per=f["period"]) if kind in ("call", "earn") else \
            manual(ticker, cat, date=d.isoformat())
        if kind in ("event", "agm") and not man:     # algo seu nesse dia em qualquer categoria
            man = [e for e in existing if not e.get("source") and e.get("company") == ticker
                   and e.get("start_date") == d.isoformat()]
        if man:
            if kind in ("call", "earn") and (man[0].get("start_date") != d.isoformat()):
                diverge.append((short(ticker), f"{f['period']} {kind}", man[0].get("start_date"),
                                d.isoformat(), f["link"]))
            if m0 and m0.get("is_visible"):
                retire.append(m0)
            continue
        src_name = {"tmx": "TMX Money (company news release)", "mz": "company IR calendar",
                    "cmpc": "company IR calendar", "scco": "company website",
                    "gmex": "company website (call invitation)", "asx": "ASX announcement"}[f["src"]]
        desc = (f["note"] + "\n\n" if f.get("note") else "") + \
            ("Time converted to Brasília. " if f.get("time") else "") + f"Source: {src_name}."
        base = {"title": title, "category_id": cat, "start_date": d.isoformat(),
                "all_day": f.get("time") is None, "start_time": f.get("time"), "company": ticker,
                "description": desc.strip(), "links": [{"label": "Source", "url": f["link"]}],
                "source": SOURCE_TAG, "external_id": ext}
        if m0:
            if (m0.get("start_date"), (m0.get("start_time") or "")[:5] or None) != (d.isoformat(), f.get("time")) \
                    or m0.get("title") != title:
                upd.append(base)
        else:
            new.append({**base, "is_visible": not hidden})

    # fonte-calendário (MZ, CMPC) que respondeu: o que era dela e sumiu → sai
    for e in existing:
        if e.get("source") != SOURCE_TAG or not e.get("is_visible") or e.get("locked"):
            continue
        if e.get("company") in structured_ok and e.get("external_id") not in seen \
                and (e.get("start_date") or "") >= today.isoformat() \
                and (e.get("description") or "").endswith("company IR calendar."):
            retire.append(e)
    return new, upd, retire, diverge


# ═══════════════════════ orquestração ════════════════════════════════════════

def _mail(kind, subject, body, period):
    if not notify:
        print(f"{LOG} (sem notify) {subject}")
        return
    try:
        notify.once(SOURCE_KEY, period, kind, subject, body)
    except Exception as e:
        print(f"{LOG} e-mail falhou (ignorado): {e}")


def _signal(**kv):
    path = os.environ.get("GITHUB_ENV")
    if path:
        try:
            with open(path, "a", encoding="utf-8") as f:
                for k, v in kv.items():
                    f.write(f"{k}={v}\n")
        except Exception:
            pass


def collect(today: dt.date):
    found, unread, structured_ok = [], [], set()
    for fn in (read_tmx, read_scco, read_gmex, read_asx):
        try:
            f, u = fn(today)
            found += f
            unread += u
        except Exception as e:
            print(f"{LOG} {fn.__name__} quebrou ({e}) — sigo com as outras fontes.")
    for fn in (read_mz, read_cmpc):
        try:
            f, u, ok = fn(today)
            found += f
            unread += u
            structured_ok |= ok
        except Exception as e:
            print(f"{LOG} {fn.__name__} quebrou ({e}) — sigo com as outras fontes.")
    return found, unread, structured_ok


def main():
    ap = argparse.ArgumentParser(description="Eventos das estrangeiras → Executive Calendar")
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--hidden", action="store_true")
    ap.add_argument("--today")
    a = ap.parse_args()
    write = a.update and not a.dry_run
    a.hidden = a.hidden or os.environ.get("FOREIGN_HIDDEN", "").lower() == "true"
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(BRT).date()
    _signal(FOREIGN_NEW_DATA="false")
    if not SUPA or not SERVICE:
        print(f"{LOG} faltam SUPABASE_URL/SUPABASE_SERVICE_KEY — nada a fazer.")
        return

    found, unread, structured_ok = collect(today)
    print(f"{LOG} {len(found)} achado(s) nas fontes · {len(unread)} sem data legível")
    fp = hashlib.sha256(json.dumps(sorted(
        f"{f['ticker']}|{f['kind']}|{f['period']}|{f['date']}|{f.get('time')}" for f in found)).encode()
    ).hexdigest()[:16] + f"|{today}"
    prev = (_get("update_log", f"select=detail&source=eq.{SOURCE_KEY}&method=eq.fingerprint"
                               "&order=id.desc&limit=1") or [{}])
    if not (a.force or a.dry_run) and prev and prev[0].get("detail") == fp:
        print(f"{LOG} nada novo desde a última rodada.")
        return

    rows = _get("exec_calendar_categories", "select=id,kind")
    if rows is None:
        return
    by = {r.get("kind"): r["id"] for r in rows if r.get("kind")}
    cats = {"earn": by.get("earnings"), "call": by.get("conf_call"), "pub": by.get("company_public")}
    existing = _get("exec_calendar_events",
                    "select=id,title,company,category_id,start_date,start_time,description,source,"
                    "external_id,is_visible,locked&company=not.is.null")
    if existing is None:
        print(f"{LOG} não consegui ler os eventos atuais — abortando sem gravar.")
        return
    new, upd, retire, diverge = plan(found, existing, cats, today, a.hidden, structured_ok)

    print(f"\n  == hoje {today} ==")
    for n in sorted(new, key=lambda x: (x["start_date"], x["title"])):
        print(f"    + {n['start_date']} {(n.get('start_time') or 'dia todo'):>8}  {n['title']}"
              + ("  (oculto)" if not n["is_visible"] else ""))
    for u in upd:
        print(f"    ~ {u['start_date']} {(u.get('start_time') or 'dia todo'):>8}  {u['title']} (mudou)")
    for e in retire:
        print(f"    - ocultar: {e.get('title')} ({e.get('start_date')})")
    for t, p, meu, eles, _l in diverge:
        print(f"    ! {t} {p}: você tem {meu}, a empresa diz {eles} (não mexi)")
    for t, h, l in unread:
        print(f"    ? {short(t)}: '{h}' — sem data legível")
    if not (new or upd or retire or diverge):
        print("    (nada a fazer)")
    if not write:
        print(f"\n{LOG} sem --update (ou com --dry-run): nada foi gravado.")
        return

    timed = [n for n in new if not n["all_day"]]
    allday = [{k: v for k, v in n.items() if k != "start_time"} for n in new if n["all_day"]]
    n_new = push(timed) + push(allday)
    upd_t = [u for u in upd if not u["all_day"]]
    upd_d = [{**u, "start_time": None} for u in upd if u["all_day"]]
    n_upd = push(upd_t) + push(upd_d)
    for e in {e["id"]: e for e in retire}.values():
        hide(e["id"])
    try:
        requests.post(f"{SUPA}/rest/v1/update_log", headers=_hdr({"Prefer": "return=minimal"}),
                      data=json.dumps({"source": SOURCE_KEY, "method": "fingerprint", "detail": fp}),
                      timeout=20)
    except Exception:
        pass
    print(f"{LOG} {n_new} novo(s), {n_upd} atualizado(s), {len(retire)} ocultado(s).")

    if n_new or n_upd or retire:
        linhas = [f"  + {n['start_date']} {n.get('start_time') or ''}  {n['title']}" for n in new]
        linhas += [f"  ~ {u['start_date']} {u.get('start_time') or ''}  {u['title']} (mudou)" for u in upd]
        linhas += [f"  - saiu: {e.get('title')} ({e.get('start_date')})" for e in retire]
        _mail("new_data", f"Estrangeiras — calendário de eventos: {n_new} novo(s)",
              "O robô leu os sites/comunicados das empresas estrangeiras e mexeu no calendário "
              "(horários já em Brasília):\n\n" + "\n".join(linhas), period=fp)
    for t, p, meu, eles, link in diverge:
        _mail("divergence", f"Estrangeiras — {t} {p}: data diferente da sua",
              f"{t} {p}: você tem {meu}; a empresa diz {eles}.\n{link}\nNão mexi no seu evento.",
              period=f"{t}|{p}|{eles}")
    _signal(FOREIGN_NEW_DATA="true" if (n_new or n_upd or retire) else "false")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"{LOG} erro inesperado (ignorado): {e}")
    sys.exit(0)
