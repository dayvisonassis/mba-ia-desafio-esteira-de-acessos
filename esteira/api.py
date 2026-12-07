"""Aplicação HTTP da esteira (FastAPI), conforme o contrato da API do enunciado.

`criar_app(configuracao, modelo=None, diretorio=None, sistemas=None)` monta a aplicação. O ciclo de
vida lê a política, abre o armazenamento dos pedidos, as sessões do ADK em SQLite, a trilha (com o
plugin do ADK que a alimenta e a chave da API como segredo a mascarar), o workflow e o `Runner`, e
fecha tudo no encerramento. `modelo`, `diretorio` e `sistemas` são os pontos de troca dos testes:
sem eles, valem o modelo Gemini da configuração, o diretório pelo servidor MCP e o cliente dos
sistemas da Nimbus com a repetição padrão.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from google.adk import Runner
from google.adk.apps.app import App, ResumabilityConfig
from google.adk.models.base_llm import BaseLlm
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from starlette.exceptions import HTTPException

from esteira.armazenamento import Armazenamento, PedidoInexistente
from esteira.config import Configuracao
from esteira.diretorio import ClienteDiretorio, DiretorioMcp
from esteira.execucao import NOME_APP, Esteira, PendenciaInexistente, RespostaInvalida
from esteira.fluxo import criar_fluxo
from esteira.modelos import EntradaTrilha, NovoPedido, PedidoResposta, RespostaPendencia
from esteira.politica import carregar_politica
from esteira.sistemas import ClienteSistemas
from esteira.trilha import PluginTrilha, Trilha

MENSAGEM_PEDIDO_INEXISTENTE = "pedido não encontrado"
MENSAGEM_PENDENCIA_INEXISTENTE = "não existe pendência com esse id nesse pedido"


def pedido_nao_encontrado() -> JSONResponse:
    """Resposta 404 das rotas com `{pedido_id}` quando o pedido não existe."""
    return JSONResponse(status_code=404, content={"erro": MENSAGEM_PEDIDO_INEXISTENTE})


def _armazenamento(request: Request) -> Armazenamento:
    armazenamento: Armazenamento = request.app.state.armazenamento
    return armazenamento


def _esteira(request: Request) -> Esteira:
    esteira: Esteira = request.app.state.esteira
    return esteira


def criar_app(
    configuracao: Configuracao,
    *,
    modelo: str | BaseLlm | None = None,
    diretorio: ClienteDiretorio | None = None,
    sistemas: ClienteSistemas | None = None,
) -> FastAPI:
    """Monta a aplicação da esteira sobre a configuração dada."""

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        politica = carregar_politica()
        armazenamento = Armazenamento(configuracao.caminho_banco)
        sessoes = SqliteSessionService(str(configuracao.caminho_sessoes))
        trilha = Trilha(armazenamento, segredos=[configuracao.chave_api])
        fluxo = criar_fluxo(
            diretorio or DiretorioMcp(configuracao.url_diretorio),
            modelo or configuracao.modelo,
            trilha,
            politica,
            sistemas or ClienteSistemas(configuracao.url_sistemas),
        )
        aplicacao_adk = App(
            name=NOME_APP,
            root_agent=fluxo,
            plugins=[PluginTrilha(trilha)],
            resumability_config=ResumabilityConfig(is_resumable=True),
        )
        runner = Runner(app=aplicacao_adk, session_service=sessoes)
        app.state.configuracao = configuracao
        app.state.armazenamento = armazenamento
        app.state.esteira = Esteira(armazenamento, runner, sessoes, trilha)
        try:
            yield
        finally:
            await runner.close()
            await sessoes.close()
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

    @app.post("/pedidos", status_code=201, response_model=PedidoResposta)
    async def abrir_pedido(corpo: NovoPedido, request: Request) -> PedidoResposta:
        registro = await _esteira(request).abrir_pedido(corpo.texto)
        return registro.para_resposta()

    @app.post(
        "/pedidos/{pedido_id}/respostas",
        response_model=PedidoResposta,
        responses={
            404: {"description": "pedido não encontrado"},
            409: {"description": "sem pendência com esse id"},
        },
    )
    async def responder(
        pedido_id: str, corpo: RespostaPendencia, request: Request
    ) -> PedidoResposta | JSONResponse:
        try:
            registro = await _esteira(request).responder(
                pedido_id, corpo.pendencia_id, corpo.resposta
            )
        except PedidoInexistente:
            return pedido_nao_encontrado()
        except PendenciaInexistente:
            return JSONResponse(status_code=409, content={"erro": MENSAGEM_PENDENCIA_INEXISTENTE})
        except RespostaInvalida as erro:
            conteudo = {"erro": "requisição inválida", "detalhes": jsonable_encoder(erro.detalhes)}
            return JSONResponse(status_code=422, content=conteudo)
        return registro.para_resposta()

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

    @app.get(
        "/pedidos/{pedido_id}/trilha",
        response_model=list[EntradaTrilha],
        responses={404: {"description": "pedido não encontrado"}},
    )
    async def consultar_trilha(
        pedido_id: str, request: Request
    ) -> list[EntradaTrilha] | JSONResponse:
        armazenamento = _armazenamento(request)
        if armazenamento.obter_pedido(pedido_id) is None:
            return pedido_nao_encontrado()
        return armazenamento.listar_trilha(pedido_id)

    return app
