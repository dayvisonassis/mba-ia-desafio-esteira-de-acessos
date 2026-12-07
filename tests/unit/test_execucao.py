"""Testes de unidade de esteira/execucao.py: a causa de `pedido_falhou` (F03) e os criados (F05)."""

from __future__ import annotations

from esteira.diretorio import DiretorioIndisponivel
from esteira.execucao import acessos_criados, causa_do_erro


def encadear(externa: BaseException, causa: BaseException) -> BaseException:
    externa.__cause__ = causa
    return externa


def test_causa_do_erro_prefere_a_excecao_da_esteira_embrulhada_pelo_runner() -> None:
    rede = ConnectionError("All connection attempts failed")
    propria = encadear(DiretorioIndisponivel("diretório indisponível em http://x/mcp"), rede)
    do_runner = encadear(RuntimeError("Dynamic node esteira failed"), propria)

    assert causa_do_erro(do_runner) is propria


def test_causa_do_erro_entra_no_primeiro_item_de_um_grupo_de_excecoes() -> None:
    propria = DiretorioIndisponivel("diretório indisponível")
    grupo = ExceptionGroup("unhandled errors in a TaskGroup", [propria, ValueError("outra")])
    do_runner = encadear(RuntimeError("falhou"), grupo)

    assert causa_do_erro(do_runner) is propria


def test_causa_do_erro_sem_excecao_da_esteira_devolve_a_ultima_causa() -> None:
    raiz = TimeoutError("o modelo não respondeu")
    do_runner = encadear(RuntimeError("Dynamic node esteira failed"), raiz)

    assert causa_do_erro(do_runner) is raiz
    assert causa_do_erro(raiz) is raiz


def test_causa_do_erro_termina_numa_cadeia_circular() -> None:
    primeira = RuntimeError("a")
    segunda = encadear(ValueError("b"), primeira)
    primeira.__cause__ = segunda

    assert causa_do_erro(primeira) is segunda


CALCULADO_BEATRIZ = {
    "email": "beatriz.nunes@nimbus.dev",
    "comuns": [
        {"sistema": "email", "recurso": "beatriz.nunes@nimbus.dev"},
        {"sistema": "github", "recurso": "plataforma"},
        {"sistema": "chat", "recurso": "geral"},
        {"sistema": "nuvem", "recurso": "leitura-basica"},
    ],
    "sensiveis": [
        {"sistema": "github", "recurso": "infraestrutura"},
        {"sistema": "nuvem", "recurso": "deploy-producao"},
    ],
}


def test_acessos_criados_no_fim_do_fluxo_sao_os_gravados_pela_conclusao() -> None:
    estado = {"acessos_criados": ["github:plataforma"], "criados_chat": ["chat:geral"]}

    assert acessos_criados(estado, ["antigo"]) == ["github:plataforma"]


def test_acessos_criados_durante_a_espera_juntam_os_ramos_na_ordem_do_calculo() -> None:
    estado = {
        "acessos": CALCULADO_BEATRIZ,
        "criados_nuvem": ["nuvem:leitura-basica"],
        "criados_chat": ["chat:geral"],
        "criados_email": ["email:beatriz.nunes@nimbus.dev"],
        "criados_github": ["github:plataforma"],
    }

    assert acessos_criados(estado, []) == [
        "email:beatriz.nunes@nimbus.dev",
        "github:plataforma",
        "chat:geral",
        "nuvem:leitura-basica",
    ]


def test_acessos_criados_poem_os_sensiveis_depois_dos_comuns() -> None:
    estado = {
        "acessos": CALCULADO_BEATRIZ,
        "criados_sensiveis": ["nuvem:deploy-producao", "github:infraestrutura"],
        "criados_github": ["github:plataforma"],
    }

    assert acessos_criados(estado, []) == [
        "github:plataforma",
        "github:infraestrutura",
        "nuvem:deploy-producao",
    ]


def test_acessos_criados_sem_ramo_concluido_mantem_os_anteriores() -> None:
    assert acessos_criados({"acessos": CALCULADO_BEATRIZ, "criados_chat": []}, ["x"]) == ["x"]
    assert acessos_criados({}, []) == []
