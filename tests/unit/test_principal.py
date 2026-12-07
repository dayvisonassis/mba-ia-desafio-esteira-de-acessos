"""Testes de unidade de esteira/principal.py (F01, superfície RUN-01 no que a unidade decide)."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI

from esteira import principal
from esteira.config import RAIZ_PROJETO, Configuracao, ConfiguracaoInvalida

MENSAGEM = "Defina GOOGLE_API_KEY no arquivo .env (veja o README, seção Como rodar)"
CHAVE = "chave-secreta-de-teste-123"


@pytest.fixture
def servidor(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    chamadas: list[dict[str, Any]] = []

    def rodar(app: Any, **opcoes: Any) -> None:
        chamadas.append({"app": app, **opcoes})

    monkeypatch.setattr(principal, "uvicorn", SimpleNamespace(run=rodar))
    return chamadas


def configuracao_valida(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(principal, "carregar_configuracao", lambda: Configuracao(chave_api=CHAVE))


def configuracao_invalida(monkeypatch: pytest.MonkeyPatch) -> None:
    def recusar() -> Configuracao:
        raise ConfiguracaoInvalida(MENSAGEM)

    monkeypatch.setattr(principal, "carregar_configuracao", recusar)


def test_main_sai_com_codigo_2_quando_a_configuracao_e_invalida(
    monkeypatch: pytest.MonkeyPatch, servidor: list[dict[str, Any]]
) -> None:
    configuracao_invalida(monkeypatch)

    with pytest.raises(SystemExit) as saida:
        principal.main()

    assert saida.value.code == 2


def test_main_explica_no_stderr_como_corrigir_quando_a_configuracao_e_invalida(
    monkeypatch: pytest.MonkeyPatch,
    servidor: list[dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    configuracao_invalida(monkeypatch)

    with pytest.raises(SystemExit):
        principal.main()

    assert capsys.readouterr().err == f"esteira-api: {MENSAGEM}\n"


def test_main_nao_sobe_o_servidor_quando_a_configuracao_e_invalida(
    monkeypatch: pytest.MonkeyPatch, servidor: list[dict[str, Any]]
) -> None:
    configuracao_invalida(monkeypatch)

    with pytest.raises(SystemExit):
        principal.main()

    assert servidor == []


def test_main_sobe_a_aplicacao_em_127_0_0_1_porta_8000(
    monkeypatch: pytest.MonkeyPatch, servidor: list[dict[str, Any]]
) -> None:
    configuracao_valida(monkeypatch)

    principal.main()

    assert [(type(c["app"]), c["host"], c["port"]) for c in servidor] == [
        (FastAPI, "127.0.0.1", 8000)
    ]


def test_main_registra_endereco_modelo_urls_e_pasta_de_dados(
    monkeypatch: pytest.MonkeyPatch,
    servidor: list[dict[str, Any]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    configuracao_valida(monkeypatch)
    caplog.set_level(logging.INFO, logger="esteira")

    principal.main()

    assert caplog.messages == [
        "Esteira de acessos em http://localhost:8000 | modelo gemini-3.1-flash-lite"
        " | sistemas http://127.0.0.1:8100 | diretório http://127.0.0.1:8765/mcp"
        f" | dados em {RAIZ_PROJETO / 'var'}"
    ]


def test_main_nunca_registra_a_chave_no_log(
    monkeypatch: pytest.MonkeyPatch,
    servidor: list[dict[str, Any]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    configuracao_valida(monkeypatch)
    caplog.set_level(logging.DEBUG)

    principal.main()

    assert CHAVE not in caplog.text
