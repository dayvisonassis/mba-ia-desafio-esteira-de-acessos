"""Harness da suíte de unidade (ver GATES.md, "Perfil de testes").

Um teste de unidade roda uma unidade isolada: sem rede, sem os serviços da Nimbus e sem o Gemini.
As chamadas HTTP aos sistemas são substituídas por `httpx.MockTransport`; o diretório e o modelo,
por dublês no ponto de troca que o código oferece. A fixture automática abaixo transforma qualquer
tentativa de abrir uma conexão em erro, para que um teste nunca gaste cota do modelo nem dependa de
serviço no ar.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from typing import Any

import pytest


@pytest.fixture(autouse=True)
def sem_rede(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def recusar(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("teste de unidade não acessa a rede: use um dublê no ponto de troca")

    monkeypatch.setattr(socket.socket, "connect", recusar)
    monkeypatch.setattr(socket, "create_connection", recusar)
    yield
