"""Harness da suíte de integração (ver GATES.md, "Perfil de testes").

Os testes de integração rodam contra os serviços reais da Nimbus, que precisam estar no ar
(`uv run nimbus-sistemas` e `uv run nimbus-diretorio`, a partir da raiz). O gate `integration`
confere isso antes de rodar.

Política de dados: os sistemas simulados são descartáveis. A fixture `nimbus` devolve um cliente
HTTP para eles, chama `POST /admin/reset` antes do teste e, depois dele, desliga as falhas e volta
ao estado inicial. Nenhum teste altera `dados/`, `nimbus/` ou `testes/`, nem importa `nimbus`.

O Gemini nunca é chamado: a fixture automática `sem_gemini` recusa a resolução de qualquer endereço
`googleapis.com`. O modelo é substituído por um dublê no ponto de troca que a aplicação oferece.

A fixture `api` (a aplicação com dublê do modelo e bancos numa pasta temporária) é acrescentada pela
feature F01, que cria a fábrica da aplicação.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

URL_SISTEMAS = os.environ.get("NIMBUS_SISTEMAS_URL", "http://localhost:8100")
URL_DIRETORIO = os.environ.get("NIMBUS_DIRETORIO_URL", "http://localhost:8765/mcp")
SISTEMAS = ("email", "github", "chat", "nuvem")


@pytest.fixture(autouse=True)
def sem_gemini(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    original = socket.getaddrinfo

    def resolver(host: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(host, str) and host.endswith("googleapis.com"):
            raise RuntimeError("teste de integração não chama o Gemini: use o dublê do modelo")
        return original(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", resolver)
    yield


@pytest.fixture
def nimbus() -> Iterator[httpx.Client]:
    """Cliente dos sistemas simulados, em estado inicial e sem falhas ligadas."""
    with httpx.Client(base_url=URL_SISTEMAS, timeout=30) as cliente:
        cliente.post("/admin/reset").raise_for_status()
        yield cliente
        cliente.post("/admin/falhas", json={s: {"modo": "nenhum"} for s in SISTEMAS})
        cliente.post("/admin/reset")


@pytest.fixture
def url_diretorio() -> str:
    return URL_DIRETORIO


@pytest.fixture
def verificador() -> Callable[..., subprocess.CompletedProcess[str]]:
    """Roda `nimbus-verificar` como comando externo (sem importar `nimbus`).

    Uso: `verificador("--pessoa", "carla.mendes@nimbus.dev", "--time", "risco", ...)`; o código de
    saída 0 significa conforme à política.
    """
    pasta = Path(sys.executable).parent
    comando = shutil.which("nimbus-verificar", path=str(pasta)) or shutil.which("nimbus-verificar")
    if comando is None:
        raise RuntimeError("nimbus-verificar não encontrado; rode `uv sync` na raiz")

    def rodar(*argumentos: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [comando, *argumentos],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            check=False,
        )

    return rodar
