"""Harness da suíte de integração (ver GATES.md, "Perfil de testes").

Os testes de integração rodam contra os serviços reais da Nimbus, que precisam estar no ar
(`uv run nimbus-sistemas` e `uv run nimbus-diretorio`, a partir da raiz). O gate `integration`
confere isso antes de rodar.

Política de dados: os sistemas simulados são descartáveis. A fixture `nimbus` devolve um cliente
HTTP para eles, chama `POST /admin/reset` antes do teste e, depois dele, desliga as falhas e volta
ao estado inicial. Nenhum teste altera `dados/`, `nimbus/` ou `testes/`, nem importa `nimbus`.

O Gemini nunca é chamado: a fixture automática `sem_gemini` recusa a resolução de qualquer endereço
`googleapis.com`. O modelo é substituído por um dublê no ponto de troca que a aplicação oferece.

A aplicação entra pelas fixtures `abrir_api` e `api` (acrescentadas pela F01): cada uma monta a
aplicação de `criar_app` sobre uma pasta de dados temporária, com o ciclo de vida executado pelo
`TestClient` do FastAPI. `abrir_api()` pode ser chamada mais de uma vez sobre a mesma pasta, para
simular o reinício da API; tudo o que ela abriu é fechado no fim do teste.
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
from fastapi.testclient import TestClient

from esteira.api import criar_app
from esteira.armazenamento import Armazenamento
from esteira.config import Configuracao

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


class ApiDeTeste:
    """A aplicação da esteira em processo, com o ciclo de vida já executado."""

    def __init__(self, configuracao: Configuracao) -> None:
        self.configuracao = configuracao
        self.cliente = TestClient(criar_app(configuracao))
        self.cliente.__enter__()
        self._aberta = True

    @property
    def armazenamento(self) -> Armazenamento:
        """O armazenamento que a aplicação abriu, para preparar e conferir dados."""
        armazenamento: Armazenamento = self.cliente.app.state.armazenamento  # type: ignore[attr-defined]
        return armazenamento

    def fechar(self) -> None:
        """Encerra a aplicação (como o Ctrl+C); chamar de novo não faz nada."""
        if self._aberta:
            self.cliente.__exit__(None, None, None)
            self._aberta = False


@pytest.fixture
def abrir_api(tmp_path: Path) -> Iterator[Callable[..., ApiDeTeste]]:
    """Fábrica de aplicações sobre a mesma pasta de dados temporária do teste."""
    abertas: list[ApiDeTeste] = []

    def abrir(**ajustes: Any) -> ApiDeTeste:
        campos: dict[str, Any] = {
            "chave_api": "chave-de-teste",
            "url_sistemas": URL_SISTEMAS,
            "url_diretorio": URL_DIRETORIO,
            "dir_dados": tmp_path / "dados",
        }
        api = ApiDeTeste(Configuracao(**{**campos, **ajustes}))
        abertas.append(api)
        return api

    yield abrir
    for api in reversed(abertas):
        api.fechar()


@pytest.fixture
def api(abrir_api: Callable[..., ApiDeTeste]) -> ApiDeTeste:
    """Uma aplicação aberta sobre a pasta de dados temporária do teste."""
    return abrir_api()
