"""Diretório da Nimbus, consultado só pelo servidor MCP (nunca pelo arquivo de dados).

`DiretorioMcp` abre uma sessão MCP por consulta no endereço configurado
(`NIMBUS_DIRETORIO_URL`, padrão `http://127.0.0.1:8765/mcp`); cada consulta fica registrada pelo
próprio servidor em `var/diretorio-consultas.log`.
"""

from __future__ import annotations

from typing import Any, Protocol

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel

from esteira.modelos import Gestor


class TimeDiretorio(BaseModel):
    id: str
    nome: str
    gestor: Gestor


class Cargo(BaseModel):
    id: str
    nome: str


class Catalogo(BaseModel):
    """Os ids válidos do diretório: times (com o gestor), cargos e níveis."""

    times: list[TimeDiretorio]
    cargos: list[Cargo]
    niveis: list[str]


class Colaborador(BaseModel):
    id: str
    nome: str
    email: str
    time: str
    cargo: str
    nivel: str
    situacao: str


class DiretorioIndisponivel(RuntimeError):
    """O servidor MCP do diretório não respondeu."""


class ClienteDiretorio(Protocol):
    """O que a esteira precisa do diretório."""

    async def catalogo(self) -> Catalogo: ...

    async def consultar_time(self, nome_ou_id: str) -> TimeDiretorio | None: ...

    async def consultar_colaborador(self, nome_ou_email: str) -> Colaborador | None: ...


class DiretorioMcp:
    """Cliente do servidor MCP do diretório (`listar_times`, `listar_cargos`, `consultar_*`)."""

    def __init__(self, url: str) -> None:
        self.url = url

    async def _chamar(self, ferramenta: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        try:
            async with (
                streamable_http_client(self.url) as (leitura, escrita, _),
                ClientSession(leitura, escrita) as sessao,
            ):
                await sessao.initialize()
                resultado = await sessao.call_tool(ferramenta, argumentos)
        except Exception as erro:
            raise DiretorioIndisponivel(f"diretório indisponível em {self.url}") from erro
        if resultado.isError or resultado.structuredContent is None:
            raise DiretorioIndisponivel(f"o diretório recusou a consulta {ferramenta}")
        return dict(resultado.structuredContent)

    async def catalogo(self) -> Catalogo:
        times = await self._chamar("listar_times", {})
        cargos = await self._chamar("listar_cargos", {})
        return Catalogo(times=times["times"], cargos=cargos["cargos"], niveis=cargos["niveis"])

    async def consultar_time(self, nome_ou_id: str) -> TimeDiretorio | None:
        resposta = await self._chamar("consultar_time", {"nome_ou_id": nome_ou_id})
        if not resposta.get("encontrado"):
            return None
        return TimeDiretorio.model_validate(resposta)

    async def consultar_colaborador(self, nome_ou_email: str) -> Colaborador | None:
        resposta = await self._chamar("consultar_colaborador", {"nome_ou_email": nome_ou_email})
        if not resposta.get("encontrado"):
            return None
        return Colaborador.model_validate(resposta)
