"""Harness da suíte de unidade (ver GATES.md, "Perfil de testes").

Um teste de unidade roda uma unidade isolada: sem rede, sem os serviços da Nimbus e sem o Gemini.
As chamadas HTTP aos sistemas são substituídas por `httpx.MockTransport`; o diretório e o modelo,
por dublês no ponto de troca que o código oferece. A fixture automática abaixo transforma em erro
qualquer conexão aberta pelas bibliotecas de rede — a síncrona (`socket.create_connection`, usada
pelo httpx) e a assíncrona (`create_connection` do laço do asyncio, usada pelo httpx assíncrono,
pelo cliente MCP e pelo SDK do Gemini) —, para que um teste nunca gaste cota do modelo nem dependa
de serviço no ar. O par de sockets interno que o asyncio cria para o próprio laço não é afetado.
"""

from __future__ import annotations

import asyncio
import socket
from collections.abc import Iterator
from typing import Any

import pytest

MENSAGEM = "teste de unidade não acessa a rede: use um dublê no ponto de troca"


@pytest.fixture(autouse=True)
def sem_rede(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def recusar(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(MENSAGEM)

    async def recusar_assincrono(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(MENSAGEM)

    monkeypatch.setattr(socket, "create_connection", recusar)
    monkeypatch.setattr(asyncio.BaseEventLoop, "create_connection", recusar_assincrono)
    yield
