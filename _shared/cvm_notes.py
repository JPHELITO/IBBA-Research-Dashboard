#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cvm_notes.py — a DEPRECIAÇÃO que a companhia só abre nas NOTAS EXPLICATIVAS (Company Hub, etapa 3).

Por quê: a Aura (emissora estrangeira) não discrimina a depreciação no fluxo de caixa estruturado (ela vem embutida
em "itens que não afetam o caixa") e entrega a DVA zerada. Sem depreciação não há EBITDA pela mesma conta das outras
(EBIT + depreciação). Mas o MESMO documento entregue à CVM traz, embutidas no XML do pacote do ENET, as notas
explicativas em PDF — e nelas a nota do custo por natureza e a das despesas gerais e administrativas têm a linha
"Depreciação e amortização", em reais, por trimestre e acumulado.

PDF é texto solto: este leitor só aceita um número com DUAS travas, as duas contra o formulário estruturado:
  A. a linha de total da tabela tem de ser IGUAL (±5 em R$ mil; medido: a nota e o formulário divergem em até 3) à
     conta da demonstração de resultado do próprio documento (3.02 = custo; 3.04.02 = despesas gerais e
     administrativas), em TODAS as colunas — é isso que diz qual coluna é qual período, sem ler cabeçalho. Vale com
     ou sem a palavra "Total" e com a tabela em números negativos (2022→) ou positivos (até 2021);
  B. as linhas da tabela têm de SOMAR o total, coluna a coluna — é isso que prova que a linha da depreciação foi lida
     inteira (um algarismo perdido pelo PDF quebra a soma).
Sem as duas, a tabela não entra e o trimestre fica "não divulgado". Nunca estima, nunca completa.

Saída = um "livro" (JSON): por documento, as janelas (início, fim) com a depreciação do custo, a das despesas e a
soma. O livro tem só fato público do regulador (pode ficar no repositório) e é o que a espinha lê
(`company_spine.juntar_notas`): rodar a espinha não exige baixar os pacotes de novo.

Arquivo baixado = dado NÃO confiável: o PDF é só LIDO como texto (pypdf), com teto de tamanho e de páginas; nada dele
é executado; número fora do formato conhecido é ignorado.

  python _shared/cvm_notes.py --cache ZIPS [--cache ZIPS2] --enet PASTA --livro ARQ [--empresas aura] [--baixar]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

VERSAO = 1
TETO_PDF = 80 * 1024 * 1024
TETO_PAGINAS = 400
TOL_TOTAL = 5.0                                   # total da nota × conta do formulário (os dois em R$ mil)
MAX_ROTULO_TOTAL = 8                              # palavras do rótulo da linha de total ("Total", ou nenhum)
MAX_COLUNAS = 8                                   # colunas de uma tabela de nota (trimestre/acumulado × anos)
MAX_LINHAS = 40                                   # uma tabela de nota não passa disto
MAX_ROTULO = 40                                   # palavras de um rótulo (o da 1ª linha engole o cabeçalho)
CONTAS = {"3.02": "cost", "3.04.02": "g_and_a"}   # tabelas que entram na depreciação: custo + despesas G&A
EXIGE = ("3.02",)                                 # sem a do custo não há número (é >95% da depreciação)

_PDF = re.compile(r"<NomeArquivoPdf>([^<]*)</NomeArquivoPdf>\s*<ImagemObjetoArquivoPdf>(.*?)</ImagemObjetoArquivoPdf>",
                  re.S)
_NEG = re.compile(r"\((\d{1,3}(?:\.\d{3})*)\)")
_POS = re.compile(r"-?\d{1,3}(?:\.\d{3})*")
_ZERO = {"-", "–", "—", "‐", "−", "(-)"}
_CONTROLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b\ufeff]")
_DA = ("deprecia", "amortiza", "exaust")
_DA_INICIO = re.compile(r"(?:despesas?(?:com|de)?)?(?:deprecia|amortiza|exaust)")
_DA_RESTO = {"e", "de", "do", "da", "dos", "das", "ativo", "ativos", "direito", "uso", "arrendamento", "arrendamentos",
             "imobilizado", "intangível", "intangivel", "intangíveis"}


def numero(tok: str) -> float | None:
    """Número de tabela em R$ mil: "1.234" · "(1.234)" · "-1.234" · traço = zero. O resto (ano "2026", "(a)",
    "25)", "17,974", "30/09/2026") NÃO é número — na dúvida a tabela não fecha e fica de fora.
    O cifrão colado das notas antigas ("$7.309", "442.907$", "$-") sai antes."""
    if "$" in tok:
        tok = tok.replace("R$", "").strip("$")
    if tok in _ZERO:
        return 0.0
    m = _NEG.fullmatch(tok)
    if m:
        return -float(m.group(1).replace(".", ""))
    if _POS.fullmatch(tok):
        return float(tok.replace(".", ""))
    return None


def e_depreciacao(rotulo: str, primeira: bool = False) -> bool:
    """A linha é de depreciação/amortização/exaustão ("Depreciação e amortização", "Depreciação de ativo de direito
    de uso", "Despesa com depreciação de arrendamento"; o PDF às vezes cola as palavras). Na 1ª linha da tabela o
    rótulo vem com o cabeçalho na frente: aí vale o FIM do rótulo."""
    if not primeira:
        return bool(_DA_INICIO.match(re.sub(r"[\s,.;:()]+", "", rotulo.lower())))
    pal = [p.strip(",.;:()").lower() for p in rotulo.split()]
    pal = [p for p in pal if p]
    for i in range(len(pal) - 1, -1, -1):
        if pal[i].startswith(_DA) or pal[i] in _DA_RESTO:
            continue
        pal = pal[i + 1:]
        break
    return bool(pal) and pal[0].startswith(_DA)


def casar(valores: list[float], alvo: dict[tuple, float]) -> list[tuple | None] | None:
    """Trava A: cada janela do formulário aparece em UMA coluna do total (±TOL_TOTAL). → para cada coluna, a janela
    dela (ou None: a nota pode trazer colunas que o formulário não tem, p.ex. o trimestre além do acumulado).
    Janela sem coluna, ou que serve a duas colunas = None."""
    cols: list[tuple | None] = [None] * len(valores)
    for j, a in alvo.items():
        achou = [i for i, v in enumerate(valores) if abs(a - v) <= TOL_TOTAL]
        if len(achou) != 1 or cols[achou[0]] is not None:
            return None
        cols[achou[0]] = j
    return cols


def tabela(toks: list[str], p: int, n: int) -> list[tuple[str, list[float]]] | None:
    """Trava B: os n números do total começam em toks[p]. Anda para TRÁS juntando linhas (rótulo + n números) até a
    soma fechar com o total, coluna a coluna. → as linhas na ordem da tabela, ou None se não fechar."""
    total = [numero(x) for x in toks[p:p + n]]
    if len(total) != n or any(v is None for v in total):
        return None
    j, pulou = p, 0
    while j > 0 and numero(toks[j - 1]) is None and pulou < MAX_ROTULO_TOTAL:    # o rótulo do total, se houver
        j -= 1
        pulou += 1
    linhas: list[tuple[str, list[float]]] = []
    soma = [0.0] * n
    while len(linhas) < MAX_LINHAS and j - n > 0:
        vals = [numero(x) for x in toks[j - n:j]]
        if any(v is None for v in vals):
            return None
        k, rot = j - n, []
        while k > 0 and len(rot) < MAX_ROTULO:
            tk = toks[k - 1]
            # um traço é ZERO quando fecha uma linha de n números; solto no meio de palavras é do rótulo
            # ("Custos diretos de minas e usinas – Salários")
            e_valor = numero(tk) is not None and (tk not in _ZERO or (
                k - n >= 0 and all(numero(x) is not None for x in toks[k - n:k])))
            if e_valor:
                break
            k -= 1
            rot.append(toks[k])
        if not rot:
            return None
        linhas.append((" ".join(reversed(rot)), vals))
        soma = [a + b for a, b in zip(soma, vals)]
        j = k
        tol = 1.0 + 0.5 * len(linhas)                  # cada linha vem arredondada para o milhar
        if all(abs(x - t) <= tol for x, t in zip(soma, total)):
            return list(reversed(linhas))
    return None


def ler_texto(texto: str, dre: dict[tuple, dict]) -> dict:
    """Texto das notas + a DRE estruturada do MESMO documento ({(início, fim): {conta: valor}}) → o que as tabelas
    travadas dizem: {"tabelas": {conta: {"cols": [janela…], "linhas": [(rótulo, valores)], "d_a": {janela: valor}}}}.
    A depreciação sai POSITIVA (a tabela pode vir com os custos negativos ou positivos: o sinal é o do total).
    A linha de total pode ter MAIS colunas que as janelas do formulário (medido: reapresentação que só traz o
    acumulado no formulário e trimestre + acumulado na nota): as que sobram entram só na soma da trava B."""
    toks = _CONTROLE.sub(" ", texto).split()          # há PDF que usa caractere de controle no lugar do espaço
    nums = [numero(x) for x in toks]
    janelas = sorted(dre)
    out: dict = {"tabelas": {}}
    for conta in CONTAS:
        alvo = {j: dre[j].get(conta) for j in janelas}
        n = len(alvo)
        if not n or any(v is None for v in alvo.values()):
            continue
        absolutos = [abs(v) for v in alvo.values()]
        achada, tentados = None, set()
        for p, v in enumerate(nums):
            if v is None or not any(abs(abs(v) - a) <= TOL_TOTAL for a in absolutos):
                continue                               # âncora: um número que é a conta de alguma janela
            for m in range(n, MAX_COLUNAS + 1):
                for q in range(max(0, p - m + 1), p + 1):
                    if (q, m) in tentados or q + m > len(toks):
                        continue
                    tentados.add((q, m))
                    vals = nums[q:q + m]
                    if any(x is None for x in vals):
                        continue
                    for sinal in (1.0, -1.0):          # +1: a nota traz o custo negativo, como o formulário
                        cols = casar([x * sinal for x in vals], alvo)
                        if cols is None:
                            continue
                        linhas = tabela(toks, q, m)
                        if linhas is None:
                            continue
                        da = {j: 0.0 for j in cols if j is not None}
                        n_da = 0
                        for i, (rot, vs) in enumerate(linhas):
                            if e_depreciacao(rot, primeira=(i == 0)):
                                n_da += 1
                                for j, x in zip(cols, vs):
                                    if j is not None:
                                        da[j] += -sinal * x
                        esta = {"cols": cols, "linhas": linhas, "linhas_da": n_da, "d_a": da}
                        if achada is None or (n_da and not achada["linhas_da"]):
                            achada = esta
            if achada and achada["linhas_da"]:
                break
        if achada:
            out["tabelas"][conta] = achada
    return out


def _xmls_com_anexos(caminho: str) -> list[str]:
    """Os XMLs que carregam os PDFs anexos: o XML único do formato novo (2022→) ou o AnexoDocumento.xml de dentro
    do .itr/.dfp (um zip dentro do pacote) no formato antigo."""
    out = []
    with zipfile.ZipFile(caminho) as z:
        for info in z.infolist():
            nome = info.filename.lower()
            if nome.endswith(".xml") and "formulario" not in nome and info.file_size <= TETO_PDF * 4:
                out.append(z.read(info.filename).decode("utf-8", "replace"))
            elif nome.endswith((".itr", ".dfp")) and info.file_size <= TETO_PDF * 4:
                dentro = io.BytesIO(z.read(info.filename))
                if zipfile.is_zipfile(dentro):
                    with zipfile.ZipFile(dentro) as zi:
                        for i2 in zi.infolist():
                            if i2.filename.lower() == "anexodocumento.xml" and i2.file_size <= TETO_PDF * 4:
                                out.append(zi.read(i2.filename).decode("utf-8", "replace"))
    return out


def textos_do_pacote(caminho: str) -> list[dict]:
    """Os PDFs embutidos no pacote do ENET → [{"nome", "texto"}]. Só leitura de texto."""
    import logging
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    import pypdf
    out = []
    for x in _xmls_com_anexos(caminho):
        for m in _PDF.finditer(x):
            if len(m.group(2)) > TETO_PDF * 4 // 3:
                continue
            nome = m.group(1).replace("\\", "/").rsplit("/", 1)[-1]
            try:
                leitor = pypdf.PdfReader(io.BytesIO(base64.b64decode(m.group(2))))
                pags = [(pg.extract_text() or "") for pg in list(leitor.pages)[:TETO_PAGINAS]]
            except Exception as e:  # noqa: BLE001 — PDF ilegível = sem notas, nunca derruba a rodada
                out.append({"nome": nome, "texto": "", "erro": f"{type(e).__name__}: {e}"[:160]})
                continue
            out.append({"nome": nome, "texto": "\n".join(pags)})
    return out


def _sem_duplicadas(dre: dict[tuple, dict]) -> dict[tuple, dict]:
    """A CVM às vezes repete a janela com a data de início errada (medido: ITR do 1T21 da Aura, a mesma coluna com
    início em 01/01 e em 31/01). Duas janelas com o mesmo fim e o mesmo mês de início = uma só: fica a do dia 1º."""
    out = dict(dre)
    for (ini, fim) in dre:
        if ini[8:10] != "01" and (ini[:8] + "01", fim) in dre:
            out.pop((ini, fim), None)
    return out


def ler_documento(textos: list[dict], dre: dict[tuple, dict]) -> dict:
    """Um documento (os textos dos seus PDFs + a sua DRE estruturada) → as janelas com a depreciação.
    status: "ok" (as duas tabelas travadas) · "parcial" (só a do custo: as notas condensadas de alguns ITRs não
    trazem a tabela das despesas gerais e administrativas — medido na Aura, 3T22 a 3T24; a parte que falta é
    ~1% da depreciação do ano. A janela sai com "completo": false e quem usa decide) · "sem_notas" (a tabela do
    custo não fechou nas travas: nenhum número)."""
    dre = _sem_duplicadas(dre)
    achado: dict = {}
    for t in textos:
        r = ler_texto(t.get("texto") or "", dre)
        for conta, tab in r["tabelas"].items():
            # entre dois PDFs do mesmo documento vale a tabela que TEM a linha da depreciação
            if conta not in achado or (tab["linhas_da"] and not achado[conta]["linhas_da"]):
                achado[conta] = dict(tab, pdf=t.get("nome", ""))
    # Tabela do custo travada mas SEM linha de depreciação (p.ex. o custo aberto por mina, na nota de segmentos:
    # soma o mesmo total) não diz nada sobre a depreciação — não é "depreciação zero". Fica de fora.
    for c in EXIGE:
        if c in achado and not achado[c]["linhas_da"]:
            del achado[c]
    falta = [c for c in CONTAS if c not in achado]
    if any(c in falta for c in EXIGE):
        return {"status": "sem_notas", "janelas": [], "faltam": falta}
    status = "ok" if not falta else "parcial"
    janelas = []
    for j in sorted(dre):
        partes = {CONTAS[c]: achado[c]["d_a"].get(j) for c in achado}
        janelas.append({"ini": j[0], "fim": j[1], **{f"d_a_{k}": v for k, v in partes.items()},
                        "d_a": sum(v for v in partes.values() if v is not None), "completo": status == "ok"})
    return {"status": status, "janelas": janelas, "faltam": falta,
            "tabelas": {CONTAS[c]: {"pdf": a["pdf"], "linhas": len(a["linhas"]), "linhas_da": a["linhas_da"]}
                        for c, a in achado.items()}}


# ───────────────────────────── o livro (um JSON por rodada) ─────────────────────────────

def _nsd(link: str) -> str | None:
    m = re.search(r"NumeroSequencialDocumento=(\d+)", link or "")
    return m.group(1) if m else None


def montar_livro(emp: dict, caches: list[str], enet: str, anos: list[int], baixar: bool = False,
                 antigo: dict | None = None, log=print) -> dict:
    """Para cada ITR/DFP (última versão) das empresas pedidas: DRE estruturada do zip de dados abertos (só as
    janelas DAQUELE documento) × notas do pacote do ENET. Documento já lido (mesmo NSD, status ok) não é relido."""
    import company_spine as S
    import cvm_enet as E
    feitos = {(d["t"], d["nsd"]): d for d in (antigo or {}).get("docs", []) if d.get("status") == "ok"}
    docs = []
    for ano in sorted(anos, reverse=True):
        for doc in ("ITR", "DFP"):
            z = S.abrir(ano, doc, caches)
            if z is None:
                continue
            indice = S.ler_zip(z, doc, ano, emp)["entregas"]
            ult: dict[tuple, dict] = {}
            for e in indice:
                k = (e["t"], e["refer"])
                if k not in ult or int(e["version"]) > int(ult[k]["version"]):
                    ult[k] = e
            for (t, refer), e in sorted(ult.items(), key=lambda kv: kv[0][1], reverse=True):
                nsd = _nsd(e.get("link"))
                base = {"t": t, "doc": doc, "ano": ano, "refer": refer, "version": int(e["version"]), "nsd": nsd}
                if nsd and (t, nsd) in feitos:
                    docs.append(feitos[(t, nsd)])
                    continue
                if not nsd:
                    docs.append(dict(base, status="sem_pacote", motivo="sem número do documento no índice"))
                    continue
                caminho = os.path.join(enet, nsd, "pacote.zip")
                if not os.path.exists(caminho):
                    if not baixar:
                        docs.append(dict(base, status="sem_pacote", motivo="pacote não baixado"))
                        continue
                    try:
                        caminho = E.baixar_pacote(nsd, enet)
                    except (E.Indisponivel, E.PacoteRecusado) as err:
                        docs.append(dict(base, status="sem_pacote", motivo=str(err)[:200]))
                        continue
                dre = {(ini, fim): c for (tt, ini, fim), c in S.ler_zip(z, doc, ano, {t: emp[t]}, refer)["dre"].items()
                       if tt == t}
                r = ler_documento(textos_do_pacote(caminho), dre) if dre else {"status": "sem_dre", "janelas": []}
                docs.append(dict(base, **r))
                log(f"  [notas] {t} {doc} {refer} v{e['version']} NSD {nsd}: {r['status']}"
                    + (f" (faltam {r['faltam']})" if r.get("faltam") else ""))
            z.close()
    return {"version": VERSAO, "docs": docs}


def main(argv=None) -> int:
    import company_spine as S
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", action="append", required=True, help="pasta com os zips da CVM (a mais nova primeiro)")
    ap.add_argument("--enet", required=True, help="pasta dos pacotes do ENET (<NSD>/pacote.zip)")
    ap.add_argument("--livro", required=True, help="arquivo JSON de saída (se já existe, só lê o que é novo)")
    ap.add_argument("--empresas", nargs="*", default=sorted(S.NOTAS_DA), help="códigos da CVM/B3 (padrão: quem precisa)")
    ap.add_argument("--anos", type=int, nargs="*")
    ap.add_argument("--baixar", action="store_true", help="baixa do ENET o pacote que faltar (um de cada vez)")
    ap.add_argument("--tudo-de-novo", action="store_true", help="ignora o livro que já existe")
    a = ap.parse_args(argv)
    todas = S.empresas()
    emp = {t: e for t, e in todas.items() if t in a.empresas or e.get("co") in a.empresas}
    antigo = None
    if os.path.exists(a.livro) and not a.tudo_de_novo:
        with open(a.livro, encoding="utf-8") as fh:
            antigo = json.load(fh)
    import datetime as dt
    anos = a.anos or list(range(2019, dt.date.today().year + 1))
    livro = montar_livro(emp, a.cache, a.enet, anos, a.baixar, antigo)
    with open(a.livro, "w", encoding="utf-8") as fh:
        json.dump(livro, fh, ensure_ascii=False, indent=1, sort_keys=True)
    cont: dict[str, int] = {}
    for d in livro["docs"]:
        cont[d["status"]] = cont.get(d["status"], 0) + 1
    print(f"  [notas] {len(livro['docs'])} documentos: {cont}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
