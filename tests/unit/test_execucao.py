"""Testes de unidade de esteira/execucao.py (F03): a causa registrada em `pedido_falhou`."""

from __future__ import annotations

from esteira.diretorio import DiretorioIndisponivel
from esteira.execucao import causa_do_erro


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
