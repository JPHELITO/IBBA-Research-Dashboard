#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cvm_enet.py — o LEITOR DO DIA da espinha (Company Hub, etapa 2; PLANO 20.2).

O zip de dados abertos da CVM só é regerado aos domingos (até 7 dias de atraso). No dia da entrega o MESMO
formulário já está no sistema da CVM (ENET): a lista de documentos estruturados da B3 diz a hora, a versão e o
número do documento (NSD), e o pacote do ENET traz o XML com as mesmas contas (código + rótulo + valor em R$ mil).
Este módulo transforma o pacote numa "fonte" IGUAL à do company_spine.ler_zip — daí para a frente são as mesmas
funções (trimestre isolado, regra do lucro, conferências), e o zip de domingo tem de confirmar conta a conta
(`--conferir`).

O que ele NÃO faz: histórico (o pacote antigo tem outro formato; o histórico vem do zip anual) e gravar no banco.
Não contorna bloqueio: resposta que não é um zip (serviço ocupado, página de erro) = "indisponível agora".

Arquivo baixado = dado NÃO confiável:
  · o pacote só é aceito se o CNPJ dentro do XML for o da empresa pedida (e, quando se sabe, a data de referência e
    a versão);
  · moeda/escala diferentes de real/mil → recusa (não adivinha escala);
  · número em formato que não seja um dos conhecidos → recusa (ver `_valor`: o MESMO sistema grava "416186000",
    "7.765.000" e "423961000,0000000000" conforme a entrega — medido nos pacotes de 2026);
  · XML lido por expressão regular (nenhum interpretador de XML, nenhuma entidade externa), com teto de tamanho;
  · cada pacote fica na SUA pasta (<cache>/<NSD>/pacote.zip) e nada dele é executado.

Modos:
  python _shared/cvm_enet.py --lista vale [2026]                     # as entregas que a B3 mostra
  python _shared/cvm_enet.py --conferir --cache ZIPS --enet PASTA     # pacote do dia × zip de dados abertos
                             [--empresas vale suzano] [--todas] [--json ARQ]
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import quarterly as Q  # noqa: E402
import company_spine as S  # noqa: E402

B3_LISTA = ("https://sistemaswebb3-listados.b3.com.br/listedCompaniesProxy/CompanyCall/"
            "GetListStructuredReports/")
ENET_PACOTE = ("https://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx"
               "?CodigoInstituicao=1&NumeroSequencialDocumento=")
UA = {"User-Agent": "research-dashboard"}        # genérico: nenhum dado de quem roda
PAUSA = 1.5                                      # segundos entre pedidos (um de cada vez, sem rajada)
TETO_XML = 400 * 1024 * 1024
TETO_PACOTE = 300 * 1024 * 1024
DIAS_RECENTES = 45                               # "do dia" = entregue há pouco; o resto é assunto do zip semanal


class Indisponivel(Exception):
    """O serviço não devolveu o que foi pedido (ocupado, fora do ar, página de erro). Tentar mais tarde."""


class PacoteRecusado(Exception):
    """O pacote não é o esperado (outra companhia, outra data/versão, escala desconhecida, formato antigo)."""


# ───────────────────────────── rede ─────────────────────────────

_ultimo_pedido = [0.0]


def _buscar(url: str, timeout: int = 240) -> bytes:
    """GET simples, um de cada vez, com pausa. Sem cookies, sem cabeçalho além do User-Agent genérico."""
    import requests
    falta = PAUSA - (time.time() - _ultimo_pedido[0])
    if falta > 0:
        time.sleep(falta)
    try:
        r = requests.get(url, headers=UA, timeout=(20, timeout))
    except requests.RequestException as e:
        raise Indisponivel(f"sem resposta ({type(e).__name__})") from e
    finally:
        _ultimo_pedido[0] = time.time()
    if r.status_code != 200:
        raise Indisponivel(f"HTTP {r.status_code}")
    return r.content


def listar(codigo_cvm: str, ano: int, buscar=None) -> list[dict]:
    """As entregas ITR/DFP que a B3 mostra para a companhia no ano (só a versão ativa de cada documento).
    → [{doc, refer, version, delivery, received_at, nsd, link}], mais recente primeiro (hora de Brasília)."""
    p = json.dumps({"codeCVM": str(int(codigo_cvm)), "language": "pt-br", "status": True, "year": int(ano)},
                   separators=(",", ":"))
    bruto = (buscar or _buscar)(B3_LISTA + base64.b64encode(p.encode()).decode())
    try:
        d = json.loads(bruto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise Indisponivel("a lista da B3 não veio em JSON") from e
    if not isinstance(d, dict):
        raise Indisponivel("a lista da B3 veio em formato inesperado")
    out = []
    for doc, k in (("ITR", "itr"), ("DFP", "dfp")):
        for it in d.get(k) or []:
            m = re.search(r"NSD=(\d+)", str(it.get("urlSearch") or ""))
            refer = str(it.get("dateTimeReference") or "")[:10]
            try:
                dt.date.fromisoformat(refer)
                versao = int(it.get("version"))
            except (TypeError, ValueError):
                continue
            if not m:
                continue
            out.append({"doc": doc, "refer": refer, "version": versao, "delivery": str(it.get("delivery") or ""),
                        "received_at": str(it.get("deliveryDateTime") or "")[:19], "nsd": m.group(1),
                        "link": "https://www.rad.cvm.gov.br/ENETWEB/frmNBC.aspx?NSD=" + m.group(1)})
    return sorted(out, key=lambda e: (e["received_at"], e["refer"]), reverse=True)


def baixar_pacote(nsd: str, cache: str, buscar=None, tentativas: int = 3, esperas=(20, 45, 90)) -> str:
    """→ <cache>/<nsd>/pacote.zip. Baixa só se ainda não tem. Resposta que não é zip NÃO é guardada; o serviço da
    CVM responde "too busy" às vezes — espera e tenta de novo, poucas vezes."""
    if not re.fullmatch(r"\d{1,12}", str(nsd)):
        raise PacoteRecusado(f"NSD inválido: {nsd!r}")
    pasta = os.path.join(cache, str(nsd))
    destino = os.path.join(pasta, "pacote.zip")
    if os.path.exists(destino) and zipfile.is_zipfile(destino):
        return destino
    erro = "?"
    for i in range(max(1, tentativas)):
        if i:
            time.sleep(esperas[min(i - 1, len(esperas) - 1)])
        try:
            b = (buscar or _buscar)(ENET_PACOTE + str(nsd))
        except Indisponivel as e:
            erro = str(e)
            continue
        if b[:2] == b"PK" and len(b) <= TETO_PACOTE and zipfile.is_zipfile(io.BytesIO(b)):
            os.makedirs(pasta, exist_ok=True)
            tmp = destino + ".tmp"
            with open(tmp, "wb") as f:
                f.write(b)
            os.replace(tmp, destino)
            return destino
        erro = "resposta não é um zip: " + re.sub(r"\s+", " ", b[:160].decode("latin-1", "replace"))
    raise Indisponivel(f"pacote {nsd}: {erro}")


# ───────────────────────────── o XML do formulário ─────────────────────────────

_CAMPO = re.compile(r"<([A-Za-z0-9_]+)>([^<]*)</\1>")
_CONTA = re.compile(r"<Conta>(.*?)</Conta>", re.S)
_PDF = re.compile(r"<ImagemObjetoArquivoPdf>.*?</ImagemObjetoArquivoPdf>", re.S)
SECOES = {"bpa": "BalancoPatrimonialAtivo", "bpp": "BalancoPatrimonialPassivo", "dre": "DemonstracaoResultado",
          "dfc": "DemonstracaoFluxoCaixa", "dva": "DemonstracaoValorAdicionado"}
_COLS_ITR = {"TrimestreAtual": "tri", "AcumuladoExercicioAtual": "acum", "AcumuladoAtualExercicio": "acum",
             "TrimestreAnterior": "tri_ant", "AcumuladoExercicioAnterior": "acum_ant", "ExercicioAnterior": "fim_ant"}
# O DFP traz uma 3ª coluna (antepenúltimo exercício) que o zip de dados abertos NÃO publica: fica de fora, para o
# pacote do dia e o zip de domingo darem exatamente as mesmas janelas (medido: Vale e Aura preenchem, Irani não).
_COLS_DFP = {"UltimoExercicio": "ult", "PenultimoExercicio": "pen"}

_NUM_SIMPLES = re.compile(r"-?\d+(,\d+)?$")
_NUM_MILHAR = re.compile(r"-?\d{1,3}(\.\d{3})+(,\d+)?$")


def _valor(s: str) -> float | None:
    """Três formatos, conforme a entrega (e misturados no mesmo arquivo): "416186000" · "7.765.000" (ponto de
    milhar) · "423961000,0000000000" (vírgula decimal). Ponto que não separa grupos de 3 dígitos ("0.79") seria
    outra convenção: recusa em vez de adivinhar (um "825.161" lido como decimal sairia mil vezes menor)."""
    s = (s or "").strip()
    if not s:
        return None
    if _NUM_SIMPLES.match(s):
        return float(s.replace(",", "."))
    if _NUM_MILHAR.match(s):
        return float(s.replace(".", "").replace(",", "."))
    raise PacoteRecusado(f"número em formato inesperado: {s!r}")


def _campo(x: str, tag: str) -> str:
    m = re.search(rf"<{tag}>([^<]*)</{tag}>", x)
    return html.unescape(m.group(1)).strip() if m else ""


def _bloco(x: str, tag: str) -> str:
    i = x.find(f"<{tag}>")
    j = x.find(f"</{tag}>", i)
    return x[i + len(tag) + 2:j] if 0 <= i < j else ""


def _iso(br: str) -> str:
    try:
        return dt.datetime.strptime(br.strip()[:10], "%d/%m/%Y").date().isoformat()
    except ValueError:
        return ""


def _ano_antes(iso: str) -> str:
    if not iso:
        return ""
    d = dt.date.fromisoformat(iso)
    try:
        return d.replace(year=d.year - 1).isoformat()
    except ValueError:                                 # 29/02
        return d.replace(year=d.year - 1, day=28).isoformat()


def _janelas(x: str, doc: str) -> dict[str, tuple[str, str]]:
    """Nome da coluna → (início, fim) em ISO. Balanço usa só o fim."""
    c = lambda tag: _iso(_campo(x, tag))  # noqa: E731
    ref = c("DataReferencia")
    if doc == "ITR":
        qi, qf = c("DtInicioTrimestreAtual"), c("DtFimTrimestreAtual")
        ei, ai, af = (c("DtInicioExercicioSocialCurso"), c("DtInicioExercicioSocialAnterior"),
                      c("DtFimExercicioSocialAnterior"))
        return {"ref": ("", ref), "fim_ant": ("", af), "tri": (qi, qf), "acum": (ei, ref),
                "tri_ant": (_ano_antes(qi), _ano_antes(qf)), "acum_ant": (ai, _ano_antes(ref))}
    j = {"ref": ("", ref)}
    for nome, tag in (("ult", "UltimoExercicioSocial"), ("pen", "PenultimoExercicioSocial")):
        j[nome] = (c("DtInicio" + tag), c("DtFim" + tag))
    return j


def ler_xml(x: str, t: str, cnpj: str) -> dict:
    """O XML estruturado de UMA entrega → fonte (formato do company_spine.ler_zip), só o consolidado."""
    x = _PDF.sub("", x)
    raiz = re.search(r"<(Xml[A-Za-z]+)[\s>]", x[:600])
    if raiz and raiz.group(1) == "XmlInformacoesTrimestraisFinanceiras" and "<DadosITR>" in x:
        doc = "ITR"
    elif raiz and raiz.group(1) == "XmlDemonstracoesFinanceiras" and "<DadosDFP>" in x:
        doc = "DFP"
    else:
        raise PacoteRecusado("formato de XML desconhecido (pacote antigo? o histórico vem do zip anual)")
    so_digitos = lambda s: re.sub(r"\D", "", s or "")  # noqa: E731
    if so_digitos(_campo(x, "CnpjEmpresa")) != so_digitos(cnpj):
        raise PacoteRecusado(f"o pacote é de outra companhia (CNPJ {_campo(x, 'CnpjEmpresa')!r}, esperado {cnpj})")
    if (_campo(x, "Moeda"), _campo(x, "EscalaMoeda")) != ("1", "2"):
        raise PacoteRecusado(f"moeda/escala fora do padrão real/mil: Moeda={_campo(x, 'Moeda')!r} "
                             f"EscalaMoeda={_campo(x, 'EscalaMoeda')!r}")
    jan = _janelas(x, doc)
    ref = jan["ref"][1]
    if not ref:
        raise PacoteRecusado("XML sem data de referência")
    cons = _bloco(x, "DfConsolidadas")
    if not cons:
        raise PacoteRecusado("XML sem o bloco das demonstrações consolidadas")
    cols = _COLS_ITR if doc == "ITR" else _COLS_DFP
    f: dict = {"doc": doc, "ano": int(ref[:4]), "origem": "enet", "rot": {}, "escalas": {(t, "REAL", "MIL")},
               "so_individual": set(), "metodo": {}, "refer": ref,
               "version": int(_campo(x, "VersaoDocumento") or 1), "reason": _campo(x, "MotivoReapresentacao")}
    for chave in ("dre", "dfc_mi", "dfc_md", "bpa", "bpp", "dva"):
        f[chave], f["rot"][chave] = {}, {}
    for chave, tag in SECOES.items():
        sec = _bloco(cons, tag)
        posicao = chave in ("bpa", "bpp")
        destino = chave
        for bruto in _CONTA.findall(sec):
            campos = {k: html.unescape(v).strip() for k, v in _CAMPO.findall(bruto)}
            cd, rotulo = campos.get("CodigoConta", ""), campos.get("DescricaoConta", "")
            if not cd or (not rotulo and campos.get("ContaFixa") != "True"):
                continue                               # linha livre que a companhia não usou (sem rótulo)
            if chave == "dfc":
                destino = "dfc_md" if campos.get("Metodo", "").lower().startswith("dir") else "dfc_mi"
            for col, nome in cols.items():
                if col not in campos:
                    continue
                if posicao:
                    nome = "ref" if nome in ("tri", "ult") else nome
                ini, fim = jan.get(nome, ("", ""))
                val = _valor(campos[col])
                if val is None or not fim or (not posicao and not ini):
                    continue
                k = (t, "" if posicao else ini, fim)
                f[destino].setdefault(k, {})[cd] = val
                f["rot"][destino].setdefault(k, {})[cd] = rotulo
    if not f["dre"]:
        raise PacoteRecusado("consolidado sem demonstração do resultado")
    S.juntar_dfc(f)
    cap = _bloco(x, "ComposicaoCapital")
    total = Q._inteiro(_campo(_bloco(cap, "CaptalIntegralizado") or _bloco(cap, "CapitalIntegralizado"),
                              "QtdeTotalAcoes"))
    tes = Q._inteiro(_campo(_bloco(cap, "Tesouraria"), "QtdeTotalAcoes"))
    f["capital"] = {(t, ref): (total, tes)} if total else {}
    f["escala_acoes"] = _campo(x, "EscalaQtdAcoes")
    f["receb"], f["entregas"] = {}, []
    return f


def ler_pacote(caminho: str, t: str, cnpj: str, esperado: dict | None = None) -> dict:
    """O zip do ENET → fonte. `esperado` = a linha da lista da B3 (confere doc, data e versão; preenche a entrega)."""
    with zipfile.ZipFile(caminho) as z:
        nomes = [n for n in z.namelist() if n.lower().endswith(".xml") and "formulario" not in n.lower()]
        if not nomes:
            raise PacoteRecusado("pacote sem XML estruturado (formato antigo: o histórico vem do zip anual)")
        info = z.getinfo(nomes[0])
        if info.file_size > TETO_XML:
            raise PacoteRecusado(f"XML grande demais ({info.file_size} bytes)")
        x = z.read(nomes[0]).decode("utf-8", "replace")
    f = ler_xml(x, t, cnpj)
    e = esperado or {}
    for campo, tem in (("doc", f["doc"]), ("refer", f["refer"]), ("version", f["version"])):
        if e.get(campo) not in (None, tem):
            raise PacoteRecusado(f"o pacote não é o pedido: {campo} = {tem!r}, esperado {e[campo]!r}")
    if e:
        f["entregas"] = [{"t": t, "doc": f["doc"], "refer": f["refer"], "version": f["version"],
                          "received": (e.get("received_at") or "")[:10], "received_at": e.get("received_at") or "",
                          "id": e.get("nsd") or "", "link": e.get("link") or ""}]
        if f["version"] == 1 and e.get("received_at"):
            f["receb"] = {(t, f["refer"]): dt.date.fromisoformat(e["received_at"][:10])}
    return f


# ───────────────────────────── o que há de novo ─────────────────────────────

def novidades(emp: dict, fontes_zip: list[dict], hoje: dt.date, cache: str, buscar=None,
              avisos: list[str] | None = None) -> list[dict]:
    """Fontes do DIA: entregas RECENTES (últimos 45 dias) da lista da B3 com versão MAIOR que a do zip (ou que o
    zip ainda não tem). Mais recentes primeiro — entram na frente das fontes do zip."""
    no_zip: dict[tuple, int] = {}
    for f in fontes_zip:
        for e in f.get("entregas") or []:
            k = (e["t"], e["doc"], e["refer"])
            no_zip[k] = max(no_zip.get(k, 0), int(e["version"]))
    anos = (hoje.year, hoje.year - 1)
    desde = (hoje - dt.timedelta(days=DIAS_RECENTES)).isoformat()
    novas = []
    for t, e in emp.items():
        if not e.get("cvm"):
            continue
        try:
            lista = [x for ano in anos for x in listar(e["cvm"], ano, buscar)]
        except Indisponivel as err:
            if avisos is not None:
                avisos.append(f"{t}: lista da B3 indisponível ({err})")
            continue
        vistos: set = set()
        for item in lista:
            if item["nsd"] in vistos or item["received_at"][:10] < desde:
                continue
            vistos.add(item["nsd"])
            if item["version"] <= no_zip.get((t, item["doc"], item["refer"]), 0):
                continue
            try:
                f = ler_pacote(baixar_pacote(item["nsd"], cache, buscar), t, e["cnpj"], item)
            except (Indisponivel, PacoteRecusado) as err:
                if avisos is not None:
                    avisos.append(f"{t} {item['doc']} {item['refer']} v{item['version']}: {err}")
                continue
            novas.append(f)
    novas.sort(key=lambda f: (f["entregas"][0]["received_at"], f["refer"]), reverse=True)
    return novas


# ───────────────────────────── conferência: pacote do dia × zip ─────────────────────────────

def _rot(s: str) -> str:
    """Rótulo para comparar: o CSV do zip é latin-1 e troca o travessão por hífen."""
    return re.sub("[‐-―−]", "-", s or "").strip()


def comparar(f_dia: dict, f_zip: dict) -> dict:
    """Conta a conta, em TODAS as janelas do pacote. → {janelas, contas, diferentes, so_dia, so_zip, sem_janela,
    rotulos, capital}. Linha zerada que só um lado lista não é diferença."""
    r = {"janelas": 0, "contas": 0, "diferentes": [], "so_dia": [], "so_zip": [], "sem_janela": [], "rotulos": []}
    for chave in ("dre", "dfc_mi", "dfc_md", "dva", "bpa", "bpp"):
        for k, contas in sorted(f_dia[chave].items()):
            outro = f_zip[chave].get(k)
            if outro is None:
                if any(contas.values()):
                    r["sem_janela"].append((chave,) + k[1:])
                continue
            r["janelas"] += 1
            rot_d, rot_z = f_dia["rot"][chave].get(k, {}), f_zip["rot"][chave].get(k, {})
            for cd in sorted(set(contas) | set(outro)):
                a, b = contas.get(cd), outro.get(cd)
                if a is None or b is None:
                    if (a or b):
                        (r["so_dia"] if b is None else r["so_zip"]).append(
                            (chave,) + k[1:] + (cd, a if b is None else b))
                    continue
                r["contas"] += 1
                if abs(a - b) > 1e-6 * max(1.0, abs(a)):
                    r["diferentes"].append((chave,) + k[1:] + (cd, a, b))
                elif _rot(rot_d.get(cd, "")) != _rot(rot_z.get(cd, "")):
                    r["rotulos"].append((chave, cd, rot_d.get(cd, ""), rot_z.get(cd, "")))
    cap_d, cap_z = f_dia.get("capital") or {}, f_zip.get("capital") or {}
    r["capital"] = [(k[1], cap_d[k], cap_z.get(k)) for k in cap_d if cap_z.get(k) != cap_d[k]]
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Leitor do dia: lista da B3 + pacote do ENET → as mesmas linhas da espinha.")
    ap.add_argument("--lista", nargs="+", metavar=("EMPRESA", "ANO"), help="mostra as entregas que a B3 lista")
    ap.add_argument("--conferir", action="store_true", help="compara o pacote do dia com o zip de dados abertos")
    ap.add_argument("--cache", action="append", help="pasta(s) com os zips da CVM (para --conferir)")
    ap.add_argument("--enet", help="pasta-cache dos pacotes do ENET")
    ap.add_argument("--empresas", nargs="*", help="chaves do cadastro (vale, suzano…); padrão: todas")
    ap.add_argument("--todas", action="store_true", help="confere todas as entregas do ano, não só a mais recente")
    ap.add_argument("--json", help="grava o resultado da conferência neste arquivo")
    a = ap.parse_args(argv)
    emp = S.empresas()
    por_co = {e["co"]: t for t, e in emp.items()}
    hoje = Q.hoje_sp()
    if a.lista:
        t = por_co.get(a.lista[0])
        if not t:
            Q._log(f"empresa desconhecida: {a.lista[0]} (use {sorted(por_co)})")
            return 1
        for item in listar(emp[t]["cvm"], int(a.lista[1]) if len(a.lista) > 1 else hoje.year):
            Q._log(f"  {item['doc']} {item['refer']} v{item['version']} {item['delivery']:<14} "
                   f"{item['received_at']} NSD {item['nsd']}")
        return 0
    if not a.conferir or not a.cache or not a.enet:
        ap.error("use --lista EMPRESA [ANO] ou --conferir --cache PASTA --enet PASTA")
    ruim, feito, nao_feito = 0, [], []
    for co in a.empresas or sorted(por_co):
        t = por_co.get(co)
        if not t:
            Q._log(f"  {co}: fora do cadastro da CVM")
            ruim += 1
            continue
        um = {t: emp[t]}
        try:
            lista = listar(emp[t]["cvm"], hoje.year)
        except Indisponivel as err:
            Q._log(f"  {co}: lista da B3 indisponível ({err})")
            nao_feito.append({"co": co, "motivo": f"lista da B3 indisponível ({err})"})
            ruim += 1
            continue
        for item in (lista if a.todas else lista[:1]):
            quem = {"co": co, "doc": item["doc"], "refer": item["refer"], "version": item["version"],
                    "received_at": item["received_at"], "nsd": item["nsd"]}
            z = S.abrir(int(item["refer"][:4]), item["doc"], a.cache)
            if z is None:
                Q._log(f"  {co} {item['doc']} {item['refer']}: sem o zip do ano no cache")
                nao_feito.append(dict(quem, motivo="sem o zip do ano no cache"))
                continue
            f_zip = S.ler_zip(z, item["doc"], int(item["refer"][:4]), um, item["refer"])   # só ESTE documento
            z.close()
            v_zip = max((e["version"] for e in f_zip["entregas"] if e["refer"] == item["refer"]), default=0)
            try:
                f_dia = ler_pacote(baixar_pacote(item["nsd"], a.enet), t, emp[t]["cnpj"], item)
            except (Indisponivel, PacoteRecusado) as err:
                Q._log(f"  {co} {item['doc']} {item['refer']} v{item['version']}: {err}")
                nao_feito.append(dict(quem, motivo=str(err)))
                ruim += 1
                continue
            if v_zip != item["version"]:
                Q._log(f"  {co} {item['doc']} {item['refer']}: B3 v{item['version']} × zip v{v_zip} — versões "
                       f"diferentes, não dá para comparar (é a entrega nova que o zip ainda não tem)")
                nao_feito.append(dict(quem, motivo=f"B3 v{item['version']} × zip v{v_zip}: o zip ainda não tem esta versão"))
                continue
            r = comparar(f_dia, f_zip)
            nok = len(r["diferentes"]) + len(r["so_dia"]) + len(r["so_zip"]) + len(r["sem_janela"]) + len(r["capital"])
            ruim += 1 if nok else 0
            feito.append(dict(r, **quem))
            Q._log(f"  {co} {item['doc']} {item['refer']} v{item['version']} ({item['received_at']}): "
                   f"{r['janelas']} janelas, {r['contas']} contas iguais ao zip · diferentes {len(r['diferentes'])} · "
                   f"só no pacote {len(r['so_dia'])} · só no zip {len(r['so_zip'])} · "
                   f"janela que o zip não tem {len(r['sem_janela'])} · ações {len(r['capital'])} · "
                   f"rótulos diferentes {len(r['rotulos'])}")
            for nome in ("diferentes", "so_dia", "so_zip", "sem_janela", "capital", "rotulos"):
                for d in r[nome][:6]:
                    Q._log(f"      {nome}: {d}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"gerado": hoje.isoformat(), "pacotes": feito, "nao_conferidos": nao_feito}, f,
                      ensure_ascii=False, indent=1)
    return 0 if not ruim else 2


if __name__ == "__main__":
    sys.exit(main())
