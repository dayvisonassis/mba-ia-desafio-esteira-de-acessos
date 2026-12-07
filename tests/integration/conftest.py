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
simular o reinício da API; tudo o que ela abriu é fechado no fim do teste. O modelo é sempre um
dublê: `abrir_api(modelo=ModeloFalso(respostas=[...]))`, e sem ele um `ModeloFalso` vazio, que
falha se for chamado. O diretório padrão é o servidor MCP real.

A partir da F04 uma admissão cria acessos de verdade nos sistemas simulados: `abrir_api` depende da
fixture `nimbus`, que reseta os sistemas antes e depois do teste. O cliente dos sistemas padrão é o
real, com a espera da repetição reduzida (`ClienteSistemas(..., espera_inicial=0.01,
espera_maxima=0.05)`); `abrir_api(sistemas=...)` troca o cliente.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
from collections.abc import AsyncGenerator, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field

from esteira.api import criar_app
from esteira.armazenamento import Armazenamento
from esteira.config import Configuracao
from esteira.sistemas import ClienteSistemas

URL_SISTEMAS = os.environ.get("NIMBUS_SISTEMAS_URL", "http://127.0.0.1:8100")
URL_DIRETORIO = os.environ.get("NIMBUS_DIRETORIO_URL", "http://127.0.0.1:8765/mcp")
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


class ModeloFalso(BaseLlm):
    """Dublê do Gemini no ponto de troca do agente: devolve o JSON combinado por trecho do texto.

    `respostas` é uma lista de `(trecho, saída)`; vale a última entrada cujo trecho aparece no
    texto enviado ao modelo (o pedido original seguido das perguntas e respostas). Sem entrada que
    combine, o modelo falha, e o pedido vai a `falhou`. `chamadas` guarda cada texto recebido.
    `erros` é opcional: as exceções que as primeiras chamadas lançam, uma por chamada, antes de o
    modelo passar a responder (por exemplo, um `ServerError` 503 do google-genai).
    """

    model: str = "modelo-falso"
    respostas: list[tuple[str, dict[str, Any]]] = Field(default_factory=list)
    chamadas: list[str] = Field(default_factory=list)
    erros: list[Any] = Field(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        texto = "\n".join(
            parte.text
            for conteudo in llm_request.contents
            for parte in conteudo.parts or []
            if parte.text
        )
        self.chamadas.append(texto)
        if self.erros:
            raise self.erros.pop(0)
        saidas = [saida for trecho, saida in self.respostas if trecho in texto]
        if not saidas:
            raise RuntimeError(f"modelo falso sem resposta para: {texto[:80]!r}")
        conteudo = types.Content(role="model", parts=[types.Part(text=json.dumps(saidas[-1]))])
        yield LlmResponse(content=conteudo)


class ApiDeTeste:
    """A aplicação da esteira em processo, com o ciclo de vida já executado."""

    def __init__(self, configuracao: Configuracao, **pontos_de_troca: Any) -> None:
        self.configuracao = configuracao
        self.cliente = TestClient(criar_app(configuracao, **pontos_de_troca))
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


def sistemas_de_teste() -> ClienteSistemas:
    """O cliente real dos sistemas, com a espera da repetição reduzida para a suíte."""
    return ClienteSistemas(URL_SISTEMAS, espera_inicial=0.01, espera_maxima=0.05)


@pytest.fixture
def abrir_api(tmp_path: Path, nimbus: httpx.Client) -> Iterator[Callable[..., ApiDeTeste]]:
    """Fábrica de aplicações sobre a mesma pasta de dados temporária do teste.

    Depende de `nimbus`: os sistemas simulados são resetados antes e depois do teste.
    """
    abertas: list[ApiDeTeste] = []

    def abrir(
        *,
        modelo: BaseLlm | None = None,
        diretorio: Any = None,
        sistemas: ClienteSistemas | None = None,
        **ajustes: Any,
    ) -> ApiDeTeste:
        campos: dict[str, Any] = {
            "chave_api": "chave-de-teste",
            "url_sistemas": URL_SISTEMAS,
            "url_diretorio": URL_DIRETORIO,
            "dir_dados": tmp_path / "dados",
        }
        api = ApiDeTeste(
            Configuracao(**{**campos, **ajustes}),
            modelo=modelo or ModeloFalso(),
            diretorio=diretorio,
            sistemas=sistemas or sistemas_de_teste(),
        )
        abertas.append(api)
        return api

    yield abrir
    for api in reversed(abertas):
        api.fechar()


@pytest.fixture
def api(abrir_api: Callable[..., ApiDeTeste]) -> ApiDeTeste:
    """Uma aplicação aberta sobre a pasta de dados temporária do teste."""
    return abrir_api()
