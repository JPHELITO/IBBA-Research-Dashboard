# -*- coding: utf-8 -*-
"""Testes da espinha das empresas (_shared/company_spine.py) e do leitor do dia (_shared/cvm_enet.py).

Números FICTÍCIOS (o repositório é público): uma companhia inventada "em cima" do cadastro da Irani (o leitor
filtra pelo CNPJ do cadastro), anos 2030–2032. O zip de dados abertos e o pacote do ENET são montados da MESMA
tabela — o que se prova é que os dois caminhos de leitura dão as mesmas contas, e que as conferências acusam o
que têm de acusar. Nenhum teste toca a rede.

Rodar:  python -m pytest tests/test_company_spine.py -q
"""
import datetime as dt
import gzip
import io
import json
import os
import sys
import zipfile

import pytest

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "..", "_shared"))
import quarterly as q  # noqa: E402
import company_spine as S  # noqa: E402
import cvm_enet as E  # noqa: E402

T = "RANI3"
EMP = {T: dict(S.empresas()[T])}
CNPJ = EMP[T]["cnpj"]
MI = 1000.0                      # a CVM publica em R$ mil
FIM = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}
INI = {1: "01-01", 2: "04-01", 3: "07-01", 4: "10-01"}


# ───────────────────────── a companhia fictícia ─────────────────────────────

def _trimestre(k: int, f: float = 1.0) -> dict:
    """Os fluxos do trimestre k (1..4), em R$ mil. f multiplica a receita (serve para "reapresentar")."""
    rev, cogs = (100 + 10 * k) * MI * f, (60 + 5 * k) * MI
    sell, ga, outras, eqv = 8 * MI, 6 * MI, 1 * MI, 2 * MI
    bruto = rev - cogs
    opex = -(sell + ga + outras) + eqv
    ebit = bruto + opex
    frec, fdesp = 3 * MI, 9 * MI
    lair = ebit + frec - fdesp
    ir = -0.25 * lair
    lucro = lair + ir
    da, capex, venda, capt = 12 * MI, (15 + k) * MI, 1 * MI, 5 * MI
    div = 4 * MI if k in (2, 4) else 0.0
    ocf = lucro + da + 3 * MI
    return dict(rev=rev, cogs=cogs, sell=sell, ga=ga, outras=outras, eqv=eqv, bruto=bruto, opex=opex, ebit=ebit,
                frec=frec, fdesp=fdesp, lair=lair, ir=ir, lucro=lucro, minor=2 * MI, da=da, capex=capex,
                venda=venda, capt=capt, div=div, ocf=ocf, cfi=-capex + venda, cff=-div + capt, fx=0.5 * MI)


class Modelo:
    """2030 e 2031 inteiros (e o que mais se pedir), com o caixa encadeado de um trimestre para o outro."""

    def __init__(self, anos=(2030, 2031), fator: dict | None = None):
        self.anos, self.q, self.caixa = anos, {}, {}
        c = 50 * MI
        for ano in anos:
            self.caixa[(ano, 0)] = c
            for k in (1, 2, 3, 4):
                a = _trimestre(k, (fator or {}).get((ano, k), 1.0))
                self.q[(ano, k)] = a
                c += a["ocf"] + a["cfi"] + a["cff"] + a["fx"]
                self.caixa[(ano, k)] = c

    def soma(self, ano: int, k1: int, k2: int) -> dict:
        out: dict = {}
        for k in range(k1, k2 + 1):
            for nome, v in self.q[(ano, k)].items():
                out[nome] = out.get(nome, 0.0) + v
        return out

    # as contas, como a companhia as entregaria
    def dre(self, ano, k1, k2):
        a = self.soma(ano, k1, k2)
        return {"3.01": ("Receita de Venda de Bens e/ou Serviços", a["rev"]),
                "3.02": ("Custo dos Bens e/ou Serviços Vendidos", -a["cogs"]),
                "3.03": ("Resultado Bruto", a["bruto"]),
                "3.04": ("Despesas/Receitas Operacionais", a["opex"]),
                "3.04.01": ("Despesas com Vendas", -a["sell"]),
                "3.04.02": ("Despesas Gerais e Administrativas", -a["ga"]),
                "3.04.05": ("Outras Despesas Operacionais", -a["outras"]),
                "3.04.06": ("Resultado de Equivalência Patrimonial", a["eqv"]),
                "3.05": ("Resultado Antes do Resultado Financeiro e dos Tributos", a["ebit"]),
                "3.06": ("Resultado Financeiro", a["frec"] - a["fdesp"]),
                "3.06.01": ("Receitas Financeiras", a["frec"]),
                "3.06.02": ("Despesas Financeiras", -a["fdesp"]),
                "3.07": ("Resultado Antes dos Tributos sobre o Lucro", a["lair"]),
                "3.08": ("Imposto de Renda e Contribuição Social sobre o Lucro", a["ir"]),
                "3.09": ("Resultado Líquido das Operações Continuadas", a["lucro"]),
                "3.10": ("Resultado Líquido de Operações Descontinuadas", 0.0),
                "3.11": ("Lucro/Prejuízo Consolidado do Período", a["lucro"]),
                "3.11.01": ("Atribuído a Sócios da Empresa Controladora", a["lucro"] - a["minor"]),
                "3.11.02": ("Atribuído a Sócios Não Controladores", a["minor"])}

    def dfc(self, ano, k1, k2):
        a = self.soma(ano, k1, k2)
        return {"6.01": ("Caixa Líquido Atividades Operacionais", a["ocf"]),
                "6.01.01": ("Caixa Gerado nas Operações", a["lucro"] + a["da"]),
                "6.01.01.01": ("Lucro líquido do período", a["lucro"]),
                "6.01.01.02": ("Depreciação, amortização e exaustão", a["da"]),
                "6.01.02": ("Variações nos Ativos e Passivos", a["ocf"] - a["lucro"] - a["da"]),
                "6.02": ("Caixa Líquido Atividades de Investimento", a["cfi"]),
                "6.02.01": ("Aquisição de imobilizado e intangível", -a["capex"]),
                "6.02.02": ("Recebimento pela venda de imobilizado", a["venda"]),
                "6.03": ("Caixa Líquido Atividades de Financiamento", a["cff"]),
                "6.03.01": ("Dividendos e juros sobre o capital próprio pagos", -a["div"]),
                "6.03.02": ("Captação de empréstimos e financiamentos", a["capt"]),
                "6.04": ("Variação Cambial s/ Caixa e Equivalentes", a["fx"]),
                "6.05": ("Aumento (Redução) de Caixa e Equivalentes", a["ocf"] + a["cfi"] + a["cff"] + a["fx"]),
                "6.05.01": ("Saldo Inicial de Caixa e Equivalentes", self.caixa[(ano, k1 - 1)]),
                "6.05.02": ("Saldo Final de Caixa e Equivalentes", self.caixa[(ano, k2)])}

    def dva(self, ano, k1, k2):
        a = self.soma(ano, k1, k2)
        return {"7.01": ("Receitas", a["rev"] * 1.1),
                "7.04.01": ("Depreciação, Amortização e Exaustão", -a["da"]),
                "7.08.04.01": ("Juros sobre o Capital Próprio", a["div"] / 2),
                "7.08.04.02": ("Dividendos", a["div"] / 2)}

    def bpa(self, ano, k):
        if k == 0:
            ano, k = ano - 1, 4
        caixa = self.caixa[(ano, k)]
        partes = {"1.01.01": ("Caixa e Equivalentes de Caixa", caixa), "1.01.02": ("Aplicações Financeiras", 20 * MI),
                  "1.01.03": ("Contas a Receber", (30 + k) * MI), "1.01.04": ("Estoques", 25 * MI),
                  "1.02.03": ("Imobilizado", 300 * MI), "1.02.04": ("Intangível", 40 * MI)}
        return dict({"1": ("Ativo Total", sum(v for _, v in partes.values()))}, **partes)

    def bpp(self, ano, k):
        total = self.bpa(ano, k)["1"][1]
        return {"2": ("Passivo Total", total), "2.01.02": ("Fornecedores", 18 * MI),
                "2.01.04": ("Empréstimos e Financiamentos", 40 * MI), "2.02.01": ("Empréstimos e Financiamentos", 160 * MI),
                "2.03": ("Patrimônio Líquido Consolidado", total - 218 * MI),
                "2.03.09": ("Participação dos Acionistas Não Controladores", 10 * MI)}

    # as janelas que cada documento traz (as do período + as de comparação do ano anterior, se o modelo tiver)
    def itr(self, ano: int, k: int) -> dict:
        j = {}
        for y in (ano, ano - 1):
            if (y, 1) not in self.q:
                continue
            fim = f"{y}-{FIM[k]}"
            j[("DRE", f"{y}-{INI[k]}", fim)] = self.dre(y, k, k)
            j[("DRE", f"{y}-01-01", fim)] = self.dre(y, 1, k)
            j[("DFC_MI", f"{y}-01-01", fim)] = self.dfc(y, 1, k)
            j[("DVA", f"{y}-01-01", fim)] = self.dva(y, 1, k)
        j[("BPA", "", f"{ano}-{FIM[k]}")], j[("BPP", "", f"{ano}-{FIM[k]}")] = self.bpa(ano, k), self.bpp(ano, k)
        if (ano - 1, 4) in self.q:
            j[("BPA", "", f"{ano - 1}-12-31")], j[("BPP", "", f"{ano - 1}-12-31")] = self.bpa(ano, 0), self.bpp(ano, 0)
        return j

    def dfp(self, ano: int) -> dict:
        j = {}
        for y in (ano, ano - 1):
            if (y, 1) not in self.q:
                continue
            j[("DRE", f"{y}-01-01", f"{y}-12-31")] = self.dre(y, 1, 4)
            j[("DFC_MI", f"{y}-01-01", f"{y}-12-31")] = self.dfc(y, 1, 4)
            j[("DVA", f"{y}-01-01", f"{y}-12-31")] = self.dva(y, 1, 4)
            j[("BPA", "", f"{y}-12-31")], j[("BPP", "", f"{y}-12-31")] = self.bpa(y, 4), self.bpp(y, 4)
        return j


# ───────────────────────── os dois formatos de arquivo ──────────────────────

def zip_cvm(doc: str, ano: int, docs: list[dict]) -> zipfile.ZipFile:
    """O zip de dados abertos. docs = [{refer, versao, janelas, capital: (total, tesouraria), receb, id}]."""
    cab = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;GRUPO_DFP;MOEDA;ESCALA_MOEDA;ORDEM_EXERC;%sDT_FIM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ST_CONTA_FIXA"
    linhas: dict[str, list[str]] = {}
    for d in docs:
        for (demo, ini, fim), contas in d["janelas"].items():
            periodo = demo not in ("BPA", "BPP")
            ls = linhas.setdefault(demo, [cab % ("DT_INI_EXERC;" if periodo else "")])
            for cd, (rot, val) in contas.items():
                ls.append(f"{CNPJ};{d['refer']};{d.get('versao', 1)};FICTICIA SA;099999;DF Consolidado;REAL;MIL;ULTIMO;"
                          + (f"{ini};" if periodo else "") + f"{fim};{cd};{rot};{val:.10f};S")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for demo, ls in linhas.items():
            z.writestr(f"{doc.lower()}_cia_aberta_{demo}_con_{ano}.csv", "\r\n".join(ls).encode("latin-1"))
        z.writestr(f"{doc.lower()}_cia_aberta_composicao_capital_{ano}.csv", "\r\n".join(
            ["CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;QT_ACAO_TOTAL_CAP_INTEGR;QT_ACAO_TOTAL_TESOURO"]
            + [f"{CNPJ};{d['refer']};{d.get('versao', 1)};FICTICIA SA;{d['capital'][0]};{d['capital'][1]}"
               for d in docs if d.get("capital")]).encode("latin-1"))
        z.writestr(f"{doc.lower()}_cia_aberta_{ano}.csv", "\r\n".join(
            ["CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;CATEG_DOC;ID_DOC;DT_RECEB;LINK_DOC"]
            + [f"{CNPJ};{d['refer']};{d.get('versao', 1)};FICTICIA SA;099999;{doc};{d.get('id', 1)};{d.get('receb', d['refer'])};http://exemplo.invalid/{d.get('id', 1)}"
               for d in docs]).encode("latin-1"))
    buf.seek(0)
    return zipfile.ZipFile(buf)


# Os três jeitos de escrever o MESMO número que o ENET usa, conforme a entrega (medido nos pacotes de 2026).
def simples(v: float) -> str:
    return f"{v:.0f}"                                   # 416186000


def milhar(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")                # 7.765.000


def decimal(v: float) -> str:
    return f"{v:.0f},0000000000"                        # 423961000,0000000000


def _conta(cd, rot, cols: dict, metodo: str = "", fmt=simples) -> str:
    """fmt = uma função (todas as colunas) ou {coluna: função} (formatos misturados na mesma conta)."""
    de = (lambda c: fmt.get(c, simples)) if isinstance(fmt, dict) else (lambda c: fmt)
    return ("<Conta>" + (f"<Metodo>{metodo}</Metodo>" if metodo else "") + "<ContaFixa>True</ContaFixa>"
            f"<CodigoConta>{cd}</CodigoConta><DescricaoConta>{rot}</DescricaoConta>"
            + "".join(f"<{c}>{de(c)(v)}</{c}>" for c, v in cols.items()) + "</Conta>")


def xml_itr(m: Modelo, ano: int, k: int, versao: int = 1, cnpj: str = CNPJ, escala: str = "2",
            capital=(230_000, 5_000), mexe=None, fmt=simples) -> str:
    """O XML estruturado do ENET para o ITR do trimestre k, com as MESMAS contas de m.itr(ano, k)."""
    j = m.itr(ano, k)
    if mexe:
        mexe(j)
    fim, fa = f"{ano}-{FIM[k]}", f"{ano - 1}-{FIM[k]}"
    br = lambda iso: dt.date.fromisoformat(iso).strftime("%d/%m/%Y")  # noqa: E731

    def secao(tag, demo, colunas: dict, metodo=""):
        cods: dict[str, str] = {}
        for nome, chave in colunas.items():
            for cd, (rot, _) in j.get((demo,) + chave, {}).items():
                cods.setdefault(cd, rot)
        corpo = ""
        for cd, rot in cods.items():
            cols = {nome: j[(demo,) + chave][cd][1] for nome, chave in colunas.items()
                    if cd in j.get((demo,) + chave, {})}
            corpo += _conta(cd, rot, cols, metodo, fmt)
        # uma linha livre que a companhia não usou (o XML real traz centenas delas)
        corpo += f"<Conta><ContaFixa>False</ContaFixa><CodigoConta>{demo[:1]}.99.01</CodigoConta><DescricaoConta />" \
                 + "".join(f"<{c}>0</{c}>" for c in colunas) + "</Conta>"
        return f"<{tag}>{corpo}</{tag}>"

    dre = {"TrimestreAtual": (f"{ano}-{INI[k]}", fim), "AcumuladoExercicioAtual": (f"{ano}-01-01", fim),
           "TrimestreAnterior": (f"{ano - 1}-{INI[k]}", fa), "AcumuladoExercicioAnterior": (f"{ano - 1}-01-01", fa)}
    acum = {"AcumuladoAtualExercicio": (f"{ano}-01-01", fim), "AcumuladoExercicioAnterior": (f"{ano - 1}-01-01", fa)}
    bal = {"TrimestreAtual": ("", fim), "ExercicioAnterior": ("", f"{ano - 1}-12-31")}
    cons = (secao("BalancoPatrimonialAtivo", "BPA", bal) + secao("BalancoPatrimonialPassivo", "BPP", bal)
            + secao("DemonstracaoResultado", "DRE", dre)
            + "<DemonstracaoResultadoAbrangente><Conta><ContaFixa>True</ContaFixa><CodigoConta>4.01</CodigoConta>"
              "<DescricaoConta>Lucro Líquido Consolidado do Período</DescricaoConta><TrimestreAtual>1</TrimestreAtual></Conta>"
              "</DemonstracaoResultadoAbrangente>"
            + secao("DemonstracaoFluxoCaixa", "DFC_MI", acum, "Indireto") + secao("DemonstracaoValorAdicionado", "DVA", acum))
    return ('<?xml version="1.0" encoding="utf-8"?><XmlInformacoesTrimestraisFinanceiras>'
            f"<DadosEmpresa><CodigoCvm>099999</CodigoCvm><CnpjEmpresa>{''.join(c for c in cnpj if c.isdigit())}</CnpjEmpresa></DadosEmpresa>"
            f"<Documento><VersaoDocumento>{versao}</VersaoDocumento><MotivoReapresentacao /></Documento>"
            f"<DadosITR><DataReferencia>{br(fim)}</DataReferencia>"
            f"<DtInicioTrimestreAtual>{br(f'{ano}-{INI[k]}')}</DtInicioTrimestreAtual><DtFimTrimestreAtual>{br(fim)}</DtFimTrimestreAtual>"
            f"<DtInicioExercicioSocialCurso>01/01/{ano}</DtInicioExercicioSocialCurso><DtFimExercicioSocialCurso>31/12/{ano}</DtFimExercicioSocialCurso>"
            f"<DtInicioExercicioSocialAnterior>01/01/{ano - 1}</DtInicioExercicioSocialAnterior><DtFimExercicioSocialAnterior>31/12/{ano - 1}</DtFimExercicioSocialAnterior>"
            f"<Moeda>1</Moeda><EscalaMoeda>{escala}</EscalaMoeda><EscalaQtdAcoes>2</EscalaQtdAcoes>"
            "<Formulario><DadosEmpresa><ComposicaoCapital>"
            f"<CaptalIntegralizado><Ordinarias>{capital[0]}</Ordinarias><QtdeTotalAcoes>{capital[0]}</QtdeTotalAcoes></CaptalIntegralizado>"
            f"<Tesouraria><Ordinarias>{capital[1]}</Ordinarias><QtdeTotalAcoes>{capital[1]}</QtdeTotalAcoes></Tesouraria>"
            "</ComposicaoCapital></DadosEmpresa>"
            "<DfIndividuais><DemonstracaoResultado><Conta><ContaFixa>True</ContaFixa><CodigoConta>3.01</CodigoConta>"
            "<DescricaoConta>Receita (individual, não pode entrar)</DescricaoConta><TrimestreAtual>777</TrimestreAtual></Conta>"
            "</DemonstracaoResultado></DfIndividuais>"
            f"<DfConsolidadas>{cons}</DfConsolidadas></Formulario>"
            "<AnexosDocumento><ImagemObjetoArquivoPdf>QUJD</ImagemObjetoArquivoPdf></AnexosDocumento>"
            "</DadosITR></XmlInformacoesTrimestraisFinanceiras>")


def xml_dfp(m: Modelo, ano: int, versao: int = 1, fmt=decimal, terceiro_ano: bool = True,
            capital=(230_000, 5_000)) -> str:
    """O XML do formulário ANUAL: outra raiz, outro cabeçalho e colunas por exercício. Traz uma 3ª coluna
    (antepenúltimo exercício) que o zip de dados abertos não publica — ela não pode entrar."""
    j = m.dfp(ano)
    cols = {"UltimoExercicio": ano, "PenultimoExercicio": ano - 1}

    def secao(tag, demo, posicao=False, metodo=""):
        chave = (lambda y: (demo, "", f"{y}-12-31")) if posicao else (lambda y: (demo, f"{y}-01-01", f"{y}-12-31"))
        cods: dict[str, str] = {}
        for y in cols.values():
            for cd, (rot, _) in j.get(chave(y), {}).items():
                cods.setdefault(cd, rot)
        corpo = ""
        for cd, rot in cods.items():
            vals = {nome: j[chave(y)][cd][1] for nome, y in cols.items() if cd in j.get(chave(y), {})}
            if terceiro_ano:
                vals["AntepenultimoExercicio"] = 123456.0
            corpo += _conta(cd, rot, vals, metodo, fmt)
        return f"<{tag}>{corpo}</{tag}>"

    cons = (secao("BalancoPatrimonialAtivo", "BPA", True) + secao("BalancoPatrimonialPassivo", "BPP", True)
            + secao("DemonstracaoResultado", "DRE") + secao("DemonstracaoFluxoCaixa", "DFC_MI", metodo="Indireto")
            + secao("DemonstracaoValorAdicionado", "DVA"))
    return ('<?xml version="1.0" encoding="utf-8"?><XmlDemonstracoesFinanceiras>'
            f"<DadosEmpresa><CodigoCvm>099999</CodigoCvm><CnpjEmpresa>{''.join(c for c in CNPJ if c.isdigit())}</CnpjEmpresa></DadosEmpresa>"
            f"<Documento><VersaoDocumento>{versao}</VersaoDocumento><MotivoReapresentacao /></Documento>"
            f"<DadosDFP><DataReferencia>31/12/{ano}</DataReferencia>"
            f"<DtInicioUltimoExercicioSocial>01/01/{ano}</DtInicioUltimoExercicioSocial><DtFimUltimoExercicioSocial>31/12/{ano}</DtFimUltimoExercicioSocial>"
            f"<DtInicioPenultimoExercicioSocial>01/01/{ano - 1}</DtInicioPenultimoExercicioSocial><DtFimPenultimoExercicioSocial>31/12/{ano - 1}</DtFimPenultimoExercicioSocial>"
            f"<DtInicioAntepenultimoExercicioSocialField>01/01/{ano - 2}</DtInicioAntepenultimoExercicioSocialField>"
            f"<DtFimAntepenultimoExercicioSocialField>31/12/{ano - 2}</DtFimAntepenultimoExercicioSocialField>"
            "<Moeda>1</Moeda><EscalaMoeda>2</EscalaMoeda><EscalaQtdAcoes>2</EscalaQtdAcoes>"
            "<Formulario><DadosEmpresa><ComposicaoCapital>"
            f"<CaptalIntegralizado><QtdeTotalAcoes>{capital[0]}</QtdeTotalAcoes></CaptalIntegralizado>"
            f"<Tesouraria><QtdeTotalAcoes>{capital[1]}</QtdeTotalAcoes></Tesouraria>"
            "</ComposicaoCapital></DadosEmpresa>"
            f"<DfConsolidadas>{cons}</DfConsolidadas></Formulario>"
            "</DadosDFP></XmlDemonstracoesFinanceiras>")


def pacote(xml: str, nome: str = "099999ITR30-09-2031v1.xml") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(nome, xml.encode("utf-8"))
        z.writestr("FormularioCadastral.xml", b"<Documento />")
        z.writestr("099999.pdf", b"%PDF-")
    return buf.getvalue()


def _doc(m, ano, k, versao=1, receb=None, ident=None, capital=(230_000, 5_000)):
    j = m.itr(ano, k) if k < 4 else m.dfp(ano)
    return {"refer": f"{ano}-{FIM[k]}", "versao": versao, "janelas": j, "capital": capital,
            "receb": receb or f"{ano + (k == 4)}-{'02-20' if k == 4 else FIM[k]}", "id": ident or (ano * 10 + k)}


def fontes_do_zip(m: Modelo, anos=(2031, 2030)) -> list[dict]:
    """Como a produção: do ano mais recente para o mais antigo, ITR antes do DFP."""
    out = []
    for ano in anos:
        out.append(S.ler_zip(zip_cvm("ITR", ano, [_doc(m, ano, k) for k in (1, 2, 3)]), "ITR", ano, EMP))
        out.append(S.ler_zip(zip_cvm("DFP", ano, [_doc(m, ano, 4)]), "DFP", ano, EMP))
    return out


@pytest.fixture(scope="module")
def modelo():
    return Modelo()


@pytest.fixture(scope="module")
def fontes(modelo):
    return fontes_do_zip(modelo)


def _linhas(fontes, info=None):
    return {l["quarter"]: l for l in S.montar(fontes, {}, [], info)}


# ───────────────────────── dicionário e cadastro ────────────────────────────

def test_dicionario_tem_chave_unica_e_tipo_conhecido():
    assert len(S.CHAVES) == len(set(S.CHAVES))
    assert {d[3] for d in S.DICIONARIO} == {"flow", "stock", "calc"}
    assert set(S.DO_ROBO) <= set(S.CHAVES) and set(S.REVISAVEIS) <= set(S.CHAVES)
    assert all(d[1] and d[4] for d in S.DICIONARIO)                 # todo item tem nome e regra escritos


def test_as_nove_da_cvm_estao_no_cadastro_com_codigo():
    emp = S.empresas()
    assert sorted(e["co"] for e in emp.values()) == ["aura", "cmin", "csn", "gerdau", "irani", "klabin", "suzano",
                                                     "usiminas", "vale"]
    assert all(e["cvm"].isdigit() and len(e["cnpj"]) == 18 for e in emp.values())


# ───────────────────────── montagem ─────────────────────────────────────────

def test_oito_trimestres_com_o_quarto_pelo_ano_menos_nove_meses(fontes, modelo):
    l = _linhas(fontes)
    assert sorted(l) == [f"{a}Q{k}" for a in (2030, 2031) for k in (1, 2, 3, 4)]
    for ano in (2030, 2031):
        for k in (1, 2, 3, 4):
            a, x = modelo.q[(ano, k)], l[f"{ano}Q{k}"]
            assert x["net_revenue"] == pytest.approx(a["rev"]) and x["cogs"] == pytest.approx(-a["cogs"])
            assert x["ebit"] == pytest.approx(a["ebit"]) and x["d_a"] == pytest.approx(a["da"])
            assert x["ebitda"] == pytest.approx(a["ebit"] + a["da"])
            assert x["net_income"] == pytest.approx(a["lucro"] - a["minor"])
            assert x["net_income_consolidated"] == pytest.approx(a["lucro"])
            assert x["ocf"] == pytest.approx(a["ocf"]) and x["capex"] == pytest.approx(a["capex"])
            assert x["fcf"] == pytest.approx(a["ocf"] - a["capex"])
            assert x["div_paid"] == pytest.approx(a["div"])
            assert x["d_a_dva"] == pytest.approx(a["da"])
            assert x["source"] == ("DFP" if k == 4 else "ITR")


def test_balanco_e_contas_derivadas(fontes, modelo):
    x = _linhas(fontes)["2031Q2"]
    caixa = modelo.caixa[(2031, 2)] + 20 * MI
    assert x["cash"] == pytest.approx(caixa) and x["debt"] == 200 * MI
    assert x["net_debt"] == pytest.approx(200 * MI - caixa)
    assert x["wc"] == (32 + 25 - 18) * MI
    assert x["equity_parent"] == pytest.approx(x["equity"] - 10 * MI)
    assert x["sga"] == -14 * MI and x["other_op"] == -1 * MI      # despesa sai negativa, como entregue


def test_ebitda_de_12_meses_so_com_quatro_trimestres_seguidos(fontes, modelo):
    l = _linhas(fontes)
    assert l["2030Q3"]["ebitda_ltm"] is None and l["2030Q3"]["nd_ebitda"] is None
    esperado = sum(modelo.q[(2031, k)]["ebit"] + modelo.q[(2031, k)]["da"] for k in (1, 2, 3, 4))
    assert l["2031Q4"]["ebitda_ltm"] == pytest.approx(esperado)
    assert l["2031Q4"]["nd_ebitda"] == pytest.approx(l["2031Q4"]["net_debt"] / esperado)


def test_dados_limpos_nao_geram_nenhuma_conferencia(fontes):
    info: dict = {}
    linhas = S.montar(fontes, {}, [], info)
    assert S.conferir(linhas, fontes, info) == []


# ───────────────────────── conferências ─────────────────────────────────────

def _com_defeito(mexe, ano=2031, k=2):
    """As fontes com UMA entrega adulterada (o ITR do trimestre k)."""
    m = Modelo()
    docs = [_doc(m, ano, x) for x in (1, 2, 3)]
    mexe(docs[k - 1]["janelas"])
    itr = S.ler_zip(zip_cvm("ITR", ano, docs), "ITR", ano, EMP)
    resto = [f for f in fontes_do_zip(m) if not (f["doc"] == "ITR" and f["ano"] == ano)]
    fontes = sorted([itr] + resto, key=lambda f: (-f["ano"], f["doc"] != "ITR"))
    info: dict = {}
    linhas = S.montar(fontes, {}, [], info)
    return [(c["quarter"], c["check"], c["level"]) for c in S.conferir(linhas, fontes, info)]


def _muda(demo, fim, cd, delta, ini=None):
    def mexe(j):
        for (d, i, f), contas in j.items():
            if d == demo and f == fim and (ini is None or i == ini):
                contas[cd] = (contas[cd][0], contas[cd][1] + delta)
    return mexe


def test_c1_balanco_que_nao_fecha_bloqueia():
    assert ("2031Q2", "C1", "block") in _com_defeito(_muda("BPP", "2031-06-30", "2", 5 * MI))


def test_c2_resultado_que_nao_fecha_bloqueia():
    assert ("2031Q2", "C2", "block") in _com_defeito(_muda("DRE", "2031-06-30", "3.03", 5 * MI, "2031-04-01"))


def test_c3_caixa_do_fluxo_diferente_do_balanco_avisa():
    assert ("2031Q2", "C3", "warn") in _com_defeito(_muda("DFC_MI", "2031-06-30", "6.05.02", 5 * MI))


def test_c5_trimestres_que_nao_somam_os_nove_meses_avisa():
    achou = _com_defeito(_muda("DRE", "2031-09-30", "3.01", 7 * MI, "2031-01-01"), k=3)
    assert ("2031Q3", "C5", "warn") in achou


def test_c6_depreciacao_do_fluxo_diferente_da_dva_avisa():
    assert ("2031Q2", "C6", "warn") in _com_defeito(_muda("DVA", "2031-06-30", "7.04.01", -6 * MI))


def test_formulario_com_os_totais_em_branco_nao_substitui_a_entrega_anterior(modelo):
    """O caso real (Aura, ITR do 2T22): a comparação veio com lucro bruto e EBIT zerados. Vale a entrega original."""
    def em_branco(j):
        for (d, i, f), contas in j.items():
            if d == "DRE" and f == "2030-06-30":
                for cd in ("3.03", "3.04", "3.05", "3.07"):
                    contas[cd] = (contas[cd][0], 0.0)
    docs = [_doc(modelo, 2031, k) for k in (1, 2, 3)]
    em_branco(docs[1]["janelas"])
    itr31 = S.ler_zip(zip_cvm("ITR", 2031, docs), "ITR", 2031, EMP)
    fontes = [itr31] + [f for f in fontes_do_zip(modelo) if not (f["doc"] == "ITR" and f["ano"] == 2031)]
    info: dict = {}
    linhas = S.montar(fontes, {}, [], info)
    x = {l["quarter"]: l for l in linhas}["2030Q2"]
    a = modelo.q[(2030, 2)]
    assert x["gross_profit"] == pytest.approx(a["bruto"]) and x["ebit"] == pytest.approx(a["ebit"])
    notas = [c for c in S.conferir(linhas, fontes, info) if c["check"] == "C2"]
    assert notas and all(c["level"] == "note" and c["quarter"] == "2030Q2" for c in notas)


def test_dre_em_branco_so_quando_as_parcelas_existem():
    assert q.dre_em_branco({"3.01": 500 * MI, "3.02": -300 * MI, "3.03": 0.0})
    assert q.dre_em_branco({"3.01": 500 * MI, "3.02": -300 * MI})                      # total nem veio
    assert not q.dre_em_branco({"3.01": 500 * MI, "3.02": -300 * MI, "3.03": 200 * MI})
    assert not q.dre_em_branco({"3.01": 500 * MI, "3.02": -500 * MI, "3.03": 0.0})     # lucro bruto zero de verdade
    assert not q.dre_em_branco({"3.01": 500 * MI})                                     # sem custo não se prova nada


def test_dva_zerada_fica_vazia_e_nao_zero():
    assert S.met_dva({"7.01": 0.0, "7.04.01": 0.0}) == {"d_a_dva": None, "jcp_declared": None, "dividends_declared": None}
    assert S.met_dva({"7.01": 900.0, "7.04.01": -30.0, "7.08.04.02": 12.0})["d_a_dva"] == 30.0


def test_dividendos_pagos_por_rotulo_e_recebidos_ficam_de_fora():
    rot = {"6.03.01": "Dividendos pagos", "6.03.02": "Juros sobre o capital próprio pagos",
           "6.03.03": "Dividendos recebidos de controladas", "6.03.04": "Captações"}.get
    contas = {"6.03": -40.0, "6.03.01": -30.0, "6.03.02": -15.0, "6.03.03": 9.0, "6.03.04": -4.0}
    assert S._div_pago(contas, lambda cd: rot(cd, "")) == 45.0
    assert S._div_pago({"6.03": 10.0, "6.03.04": 10.0}, lambda cd: rot(cd, "")) == 0.0   # tem o fluxo, não pagou
    assert S._div_pago({}, lambda cd: "") is None                                        # sem o fluxo: não divulgado


def test_fluxo_direto_entra_so_onde_o_indireto_falta():
    f = {"rot": {"dfc_mi": {("X", "a", "b"): {"6.01": "ind"}}, "dfc_md": {("X", "a", "b"): {"6.01": "dir"}, ("X", "c", "d"): {"6.01": "dir"}}},
         "dfc_mi": {("X", "a", "b"): {"6.01": 1.0}}, "dfc_md": {("X", "a", "b"): {"6.01": 2.0}, ("X", "c", "d"): {"6.01": 3.0}},
         "metodo": {}}
    S.juntar_dfc(f)
    assert f["dfc"] == {("X", "a", "b"): {"6.01": 1.0}, ("X", "c", "d"): {"6.01": 3.0}}
    assert f["metodo"] == {("X", "a", "b"): "MI", ("X", "c", "d"): "MD"}


# ───────────────────────── revisões, entregas, instantâneos ─────────────────

def test_revisao_e_o_numero_original_contra_o_que_vale_hoje():
    """O ITR de 2031 reapresenta a receita do 2T30 (+10%): vale o novo, e a revisão guarda os dois."""
    original, revisto = Modelo(), Modelo(fator={(2030, 2): 1.10})
    fontes = [S.ler_zip(zip_cvm("ITR", 2031, [_doc(revisto, 2031, k) for k in (1, 2, 3)]), "ITR", 2031, EMP)] \
        + [f for f in fontes_do_zip(original) if not (f["doc"] == "ITR" and f["ano"] == 2031)]
    vigente = S.montar(fontes, {}, [], {})
    revs = S.revisoes(vigente, S.montar(S.so_originais(fontes), {}, [], {}))
    r = [x for x in revs if x["quarter"] == "2030Q2" and x["key"] == "net_revenue"]
    assert len(r) == 1 and r[0]["original"] == pytest.approx(120 * MI) and r[0]["current"] == pytest.approx(132 * MI)
    assert r[0]["change_pct"] == pytest.approx(10.0)
    assert not [x for x in revs if x["quarter"] == "2031Q2"]             # o próprio período não é revisão


def test_ano_em_que_vale_a_entrega_original(monkeypatch):
    """Decisão do analista (Aura 2021): quando as comparações do ano seguinte não fecham, o ano inteiro fica com os
    documentos do PRÓPRIO ano — trimestres, nove meses e o ano, sem misturar as duas safras."""
    original = Modelo()
    revisto = Modelo(fator={(2030, 1): 1.30, (2030, 3): 0.80})                 # o 2031 reapresenta 2030 torto
    fontes = [S.ler_zip(zip_cvm("ITR", 2031, [_doc(revisto, 2031, k) for k in (1, 2, 3)]), "ITR", 2031, EMP),
              S.ler_zip(zip_cvm("DFP", 2031, [_doc(revisto, 2031, 4)]), "DFP", 2031, EMP)] \
        + [f for f in fontes_do_zip(original) if f["ano"] == 2030]
    so_2030 = {l["quarter"]: l for l in S.montar([f for f in fontes_do_zip(original) if f["ano"] == 2030], {}, [], {})}
    antes = _linhas(fontes)
    assert antes["2030Q1"]["net_revenue"] == pytest.approx(110 * MI * 1.30)    # regra geral: a mais nova vence
    monkeypatch.setattr(q, "SO_ORIGINAL", {(T, 2030)})
    info: dict = {}
    linhas = S.montar(fontes, {}, [], info)
    depois = {l["quarter"]: l for l in linhas}
    for tri in ("2030Q1", "2030Q2", "2030Q3", "2030Q4"):
        for chave in ("net_revenue", "ebit", "net_income", "ocf", "capex", "d_a"):
            assert depois[tri][chave] == pytest.approx(so_2030[tri][chave]), (tri, chave)
    assert depois["2031Q2"]["net_revenue"] == pytest.approx(antes["2031Q2"]["net_revenue"])   # o outro ano não muda
    notas = [c for c in S.conferir(linhas, fontes, info) if c["check"] == "C5" and c["level"] == "note"]
    assert len(notas) == 1 and notas[0]["quarter"] == "2030Q4" and "original 2030 filings" in notas[0]["detail"]


def test_entregas_contam_as_versoes_e_guardam_a_primeira_data(modelo):
    docs = [_doc(modelo, 2031, 1), _doc(modelo, 2031, 2, versao=1, receb="2031-08-10", ident=501),
            _doc(modelo, 2031, 2, versao=2, receb="2031-08-13", ident=502)]
    f = S.ler_zip(zip_cvm("ITR", 2031, docs), "ITR", 2031, EMP)
    e = {x["refer"]: x for x in S.entregas([f])}
    assert e["2031-06-30"]["version"] == 2 and e["2031-06-30"]["versions"] == 2
    assert e["2031-06-30"]["first_received"] == "2031-08-10" and e["2031-06-30"]["last_received"] == "2031-08-13"
    assert e["2031-03-31"]["version"] == 1 and e["2031-03-31"]["versions"] == 1


def test_instantaneo_e_gravado_uma_vez_e_nunca_sobrescrito(tmp_path, fontes):
    novos, velhos = S.instantaneos(fontes, str(tmp_path), EMP)
    assert (novos, velhos) == (8, 0)
    p = tmp_path / EMP[T]["co"] / "ITR_2031-06-30_v1.json.gz"
    corpo = json.loads(gzip.open(p, "rt", encoding="utf-8").read())
    assert corpo["version"] == 1 and {"dre", "dfc", "dva", "bpa", "bpp"} <= set(corpo["statements"])
    antes = p.read_bytes()
    assert S.instantaneos(fontes, str(tmp_path), EMP) == (0, 8) and p.read_bytes() == antes


def test_pacote_da_empresa_vem_em_colunas_alinhadas(fontes):
    info: dict = {}
    linhas = S.montar(fontes, {}, [], info)
    pac = S.pacotes(linhas, S.conferir(linhas, fontes, info), [], S.entregas(fontes), EMP, "2031-12-31")[EMP[T]["co"]]
    assert pac["quarters"][0] == "2030Q1" and pac["quarters"][-1] == "2031Q4" and len(pac["quarters"]) == 8
    assert all(len(v) == 8 for v in pac["metrics"].values()) and set(pac["metrics"]) == set(S.CHAVES)
    assert len(pac["filings"]) == 8 and pac["scale"] == "thousand"


def test_arquivos_do_site_um_por_empresa_mais_dicionario_e_indice(tmp_path, fontes):
    """O que a página das empresas lê: <co>.json + dictionary.json + index.json. Regravar não apaga quem não veio."""
    info: dict = {}
    linhas = S.montar(fontes, {}, [], info)
    pacs = S.pacotes(linhas, S.conferir(linhas, fontes, info), [], S.entregas(fontes), EMP, "2031-12-31")
    co = EMP[T]["co"]
    pasta = str(tmp_path / "company-data")
    ix = S.gravar_site(pacs, pasta, "2031-12-31")
    assert sorted(os.listdir(pasta)) == sorted([f"{co}.json", "dictionary.json", "index.json"])
    with open(os.path.join(pasta, f"{co}.json"), encoding="utf-8") as f:
        assert json.load(f) == pacs[co]                       # o arquivo é o pacote, sem perder nada
    c = ix["companies"][co]
    assert (c["quarters"], c["first"], c["last"], c["regulator"]) == (8, "2030Q1", "2031Q4", "cvm")
    assert c["last_filing"]["quarter"] == "2031Q4" and c["last_filing"]["doc"] == "DFP"
    with open(os.path.join(pasta, "dictionary.json"), encoding="utf-8") as f:
        assert [d["key"] for d in json.load(f)] == list(S.CHAVES)
    assert S.ler_pacotes(pasta) == pacs                       # o índice e o dicionário não são lidos como empresa
    # rodada parcial (nenhuma empresa veio): o arquivo e a linha do índice de quem já estava continuam lá
    ix2 = S.gravar_site({}, pasta, "2032-01-05")
    assert ix2["companies"][co] == c and ix2["generated"] == "2032-01-05"
    assert os.path.exists(os.path.join(pasta, f"{co}.json"))


def test_espinha_e_robo_dao_o_mesmo_numero(modelo):
    """A leitura rápida da espinha × a leitura do quarterly.py no mesmo zip: diferença zero nas colunas do robô."""
    esp, rob = [], []
    for ano in (2031, 2030):
        for doc, ks in (("ITR", (1, 2, 3)), ("DFP", (4,))):
            docs = [_doc(modelo, ano, k) for k in ks]
            esp.append(S.ler_zip(zip_cvm(doc, ano, docs), doc, ano, EMP))
            f = q.ler_zip(zip_cvm(doc, ano, docs), doc)
            f["ano"] = ano
            rob.append(f)
    r = S.contra_o_robo(S.montar(esp, {}, [], {}), q.montar(rob, {}, []))
    assert r["comparados"] > 80 and r["diferentes"] == [] and r["so_robo"] == []


# ───────────────────────── leitor do dia (ENET) ─────────────────────────────

def test_pacote_do_dia_da_as_mesmas_contas_do_zip(modelo):
    for k in (1, 2, 3):
        f_zip = S.ler_zip(zip_cvm("ITR", 2031, [_doc(modelo, 2031, k)]), "ITR", 2031, EMP)
        f_dia = E.ler_xml(xml_itr(modelo, 2031, k), T, CNPJ)
        r = E.comparar(f_dia, f_zip)
        assert r["janelas"] == (10 if k == 1 else 12) and r["contas"] > 100
        assert not (r["diferentes"] or r["so_dia"] or r["so_zip"] or r["sem_janela"] or r["capital"] or r["rotulos"])
        assert f_dia["doc"] == "ITR" and f_dia["refer"] == f"2031-{FIM[k]}" and f_dia["ano"] == 2031


def test_pacote_do_dia_entra_na_frente_e_a_linha_sai_igual(modelo):
    """O 3T31 só existe no pacote do dia (o zip de domingo ainda não tem): a linha nasce dele, igual à do zip."""
    com_zip = _linhas(fontes_do_zip(modelo))["2031Q3"]
    zip_sem_3t = [S.ler_zip(zip_cvm("ITR", 2031, [_doc(modelo, 2031, k) for k in (1, 2)]), "ITR", 2031, EMP)] \
        + [f for f in fontes_do_zip(modelo) if f["ano"] == 2030]
    assert "2031Q3" not in _linhas(zip_sem_3t)
    do_dia = E.ler_xml(xml_itr(modelo, 2031, 3), T, CNPJ)
    x = _linhas([do_dia] + zip_sem_3t)["2031Q3"]
    for chave in S.CHAVES:
        if chave in ("ebitda_ltm", "nd_ebitda"):
            continue
        assert x[chave] == pytest.approx(com_zip[chave]), chave


def test_numero_do_pacote_em_qualquer_dos_tres_formatos():
    """O mesmo sistema grava o número de três jeitos. Ponto = milhar (só em grupos de 3); vírgula = decimal."""
    for texto, valor in (("416186000", 416186000.0), ("7.765.000", 7765000.0), ("423961000,0000000000", 423961000.0),
                         ("-1.234.567,50", -1234567.5), ("825.161", 825161.0), ("0,79", 0.79), ("-14000", -14000.0),
                         ("0", 0.0)):
        assert E._valor(texto) == pytest.approx(valor), texto
    assert E._valor("") is None and E._valor("   ") is None
    for estranho in ("0.79", "1.2345", "1,234,567", "110000.00", "12e3", "abc", "1.234.56"):
        with pytest.raises(E.PacoteRecusado, match="formato inesperado"):
            E._valor(estranho)


def test_formatos_misturados_no_mesmo_pacote_dao_as_mesmas_contas(modelo):
    """Cada coluna num formato (como nos pacotes reais): as contas têm de sair iguais às do zip."""
    f_zip = S.ler_zip(zip_cvm("ITR", 2031, [_doc(modelo, 2031, 3)]), "ITR", 2031, EMP)
    for fmt in (milhar, decimal, {"TrimestreAtual": milhar, "AcumuladoExercicioAtual": decimal,
                                  "AcumuladoAtualExercicio": milhar, "ExercicioAnterior": decimal}):
        r = E.comparar(E.ler_xml(xml_itr(modelo, 2031, 3, fmt=fmt), T, CNPJ), f_zip)
        assert r["janelas"] == 12 and r["contas"] > 100
        assert not (r["diferentes"] or r["so_dia"] or r["so_zip"] or r["sem_janela"] or r["capital"] or r["rotulos"])
    with pytest.raises(E.PacoteRecusado, match="formato inesperado"):
        E.ler_xml(xml_itr(modelo, 2031, 3, fmt=lambda v: f"{v:.2f}"), T, CNPJ)


def test_formulario_anual_do_dia_da_as_mesmas_contas_do_zip(modelo):
    """O DFP tem outra raiz e outro cabeçalho; a 3ª coluna (antepenúltimo ano) fica de fora, como no zip."""
    f_zip = S.ler_zip(zip_cvm("DFP", 2031, [_doc(modelo, 2031, 4)]), "DFP", 2031, EMP)
    f_dia = E.ler_xml(xml_dfp(modelo, 2031), T, CNPJ)
    r = E.comparar(f_dia, f_zip)
    assert f_dia["doc"] == "DFP" and f_dia["refer"] == "2031-12-31" and r["janelas"] == 10 and r["contas"] > 80
    assert not (r["diferentes"] or r["so_dia"] or r["so_zip"] or r["sem_janela"] or r["capital"] or r["rotulos"])
    for chave in ("dre", "dfc_mi", "dva", "bpa", "bpp"):
        assert all(k[2] >= "2030-12-31" for k in f_dia[chave]), chave          # nada de 2029
        assert not any(v == 123456.0 for contas in f_dia[chave].values() for v in contas.values()), chave
    # o 4T31 só existe no DFP do dia: sai pelo ano menos os nove meses, igual ao do zip
    com_zip = _linhas(fontes_do_zip(modelo))["2031Q4"]
    sem_dfp = [f for f in fontes_do_zip(modelo) if not (f["ano"] == 2031 and f["doc"] == "DFP")]
    assert "2031Q4" not in _linhas(sem_dfp)
    x = _linhas([f_dia] + sem_dfp)["2031Q4"]
    for chave in S.CHAVES:
        assert x[chave] == pytest.approx(com_zip[chave]), chave


def test_linha_livre_sem_rotulo_e_o_individual_nao_entram(modelo):
    f = E.ler_xml(xml_itr(modelo, 2031, 2), T, CNPJ)
    k = (T, "2031-04-01", "2031-06-30")
    assert "D.99.01" not in f["dre"][k] and f["dre"][k]["3.01"] == pytest.approx(modelo.q[(2031, 2)]["rev"])
    assert f["metodo"][(T, "2031-01-01", "2031-06-30")] == "MI"
    assert f["capital"] == {(T, "2031-06-30"): (230_000, 5_000)}


def test_fluxo_pelo_metodo_direto_e_reconhecido(modelo):
    f = E.ler_xml(xml_itr(modelo, 2031, 1).replace("<Metodo>Indireto</Metodo>", "<Metodo>Direto</Metodo>"), T, CNPJ)
    assert f["dfc_mi"] == {} and f["metodo"][(T, "2031-01-01", "2031-03-31")] == "MD"


def test_pacote_de_outra_companhia_ou_escala_estranha_e_recusado(modelo):
    with pytest.raises(E.PacoteRecusado, match="outra companhia"):
        E.ler_xml(xml_itr(modelo, 2031, 1, cnpj="11.111.111/0001-11"), T, CNPJ)
    with pytest.raises(E.PacoteRecusado, match="escala"):
        E.ler_xml(xml_itr(modelo, 2031, 1, escala="1"), T, CNPJ)
    with pytest.raises(E.PacoteRecusado, match="desconhecido"):
        E.ler_xml("<InfoFinaDFin><Algo/></InfoFinaDFin>", T, CNPJ)
    with pytest.raises(E.PacoteRecusado, match="desconhecido"):          # a raiz certa sem o cabeçalho do ITR
        E.ler_xml("<XmlInformacoesTrimestraisFinanceiras><Algo/></XmlInformacoesTrimestraisFinanceiras>", T, CNPJ)


def test_pacote_que_nao_e_o_pedido_e_recusado(tmp_path, modelo):
    p = tmp_path / "pacote.zip"
    p.write_bytes(pacote(xml_itr(modelo, 2031, 3, versao=2)))
    item = {"doc": "ITR", "refer": "2031-09-30", "version": 2, "received_at": "2031-10-29T21:27:14", "nsd": "777", "link": "x"}
    f = E.ler_pacote(str(p), T, CNPJ, item)
    assert f["entregas"][0]["version"] == 2 and f["entregas"][0]["received"] == "2031-10-29" and f["receb"] == {}
    with pytest.raises(E.PacoteRecusado, match="não é o pedido"):
        E.ler_pacote(str(p), T, CNPJ, dict(item, version=3))
    vazio = tmp_path / "antigo.zip"
    with zipfile.ZipFile(vazio, "w") as z:
        z.writestr("099999.itr", b"PK")
    with pytest.raises(E.PacoteRecusado, match="formato antigo"):
        E.ler_pacote(str(vazio), T, CNPJ)


def test_servico_ocupado_nao_vira_arquivo_no_cache(tmp_path, monkeypatch, modelo):
    monkeypatch.setattr(E.time, "sleep", lambda s: None)
    chamadas = []

    def ocupado(url):
        chamadas.append(url)
        return b"The HTTP service located at http://127.0.0.1:8182/Download is unavailable."
    with pytest.raises(E.Indisponivel, match="não é um zip"):
        E.baixar_pacote("777", str(tmp_path), ocupado)
    assert len(chamadas) == 3 and not list(tmp_path.rglob("*.zip"))

    bom = pacote(xml_itr(modelo, 2031, 3))
    respostas = [b"<html>erro</html>", bom]
    caminho = E.baixar_pacote("777", str(tmp_path), lambda url: respostas.pop(0))
    assert open(caminho, "rb").read() == bom and respostas == []
    assert E.baixar_pacote("777", str(tmp_path), lambda url: pytest.fail("não devia baixar de novo")) == caminho
    with pytest.raises(E.PacoteRecusado):
        E.baixar_pacote("../x", str(tmp_path), ocupado)


def _lista_b3(itens):
    return json.dumps({"itr": [{"dateTimeReference": r + "T00:00:00", "version": str(v), "delivery": "Apresentação",
                                "deliveryDateTime": quando, "urlSearch": f"https://exemplo.invalid/frmNBC.aspx?NSD={nsd}"}
                               for r, v, quando, nsd in itens], "dfp": None, "fre": 1}).encode("utf-8")


def test_lista_da_b3_vira_entregas_ordenadas():
    bruto = _lista_b3([("2031-03-31", 1, "2031-04-28T19:37:06", 11), ("2031-06-30", 3, "2031-07-31T17:26:03", 12)])
    pedidos = []
    lista = E.listar("002429", 2031, lambda url: pedidos.append(url) or bruto)
    assert [(e["doc"], e["refer"], e["version"], e["nsd"]) for e in lista] == [("ITR", "2031-06-30", 3, "12"),
                                                                              ("ITR", "2031-03-31", 1, "11")]
    import base64
    pedido = json.loads(base64.b64decode(pedidos[0].rsplit("/", 1)[-1]))
    assert pedido == {"codeCVM": "2429", "language": "pt-br", "status": True, "year": 2031}   # sem zeros à esquerda
    with pytest.raises(E.Indisponivel):
        E.listar("2429", 2031, lambda url: b"<html>fora do ar</html>")


def test_novidade_e_so_o_que_o_zip_ainda_nao_tem(tmp_path, monkeypatch, modelo):
    """O zip tem o 1T e o 2T (v1). A B3 lista o 2T v1 (igual), e o 3T v1 (novo) → só o 3T é baixado."""
    monkeypatch.setattr(E.time, "sleep", lambda s: None)
    zip_ = [S.ler_zip(zip_cvm("ITR", 2031, [_doc(modelo, 2031, k) for k in (1, 2)]), "ITR", 2031, EMP)]
    lista = _lista_b3([("2031-06-30", 1, "2031-08-10T08:00:00", 21), ("2031-09-30", 1, "2031-11-09T18:10:00", 22)])
    baixados = []

    def buscar(url):
        if "GetListStructuredReports" in url:
            return lista
        baixados.append(url.rsplit("=", 1)[-1])
        return pacote(xml_itr(modelo, 2031, 3))
    avisos: list = []
    novas = E.novidades(EMP, zip_, dt.date(2031, 11, 10), str(tmp_path), buscar, avisos)
    assert baixados == ["22"] and avisos == []
    assert [(f["doc"], f["refer"], f["version"]) for f in novas] == [("ITR", "2031-09-30", 1)]
    assert novas[0]["receb"] == {(T, "2031-09-30"): dt.date(2031, 11, 9)}
    docs = {(d["refer"], d["version"]): d for d in S.entregas(novas + zip_)}
    assert docs[("2031-09-30", 1)]["last_received"] == "2031-11-09"
    # entrega antiga que o zip não tem (o zip do ano não está no cache) NÃO é "do dia": não baixa o passado
    velha = _lista_b3([("2030-03-31", 1, "2030-05-10T08:00:00", 5)])
    assert E.novidades(EMP, zip_, dt.date(2031, 11, 10), str(tmp_path / "c"),
                       lambda url: velha if "GetList" in url else pytest.fail("baixou entrega antiga")) == []
    # pacote trocado (a B3 aponta o 3T, o arquivo é o 2T) → não entra, e fica o aviso
    avisos2: list = []
    trocado = E.novidades(EMP, zip_, dt.date(2031, 11, 10), str(tmp_path / "b"),
                          lambda url: lista if "GetList" in url else pacote(xml_itr(modelo, 2031, 2)), avisos2)
    assert trocado == [] and len(avisos2) == 1 and "não é o pedido" in avisos2[0]


def test_nota_do_lucro_sai_em_ingles_e_presa_ao_trimestre():
    # o aviso do robô (português, milhar com ponto) → nota da página (inglês, milhar com vírgula, trimestre do fim da janela)
    n = S.nota_do_lucro("XPTO3 2031-04-01→2031-06-30 (ITR): 3.11.01 1.234.000 + 3.11.02 -5.000 ≠ 3.11 1.300.000 — usado o 3.11.01")
    assert n == {"company": "XPTO3", "quarter": "2031Q2", "check": "C4", "level": "warn",
                 "detail": "ITR, window 2031-04-01 to 2031-06-30: shareholders' net income 1,234,000 + minorities -5,000 "
                           "≠ consolidated net income 1,300,000; the shareholders' line is used as filed"}
    # janela do ano (DFP) → 4º trimestre; janela que não fecha trimestre → sem trimestre, mas a nota fica
    assert S.nota_do_lucro("XPTO3 2031-01-01→2031-12-31 (DFP): 3.11.01 9 + 3.11.02 1 ≠ 3.11 11 — usado o 3.11.01")["quarter"] == "2031Q4"
    assert S.nota_do_lucro("XPTO3 2031-01-01→2031-01-31 (ITR): 3.11.01 9 + 3.11.02 1 ≠ 3.11 11 — usado o 3.11.01")["quarter"] == ""
    # formato desconhecido passa como veio, com a empresa na frente
    cru = S.nota_do_lucro("XPTO3 alguma coisa nova")
    assert cru["detail"] == "XPTO3 alguma coisa nova" and cru["company"] == "XPTO3" and cru["quarter"] == ""
    # e é o texto que o robô escreve HOJE: se o quarterly.py mudar a frase, este teste avisa
    fonte = open(os.path.join(BASE, "..", "_shared", "quarterly.py"), encoding="utf-8").read()
    assert "≠ 3.11 " in fonte and "— usado o 3.11.01" in fonte
