# -*- coding: utf-8 -*-
"""Testes do cadastro único das empresas (_shared/company_registry.py + .json).

O JSON é a fonte; o bloco DADOS do company-registry.js e o SEMEIO de admin/supabase_company_registry.sql são
gerados dele. Estes testes travam: cadastro coerente, arquivos gerados em sincronia, e os nomes que já quebraram
alguma tela (VALE3 → VALE em 21/10/2026). Nenhum teste toca a rede.

Rodar:  python -m pytest tests/test_company_registry.py -q
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "..", "_shared"))
import company_registry as R  # noqa: E402


def setup_function(_):
    R._reg = None                     # cada teste começa do JSON (usar_banco muda o cadastro em memória)


def test_cadastro_coerente():
    assert R.problemas() == []


def test_arquivos_gerados_em_sincronia_com_o_json():
    """Mudou o JSON e esqueceu de rodar `python _shared/company_registry.py --gerar`? Este teste pega."""
    assert R.fora_de_sincronia() == []


def test_as_9_brasileiras_e_as_holdings_pelo_nome_do_robo():
    robo = {"VALE3": "VALE", "CMIN3": "CMIN3", "CSNA3": "CSNA3", "GGBR4": "GGBR4", "USIM5": "USIM5",
            "SUZB3": "SUZB3", "KLBN11": "KLBN11", "RANI3": "RANI3", "AURA33": "AUGO"}
    for filed, sg in robo.items():
        assert R.apelido(R.co_de(filed, "filed"), "sg") == sg, filed
    assert R.co_de("BRAP4", "filed") == "bradespar" and R.apelido("bradespar", "sg") is None


def test_qualquer_nome_acha_a_empresa():
    assert R.co_de("VALE3.SA") == R.co_de("VALE") == R.co_de("vale3") == R.co_de("VALE3") == "vale"
    assert R.co_de("AURA33.SA") == R.co_de("AUGO") == R.co_de("AURA") == "aura"
    assert R.co_de("GGB") == R.co_de("GGBR3") == "gerdau"
    assert R.co_de("CMIN3.SA") == "cmin" and R.co_de("CMPC.SN") == "cmpc"
    assert R.co_de("LUNDIN MINING") == "lundin" and R.co_de("XPTO3") is None and R.co_de("") is None
    assert R.sg_de("VALE3.SA") == "VALE" and R.sg_de("AURA33") == "AUGO" and R.sg_de("BRAP4") is None


def test_o_banco_pode_acrescentar_um_renomear():
    """O gatilho do SQL registra o nome novo do Stock Guide como vigente e guarda o antigo; o robô junta isso."""
    linhas = [{"system": "sg", "alias": "VALEX", "co": "vale", "is_primary": True},
              {"system": "sg", "alias": "VALE", "co": "vale", "is_primary": False}]
    assert R.usar_banco(lambda tabela, params: linhas) is True
    assert R.sg_de("VALE3") == "VALEX" and R.co_de("VALE") == "vale"       # o nome antigo continua achando
    assert R.usar_banco(lambda tabela, params: None) is False               # sem a tabela: segue o JSON


def test_apelido_que_aponta_para_duas_empresas_e_erro():
    reg = R.carregar()
    reg["companies"][1]["aliases"]["yahoo"].append("VALE3.SA")              # cmin roubando o símbolo da Vale
    assert any("duas empresas" in e for e in R.problemas(reg))


def test_busca_restrita_a_um_sistema_nao_aceita_a_chave():
    assert R.co_de("VALE3", "filed") == "vale" and R.co_de("VALE", "filed") is None and R.co_de("vale") == "vale"
