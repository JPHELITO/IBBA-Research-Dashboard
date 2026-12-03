# -*- coding: utf-8 -*-
"""Testes do leitor da depreciação nas notas explicativas (_shared/cvm_notes.py) e da entrada dela na espinha.

Números FICTÍCIOS (o repositório é público). Os textos imitam o que o pypdf devolve das notas de verdade — com as
armadilhas medidas nos 29 documentos da Aura (traço dentro do rótulo, tabela em positivo e sem a palavra "Total",
colunas a mais na nota, cifrão colado, caractere de controle no lugar do espaço) — mas nenhum valor é de empresa
real. Nenhum teste toca a rede.

Rodar:  python -m pytest tests/test_cvm_notes.py -q
"""
import base64
import io
import os
import sys
import zipfile

import pytest

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "..", "_shared"))
sys.path.insert(0, BASE)
import company_spine as S  # noqa: E402
import cvm_notes as N  # noqa: E402
import test_company_spine as TS  # noqa: E402  (a companhia fictícia e os zips de mentira)

T3, A3 = ("2031-07-01", "2031-09-30"), ("2031-01-01", "2031-09-30")      # trimestre e nove meses
T3A, A3A = ("2030-07-01", "2030-09-30"), ("2030-01-01", "2030-09-30")    # os mesmos, do ano anterior

# formato de 2022 em diante: custos NEGATIVOS, linha "Total", traço dentro de um rótulo e traço como zero
CUSTO = """Nota 20 Custo dos produtos vendidos por natureza
Trimestre findo em 30/09/2031 30/09/2030 Nove meses findos em 30/09/2031 30/09/2030
Custos diretos de minas e usinas – Salários (20.000) (18.000) (58.000) (52.000)
Materiais e serviços (30.500) (28.000) (90.000) (80.000)
Depreciação e amortização (12.345) (11.000) (36.000) (33.000)
Variação de estoques 1.845 – 2.000 (1.000)
Total (61.000) (57.000) (182.000) (166.000)
"""
DESPESAS = """Nota 21 Despesas gerais e administrativas
Salários e encargos (4.000) (3.500) (12.000) (10.000)
Honorários profissionais (1.500) (1.200) (4.100) (3.900)
Depreciação de ativo de direito de uso (300) (280) (900) (800)
Amortização (55) (20) (100) (50)
Total (5.855) (5.000) (17.100) (14.750)
"""
# o formulário e a nota divergem em até 3 (medido) — a trava aceita ±5
DRE = {T3: {"3.02": -61002.0, "3.04.02": -5855.0}, T3A: {"3.02": -57000.0, "3.04.02": -5001.0},
       A3: {"3.02": -182000.0, "3.04.02": -17100.0}, A3A: {"3.02": -165997.0, "3.04.02": -14750.0}}


# ───────────────────────── as peças ─────────────────────────────────────────

def test_numero_so_no_formato_de_tabela():
    assert N.numero("1.234") == 1234 and N.numero("(1.234)") == -1234 and N.numero("-1.234") == -1234
    assert N.numero("987") == 987 and N.numero("12.345.678") == 12345678
    assert all(N.numero(z) == 0 for z in ("-", "–", "—", "(-)"))
    assert N.numero("$7.309") == 7309 and N.numero("442.907$") == 442907 and N.numero("R$1.000") == 1000
    assert N.numero("$-") == 0
    # o que NÃO é número de tabela: ano, data, nota de rodapé, parêntese solto, vírgula decimal, palavra
    assert all(N.numero(x) is None for x in ("2031", "30/09/2031", "(a)", "25)", "17,974", "1.23", "Total", ""))


def test_linha_de_depreciacao_pelo_rotulo():
    for rot in ("Depreciação e amortização", "Depreciação de ativo de direito de uso", "Amortização",
                "Exaustão", "Despesa com depreciação de arrendamento", "Depreciaçãoe amortização"):
        assert N.e_depreciacao(rot), rot
    for rot in ("Salários e encargos", "Variação de estoques", "Custos antes da depreciação", "Total"):
        assert not N.e_depreciacao(rot), rot
    # na 1ª linha da tabela o rótulo vem com o cabeçalho na frente: vale o FIM do rótulo
    assert N.e_depreciacao("Custo por natureza 30/09/2031 30/09/2030 Depreciação e amortização", primeira=True)
    assert not N.e_depreciacao("Depreciação acumulada 30/09/2031 Mão de obra", primeira=True)


def test_casar_cada_janela_numa_coluna_so():
    alvo = {"a": -100.0, "b": -250.0}
    assert N.casar([-100.0, -250.0], alvo) == ["a", "b"]
    assert N.casar([-30.0, -103.0, -70.0, -250.0], alvo) == [None, "a", None, "b"]     # colunas a mais na nota
    assert N.casar([-100.0, -100.0, -250.0], alvo) is None                             # a janela serve a duas colunas
    assert N.casar([-100.0, -300.0], alvo) is None                                     # janela sem coluna
    assert N.casar([-100.0], {"a": -100.0, "b": -100.0}) is None                       # duas janelas na mesma coluna


# ───────────────────────── as duas travas ───────────────────────────────────

def test_tabelas_travadas_dao_a_depreciacao_por_janela():
    r = N.ler_texto(CUSTO + DESPESAS, DRE)["tabelas"]
    assert r["3.02"]["cols"] == [T3, T3A, A3, A3A] and r["3.02"]["linhas_da"] == 1 and len(r["3.02"]["linhas"]) == 4
    assert r["3.02"]["d_a"] == {T3: 12345.0, T3A: 11000.0, A3: 36000.0, A3A: 33000.0}       # sai POSITIVA
    assert r["3.04.02"]["linhas_da"] == 2
    assert r["3.04.02"]["d_a"] == {T3: 355.0, T3A: 300.0, A3: 1000.0, A3A: 850.0}
    # o traço de dentro do rótulo é do rótulo; o traço na coluna é zero
    assert r["3.02"]["linhas"][0][0].endswith("minas e usinas – Salários")
    assert r["3.02"]["linhas"][3] == ("Variação de estoques", [1845.0, 0.0, 2000.0, -1000.0])


def test_soma_que_nao_fecha_deixa_a_tabela_de_fora():
    """Trava B: um algarismo perdido pelo PDF na linha da depreciação quebra a soma — nenhum número sai."""
    torto = CUSTO.replace("(12.345)", "(12.34)").replace("(36.000)", "(3.000)")
    assert "3.02" not in N.ler_texto(torto, DRE)["tabelas"]
    assert "3.02" not in N.ler_texto(CUSTO.replace("(36.000)", "(35.000)"), DRE)["tabelas"]


def test_total_diferente_do_formulario_deixa_a_tabela_de_fora():
    """Trava A: o total da nota tem de ser a conta do formulário em TODAS as janelas (±5)."""
    outro = {**DRE, A3: {"3.02": -182010.0, "3.04.02": -17100.0}}
    r = N.ler_texto(CUSTO + DESPESAS, outro)["tabelas"]
    assert "3.02" not in r and "3.04.02" in r
    sem_conta = {**DRE, T3: {"3.02": -61000.0}}                 # formulário sem a conta numa janela: não trava
    assert "3.04.02" not in N.ler_texto(CUSTO + DESPESAS, sem_conta)["tabelas"]


def test_tabela_antiga_em_positivo_sem_a_palavra_total_e_com_colunas_a_mais():
    """Até 2021: custos em positivo, total sem rótulo, cifrão colado, e a nota traz trimestre + acumulado enquanto o
    formulário (uma reapresentação) só tem o acumulado."""
    texto = """Custo dos produtos vendidos
2030 2029 2030 2029
Mão de obra $7.000 $6.000 $20.000 $18.000
Insumos 9.000 8.000 27.000 24.000
Depreciação e exaustão 3.000 2.500 9.500 8.000
19.000 16.500 56.500 50.000$
Lucro bruto 5.000 4.000 15.000 12.000
"""
    a30, a29 = ("2030-01-01", "2030-06-30"), ("2029-01-01", "2029-06-30")
    r = N.ler_texto(texto, {a30: {"3.02": -56500.0}, a29: {"3.02": -50000.0}})["tabelas"]["3.02"]
    assert r["cols"] == [None, None, a30, a29] and len(r["linhas"]) == 3
    assert r["d_a"] == {a30: 9500.0, a29: 8000.0}


def test_depreciacao_na_primeira_linha_da_tabela():
    texto = "Custo por natureza 30/09/2031 30/09/2030 Depreciação e amortização (1.000) (900) " \
            "Outros custos (2.000) (1.800) Total (3.000) (2.700) fim"
    r = N.ler_texto(texto, {T3: {"3.02": -3000.0}, T3A: {"3.02": -2700.0}})["tabelas"]["3.02"]
    assert r["d_a"] == {T3: 1000.0, T3A: 900.0}


def test_caractere_de_controle_no_lugar_do_espaco():
    assert N.ler_texto((CUSTO + DESPESAS).replace(" ", "\x03"), DRE)["tabelas"]["3.02"]["d_a"][T3] == 12345.0


# ───────────────────────── o documento ──────────────────────────────────────

def test_documento_ok_parcial_e_sem_notas():
    ok = N.ler_documento([{"nome": "notas.pdf", "texto": CUSTO + DESPESAS}], DRE)
    assert ok["status"] == "ok" and ok["faltam"] == [] and ok["tabelas"]["cost"]["pdf"] == "notas.pdf"
    j = {(x["ini"], x["fim"]): x for x in ok["janelas"]}
    assert j[T3]["d_a_cost"] == 12345.0 and j[T3]["d_a_g_and_a"] == 355.0 and j[T3]["d_a"] == 12700.0
    assert j[A3A]["d_a"] == 33850.0 and all(x["completo"] for x in ok["janelas"])
    # nota condensada: só a tabela do custo → a janela sai marcada como incompleta
    parcial = N.ler_documento([{"nome": "itr.pdf", "texto": CUSTO}], DRE)
    assert parcial["status"] == "parcial" and parcial["faltam"] == ["3.04.02"]
    assert all(x["d_a"] == x["d_a_cost"] and not x["completo"] for x in parcial["janelas"])
    # sem a tabela do custo não há número nenhum, mesmo com a das despesas travada
    assert N.ler_documento([{"nome": "x.pdf", "texto": DESPESAS}], DRE) == {
        "status": "sem_notas", "janelas": [], "faltam": ["3.02"]}
    assert N.ler_documento([], DRE)["status"] == "sem_notas"


def test_custo_por_mina_sem_linha_de_depreciacao_nao_vira_depreciacao_zero():
    """A nota de segmentos abre o MESMO custo por mina: trava nas duas, mas não diz nada da depreciação."""
    por_mina = """Custo dos produtos vendidos por segmento
Mina Norte (40.000) (37.000) (120.000) (110.000)
Mina Sul (21.000) (20.000) (62.000) (56.000)
Total (61.000) (57.000) (182.000) (166.000)
"""
    assert N.ler_texto(por_mina, DRE)["tabelas"]["3.02"]["linhas_da"] == 0
    assert N.ler_documento([{"nome": "seg.pdf", "texto": por_mina}], DRE)["status"] == "sem_notas"
    # e, com a tabela certa em outro PDF (ou mais adiante no mesmo), é a certa que vale — em qualquer ordem
    for textos in ([{"nome": "seg.pdf", "texto": por_mina}, {"nome": "notas.pdf", "texto": CUSTO + DESPESAS}],
                   [{"nome": "tudo.pdf", "texto": por_mina + CUSTO + DESPESAS}]):
        r = N.ler_documento(textos, DRE)
        assert r["status"] == "ok" and r["janelas"][0]["d_a_cost"] in (33000.0, 36000.0, 11000.0, 12345.0)
        assert {(x["ini"], x["fim"]): x["d_a_cost"] for x in r["janelas"]}[T3] == 12345.0


def test_janela_repetida_com_o_inicio_errado_conta_uma_vez():
    """A CVM às vezes repete a coluna com a data de início errada (dia 31 em vez do dia 1º)."""
    dre = {("2031-01-01", "2031-03-31"): {"3.02": -900.0}, ("2031-01-31", "2031-03-31"): {"3.02": -900.0},
           ("2030-01-01", "2030-03-31"): {"3.02": -700.0}}
    assert sorted(N._sem_duplicadas(dre)) == [("2030-01-01", "2030-03-31"), ("2031-01-01", "2031-03-31")]
    texto = "Custo 2031 2030 Depreciação (300) (200) Outros (600) (500) Total (900) (700) fim"
    r = N.ler_documento([{"nome": "n.pdf", "texto": texto}], dre)
    assert r["status"] == "parcial" and [x["d_a"] for x in r["janelas"]] == [200.0, 300.0]


# ───────────────────────── o pacote do ENET (PDF embutido) ──────────────────

def _pdf(linhas: list[str]) -> bytes:
    """Um PDF mínimo, de uma página, com o texto dado (uma linha por item)."""
    def esc(s):
        return s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    corpo = "BT /F1 9 Tf 40 800 Td 12 TL\n" + "\n".join(f"({esc(l)}) Tj T*" for l in linhas) + "\nET"
    stream = corpo.encode("cp1252")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, pos = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        pos.append(out.tell())
        out.write(str(i).encode() + b" 0 obj\n" + o + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 6\n0000000000 65535 f \n" + b"".join(f"{p:010d} 00000 n \n".encode() for p in pos))
    out.write(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + str(xref).encode() + b"\n%%EOF\n")
    return out.getvalue()


def _anexos(pdf: bytes, nome="C:\\temp\\NotasExplicativas.pdf") -> bytes:
    return ("<Documento><AnexoPdf><NomeArquivoPdf>" + nome + "</NomeArquivoPdf>\n<ImagemObjetoArquivoPdf>"
            + base64.b64encode(pdf).decode() + "</ImagemObjetoArquivoPdf></AnexoPdf></Documento>").encode("utf-8")


def _pacote_novo(pdf: bytes) -> bytes:
    """2022 em diante: os PDFs vêm dentro do XML único do documento."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("099999ITR30-09-2031v1.xml", _anexos(pdf))
        z.writestr("FormularioCadastral.xml", b"<Documento />")
    return buf.getvalue()


def _pacote_antigo(pdf: bytes) -> bytes:
    """Até 2021: um .itr (que é um zip) com o AnexoDocumento.xml dentro."""
    dentro = io.BytesIO()
    with zipfile.ZipFile(dentro, "w") as z:
        z.writestr("AnexoDocumento.xml", _anexos(pdf))
        z.writestr("InfoFinaDFin.xml", b"<x />")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("099999ITR30-09-2021v1.itr", dentro.getvalue())
    return buf.getvalue()


@pytest.mark.parametrize("monta", [_pacote_novo, _pacote_antigo])
def test_notas_saem_do_pdf_embutido_nos_dois_formatos_de_pacote(tmp_path, monta):
    pytest.importorskip("pypdf")
    p = tmp_path / "pacote.zip"
    p.write_bytes(monta(_pdf((CUSTO + DESPESAS).splitlines())))
    textos = N.textos_do_pacote(str(p))
    assert [t["nome"] for t in textos] == ["NotasExplicativas.pdf"]
    r = N.ler_documento(textos, DRE)
    assert r["status"] == "ok" and {(x["ini"], x["fim"]): x["d_a"] for x in r["janelas"]}[T3] == 12700.0


def test_pdf_ilegivel_nao_derruba_a_leitura(tmp_path):
    pytest.importorskip("pypdf")
    p = tmp_path / "pacote.zip"
    p.write_bytes(_pacote_novo(b"isto nao e um pdf"))
    textos = N.textos_do_pacote(str(p))
    assert len(textos) == 1 and textos[0]["texto"] == "" and textos[0]["erro"]
    assert N.ler_documento(textos, DRE)["status"] == "sem_notas"


# ───────────────────────── a entrada na espinha ─────────────────────────────

class SemDepreciacao(TS.Modelo):
    """A companhia fictícia entregando como a Aura: o fluxo de caixa não discrimina a depreciação e a DVA vem zerada."""

    def dfc(self, ano, k1, k2):
        d = super().dfc(ano, k1, k2)
        d["6.01.01.02"] = ("Itens que não afetam o caixa", d["6.01.01.02"][1])
        return d

    def dva(self, ano, k1, k2):
        return {cd: (rot, 0.0) for cd, (rot, _) in super().dva(ano, k1, k2).items()}


def _janela(m, ano, k1, k2, so_custo=False, ga=1.0):
    """Uma janela do livro: a depreciação do modelo, com 1 (R$ mil) dela nas despesas gerais e administrativas."""
    custo = m.soma(ano, k1, k2)["da"] - ga * (k2 - k1 + 1)
    return {"ini": f"{ano}-{TS.INI[k1]}", "fim": f"{ano}-{TS.FIM[k2]}", "d_a_cost": custo,
            **({} if so_custo else {"d_a_g_and_a": ga * (k2 - k1 + 1)}),
            "d_a": custo if so_custo else custo + ga * (k2 - k1 + 1), "completo": not so_custo}


def _livro(m, parciais=()):
    """Cada ITR com o trimestre e o acumulado (e os do ano anterior, como comparação); cada DFP com o ano."""
    docs = []
    for ano in (2031, 2030):
        for k in (1, 2, 3):
            sc = (ano, k) in parciais
            js = [_janela(m, y, k, k, sc) for y in (ano, ano - 1) if (y, 1) in m.q]
            js += [_janela(m, y, 1, k, sc) for y in (ano, ano - 1) if (y, 1) in m.q and k > 1]
            docs.append({"t": TS.T, "doc": "ITR", "ano": ano, "refer": f"{ano}-{TS.FIM[k]}", "version": 1,
                         "nsd": str(ano * 10 + k), "status": "parcial" if sc else "ok", "janelas": js})
        docs.append({"t": TS.T, "doc": "DFP", "ano": ano, "refer": f"{ano}-12-31", "version": 1, "nsd": str(ano * 10 + 4),
                     "status": "ok", "janelas": [_janela(m, y, 1, 4) for y in (ano, ano - 1) if (y, 1) in m.q]})
    return {"version": N.VERSAO, "docs": docs}


@pytest.fixture()
def como_a_aura(monkeypatch):
    monkeypatch.setattr(S, "NOTAS_DA", {TS.T})
    m = SemDepreciacao()
    return m, TS.fontes_do_zip(m)


def test_sem_o_livro_a_companhia_fica_sem_depreciacao_e_sem_ebitda(como_a_aura):
    m, fontes = como_a_aura
    assert S.juntar_notas(fontes, None) == 0
    l = TS._linhas(fontes)
    assert all(x["d_a"] is None and x["ebitda"] is None and x["_d_a_src"] is None for x in l.values())


def test_depreciacao_das_notas_entra_por_trimestre_e_o_quarto_e_o_ano_menos_os_nove_meses(como_a_aura):
    m, fontes = como_a_aura
    assert S.juntar_notas(fontes, _livro(m)) > 0
    l = TS._linhas(fontes)
    for ano in (2030, 2031):
        for k in (1, 2, 3, 4):
            a, x = m.q[(ano, k)], l[f"{ano}Q{k}"]
            assert x["d_a"] == pytest.approx(a["da"]) and x["_d_a_src"] == "notes", (ano, k)
            assert x["ebitda"] == pytest.approx(a["ebit"] + a["da"])
            assert x["d_a_dva"] is None                                    # a DVA zerada segue vazia
    assert l["2031Q4"]["ebitda_ltm"] == pytest.approx(sum(m.q[(2031, k)]["ebit"] + m.q[(2031, k)]["da"]
                                                          for k in (1, 2, 3, 4)))


def test_quem_informa_a_depreciacao_no_fluxo_de_caixa_nao_e_tocado_pelas_notas(monkeypatch):
    monkeypatch.setattr(S, "NOTAS_DA", {TS.T})
    m = TS.Modelo()
    fontes = TS.fontes_do_zip(m)
    livro = _livro(m)
    for d in livro["docs"]:
        for j in d["janelas"]:
            j["d_a"] *= 3                                                  # um livro "errado" de propósito
    S.juntar_notas(fontes, livro)
    l = TS._linhas(fontes)
    assert all(x["_d_a_src"] is None for x in l.values())
    assert l["2031Q2"]["d_a"] == pytest.approx(m.q[(2031, 2)]["da"])


def test_empresa_fora_da_lista_nao_recebe_nota_nenhuma():
    m = SemDepreciacao()
    fontes = TS.fontes_do_zip(m)
    assert TS.T not in S.NOTAS_DA and S.juntar_notas(fontes, _livro(m)) == 0
    assert all(x["d_a"] is None for x in TS._linhas(fontes).values())


def test_nota_so_com_o_custo_tapa_o_buraco_e_a_completa_vence(como_a_aura):
    """Os ITRs de 2031 vêm condensados (só a tabela do custo). O 1T31 e o 2T31 não têm outra fonte: saem só com o
    custo, marcados. O 3T30 também é condensado, mas o ITR de 2031 NÃO o cobre melhor — e o ano fechado (DFP) é
    completo: o 4T herda a marca de quem entrou na conta (ano − nove meses)."""
    m, fontes = como_a_aura
    S.juntar_notas(fontes, _livro(m, parciais={(2031, 1), (2031, 2), (2031, 3)}))
    l = TS._linhas(fontes)
    for k in (1, 2, 3):
        x = l[f"2031Q{k}"]
        assert x["_d_a_src"] == "notes_cost_only" and x["d_a"] == pytest.approx(m.q[(2031, k)]["da"] - 1.0)
    # 4T31 = ano (completo, do DFP) − nove meses (só custo): o número existe, mas leva a marca
    assert l["2031Q4"]["_d_a_src"] == "notes_cost_only"
    assert l["2031Q4"]["d_a"] == pytest.approx(m.q[(2031, 4)]["da"] + 3.0)
    # 2030 inteiro veio completo dos documentos de 2030: as comparações só-custo dos ITRs de 2031 não o rebaixam
    for k in (1, 2, 3, 4):
        assert l[f"2030Q{k}"]["_d_a_src"] == "notes" and l[f"2030Q{k}"]["d_a"] == pytest.approx(m.q[(2030, k)]["da"])


def test_pacote_da_empresa_diz_de_onde_veio_a_depreciacao(como_a_aura):
    m, fontes = como_a_aura
    S.juntar_notas(fontes, _livro(m, parciais={(2031, 3)}))
    info: dict = {}
    linhas = S.montar(fontes, {}, [], info)
    emp = {TS.T: TS.EMP[TS.T]}
    pac = S.pacotes(linhas, S.conferir(linhas, fontes, info), [], S.entregas(fontes), emp, "2031-12-31")[emp[TS.T]["co"]]
    assert len(pac["d_a_source"]) == len(pac["quarters"]) == 8
    por = dict(zip(pac["quarters"], pac["d_a_source"]))
    assert por["2031Q2"] == "notes" and por["2031Q3"] == "notes_cost_only" and por["2031Q4"] == "notes_cost_only"
    assert "notes to the financial statements" in pac["metric_notes"]["d_a"] and "2031Q3" in pac["metric_notes"]["ebitda"]
    # quem informa a depreciação no formulário não ganha o campo
    limpo = TS.fontes_do_zip(TS.Modelo())
    S.juntar_notas(limpo, None)
    info2: dict = {}
    l2 = S.montar(limpo, {}, [], info2)
    assert "d_a_source" not in S.pacotes(l2, [], [], S.entregas(limpo), emp, "2031-12-31")[emp[TS.T]["co"]]
