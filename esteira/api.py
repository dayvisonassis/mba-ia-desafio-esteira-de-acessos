"""Aplicação HTTP da esteira (FastAPI), conforme o contrato da API do enunciado.

`criar_app(configuracao)` monta a aplicação: o ciclo de vida abre o armazenamento na pasta de
dados configurada e o fecha no encerramento, e os erros saem em JSON.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from esteira.armazenamento import Armazenamento
from esteira.config import Configuracao
from esteira.modelos import PedidoResposta

MENSAGEM_PEDIDO_INEXISTENTE = "pedido não encontrado"


def pedido_nao_encontrado() -> JSONResponse:
    """Resposta 404 das rotas com `{pedido_id}` quando o pedido não existe."""
    return JSONResponse(status_code=404, content={"erro": MENSAGEM_PEDIDO_INEXISTENTE})


def _armazenamento(request: Request) -> Armazenamento:
    armazenamento: Armazenamento = request.app.state.armazenamento
    return armazenamento


def criar_app(configuracao: Configuracao) -> FastAPI:
    """Monta a aplicação da esteira sobre a configuração dada."""

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        armazenamento = Armazenamento(configuracao.caminho_banco)
        app.state.configuracao = configuracao
        app.state.armazenamento = armazenamento
        try:
            yield
        finally:
            armazenamento.fechar()

    app = FastAPI(
        title="Esteira de acessos da Nimbus",
        description="Pedidos de admissão e desligamento em texto livre, aplicados pela política.",
        lifespan=ciclo_de_vida,
    )

    @app.exception_handler(RequestValidationError)
    async def requisicao_invalida(_: Request, erro: RequestValidationError) -> JSONResponse:
        conteudo = {"erro": "requisição inválida", "detalhes": jsonable_encoder(erro.errors())}
        return JSONResponse(status_code=422, content=conteudo)

    @app.exception_handler(HTTPException)
    async def erro_http(_: Request, erro: HTTPException) -> JSONResponse:
        return JSONResponse(status_code=erro.status_code, content={"erro": str(erro.detail)})

    @app.get(
        "/pedidos/{pedido_id}",
        response_model=PedidoResposta,
        responses={404: {"description": "pedido não encontrado"}},
    )
    async def consultar_pedido(pedido_id: str, request: Request) -> PedidoResposta | JSONResponse:
        registro = _armazenamento(request).obter_pedido(pedido_id)
        if registro is None:
            return pedido_nao_encontrado()
        return registro.para_resposta()

    return app
