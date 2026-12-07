"""Testes de unidade de esteira/politica.py (F04, POL-01; F06, REV-01).

A política entra em memória: a mesma de `dados/politica.json`, escrita à mão aqui. A leitura do
arquivo real fica na suíte de integração (`tests/integration/test_sistemas.py`).
"""

from __future__ import annotations

import pytest

from esteira.politica import (
    Acesso,
    Politica,
    PoliticaIncompleta,
    alvos_de_revogacao,
    calcular_acessos,
)

POLITICA = Politica.model_validate(
    {
        "todos": {"email": True, "canais": ["geral", "avisos"], "papeis_nuvem": ["leitura-basica"]},
        "por_time": {
            "pagamentos": {
                "times_github": ["pagamentos"],
                "canais": ["pagamentos"],
                "papeis_nuvem": ["pagamentos-leitura"],
            },
            "risco": {
                "times_github": ["risco"],
                "canais": ["risco"],
                "papeis_nuvem": ["risco-leitura"],
            },
            "plataforma": {
                "times_github": ["plataforma", "infraestrutura"],
                "canais": ["plataforma"],
                "papeis_nuvem": ["infra-leitura"],
            },
            "dados": {
                "times_github": ["dados"],
                "canais": ["dados"],
                "papeis_nuvem": ["dados-leitura"],
            },
        },
        "por_nivel": {
            "junior": {},
            "pleno": {"papeis_nuvem": ["deploy-homolog"]},
            "senior": {"papeis_nuvem": ["deploy-homolog", "deploy-producao"]},
        },
        "sensiveis": {"times_github": ["infraestrutura"], "papeis_nuvem": ["deploy-producao"]},
    }
)


def rotulos(acessos: list[Acesso]) -> list[str]:
    return [acesso.rotulo for acesso in acessos]


def test_calcular_acessos_da_carla_soma_os_tres_blocos_sem_sensiveis() -> None:
    calculo = calcular_acessos(
        POLITICA, email="carla.mendes@nimbus.dev", time="risco", nivel="pleno"
    )

    assert (rotulos(calculo.comuns), calculo.sensiveis) == (
        [
            "email:carla.mendes@nimbus.dev",
            "github:risco",
            "chat:geral",
            "chat:avisos",
            "chat:risco",
            "nuvem:leitura-basica",
            "nuvem:risco-leitura",
            "nuvem:deploy-homolog",
        ],
        [],
    )


def test_calcular_acessos_da_beatriz_separa_os_sensiveis() -> None:
    calculo = calcular_acessos(
        POLITICA, email="beatriz.nunes@nimbus.dev", time="plataforma", nivel="senior"
    )

    assert rotulos(calculo.comuns) == [
        "email:beatriz.nunes@nimbus.dev",
        "github:plataforma",
        "chat:geral",
        "chat:avisos",
        "chat:plataforma",
        "nuvem:leitura-basica",
        "nuvem:infra-leitura",
        "nuvem:deploy-homolog",
    ]
    assert rotulos(calculo.sensiveis) == ["github:infraestrutura", "nuvem:deploy-producao"]


def test_calcular_acessos_da_renata_junior_nao_ganha_nada_do_nivel() -> None:
    calculo = calcular_acessos(
        POLITICA, email="renata.duarte@nimbus.dev", time="pagamentos", nivel="junior"
    )

    assert rotulos(calculo.comuns) == [
        "email:renata.duarte@nimbus.dev",
        "github:pagamentos",
        "chat:geral",
        "chat:avisos",
        "chat:pagamentos",
        "nuvem:leitura-basica",
        "nuvem:pagamentos-leitura",
    ]


def test_calcular_acessos_conta_uma_vez_o_acesso_repetido_entre_blocos() -> None:
    politica = Politica.model_validate(
        {
            "todos": {"canais": ["geral"], "papeis_nuvem": ["leitura-basica"]},
            "por_time": {"x": {"canais": ["geral", "x"], "papeis_nuvem": ["leitura-basica"]}},
            "por_nivel": {"n": {"email": True, "canais": ["x"]}},
        }
    )

    calculo = calcular_acessos(politica, email="a.b@nimbus.dev", time="x", nivel="n")

    assert rotulos(calculo.comuns) == [
        "email:a.b@nimbus.dev",
        "chat:geral",
        "chat:x",
        "nuvem:leitura-basica",
    ]


def test_calcular_acessos_sem_email_em_nenhum_bloco_nao_cria_conta() -> None:
    politica = Politica.model_validate(
        {"por_time": {"x": {"canais": ["x"]}}, "por_nivel": {"n": {}}}
    )

    calculo = calcular_acessos(politica, email="a.b@nimbus.dev", time="x", nivel="n")

    assert rotulos(calculo.comuns) == ["chat:x"]


def test_calcular_acessos_separa_canal_sensivel() -> None:
    politica = Politica.model_validate(
        {
            "por_time": {"x": {"canais": ["x", "segredos"]}},
            "por_nivel": {"n": {}},
            "sensiveis": {"canais": ["segredos"]},
        }
    )

    calculo = calcular_acessos(politica, email="a.b@nimbus.dev", time="x", nivel="n")

    assert (rotulos(calculo.comuns), rotulos(calculo.sensiveis)) == (["chat:x"], ["chat:segredos"])


def test_calcular_acessos_recusa_time_fora_da_politica() -> None:
    with pytest.raises(PoliticaIncompleta, match="o time juridico não está na política"):
        calcular_acessos(POLITICA, email="a.b@nimbus.dev", time="juridico", nivel="pleno")


def test_calcular_acessos_recusa_nivel_fora_da_politica() -> None:
    with pytest.raises(PoliticaIncompleta, match="o nível estagiario não está na política"):
        calcular_acessos(POLITICA, email="a.b@nimbus.dev", time="risco", nivel="estagiario")


def test_comuns_de_e_resumo_trazem_o_sistema_e_o_detalhe_da_trilha() -> None:
    calculo = calcular_acessos(
        POLITICA, email="beatriz.nunes@nimbus.dev", time="plataforma", nivel="senior"
    )

    assert rotulos(calculo.comuns_de("chat")) == [
        "chat:geral",
        "chat:avisos",
        "chat:plataforma",
    ]
    assert calculo.resumo() == {
        "email": "beatriz.nunes@nimbus.dev",
        "comuns": rotulos(calculo.comuns),
        "sensiveis": ["github:infraestrutura", "nuvem:deploy-producao"],
    }


def test_politica_recusa_bloco_com_campo_desconhecido() -> None:
    with pytest.raises(ValueError, match="sistemas_novos"):
        Politica.model_validate({"todos": {"sistemas_novos": ["x"]}})


def test_alvos_de_revogacao_trazem_todos_os_times_e_canais_da_politica() -> None:
    alvos = alvos_de_revogacao(POLITICA)

    assert alvos.times_github == ["pagamentos", "risco", "plataforma", "infraestrutura", "dados"]
    assert alvos.canais == ["geral", "avisos", "pagamentos", "risco", "plataforma", "dados"]


def test_alvos_de_revogacao_incluem_os_sensiveis_e_os_niveis_sem_repetir() -> None:
    politica = Politica.model_validate(
        {
            "todos": {"canais": ["geral"]},
            "por_time": {"x": {"times_github": ["x"], "canais": ["geral", "x"]}},
            "por_nivel": {"n": {"times_github": ["x", "nivel"], "canais": ["n"]}},
            "sensiveis": {"times_github": ["secreto"], "canais": ["segredos"]},
        }
    )

    alvos = alvos_de_revogacao(politica)

    assert (alvos.times_github, alvos.canais) == (
        ["x", "nivel", "secreto"],
        ["geral", "x", "n", "segredos"],
    )
