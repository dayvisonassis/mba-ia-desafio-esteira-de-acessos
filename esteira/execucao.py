"""Execução dos pedidos pelo `Runner` do ADK e projeção do resultado no armazenamento da API.

Cada pedido é uma sessão do ADK com o mesmo id. `Esteira` abre a sessão e roda o workflow
(`abrir_pedido`), ou devolve a resposta humana a uma pausa pendente como uma `FunctionResponse` de
`adk_request_input` com o id da pendência (`responder`). Ao fim de cada execução (concluída,
pausada ou com erro), o estado da sessão é projetado no `RegistroPedido` que as rotas devolvem.
"""

from __future__ import annotations

import logging
from typing import Any

from google.adk import Runner
from google.adk.sessions.base_session_service import BaseSessionService
from google.adk.sessions.session import Session
from google.genai import types
from pydantic import BaseModel, ValidationError

from esteira.armazenamento import Armazenamento, PedidoInexistente
from esteira.modelos import (
    Pendencia,
    PendenciaAprovacao,
    PendenciaDadoFaltante,
    RegistroPedido,
    RespostaDadoFaltante,
)

NOME_APP = "esteira"
USUARIO = "rh"
FUNCAO_PAUSA = "adk_request_input"

log = logging.getLogger("esteira.execucao")


class PendenciaInexistente(LookupError):
    """Não existe pendência com esse id nesse pedido."""


class RespostaInvalida(ValueError):
    """A resposta não tem o formato do tipo da pendência."""

    def __init__(self, detalhes: list[Any]) -> None:
        super().__init__("resposta fora do formato da pendência")
        self.detalhes = detalhes


FORMATOS_DE_RESPOSTA: dict[str, type[BaseModel]] = {"dado_faltante": RespostaDadoFaltante}


def pendencia_aberta(sessao: Session) -> Pendencia | None:
    """A pausa da sessão que ainda não recebeu resposta, como pendência da API."""
    chamadas: dict[str, dict[str, Any]] = {}
    respondidas: set[str] = set()
    for evento in sessao.events:
        partes = evento.content.parts if evento.content and evento.content.parts else []
        for parte in partes:
            chamada = parte.function_call
            if chamada and chamada.name == FUNCAO_PAUSA and chamada.id:
                chamadas[chamada.id] = dict(chamada.args or {})
            resposta = parte.function_response
            if resposta and resposta.name == FUNCAO_PAUSA and resposta.id:
                respondidas.add(resposta.id)
    abertas = [(i, argumentos) for i, argumentos in chamadas.items() if i not in respondidas]
    if not abertas:
        return None
    interrupcao, argumentos = abertas[-1]
    payload = argumentos.get("payload") or {}
    mensagem = str(argumentos.get("message") or "")
    if payload.get("tipo") == "aprovacao":
        return PendenciaAprovacao(
            id=interrupcao, mensagem=mensagem, gestor=payload["gestor"], acessos=payload["acessos"]
        )
    return PendenciaDadoFaltante(id=interrupcao, mensagem=mensagem)


def projetar(registro: RegistroPedido, sessao: Session | None, *, falhou: bool) -> RegistroPedido:
    """O registro do pedido com a situação, a pendência, o pedido e os acessos da sessão."""
    estado: dict[str, Any] = dict(sessao.state) if sessao else {}
    pendencia = None if falhou or sessao is None else pendencia_aberta(sessao)
    if pendencia is not None:
        situacao = "aguardando_resposta"
    elif not falhou and estado.get("situacao") == "concluido":
        situacao = "concluido"
    else:
        situacao = "falhou"
    return RegistroPedido.model_validate(
        {
            **registro.model_dump(),
            "situacao": situacao,
            "pendencia": pendencia.model_dump() if pendencia else None,
            "pedido": estado.get("pedido") or registro.pedido.model_dump(),
            "criados": estado.get("acessos_criados", registro.criados),
            "revogados": estado.get("acessos_revogados", registro.revogados),
        }
    )


class Esteira:
    """Abre pedidos e responde pendências, um pedido por sessão do ADK."""

    def __init__(
        self, armazenamento: Armazenamento, runner: Runner, sessoes: BaseSessionService
    ) -> None:
        self._armazenamento = armazenamento
        self._runner = runner
        self._sessoes = sessoes

    async def abrir_pedido(self, texto: str) -> RegistroPedido:
        """Grava o pedido, abre a sessão e roda o workflow até concluir ou pausar."""
        registro = self._armazenamento.criar_pedido(texto)
        await self._sessoes.create_session(
            app_name=NOME_APP, user_id=USUARIO, session_id=registro.id
        )
        mensagem = types.Content(role="user", parts=[types.Part(text=texto)])
        return await self._executar(registro, mensagem)

    async def responder(
        self, pedido_id: str, pendencia_id: str, resposta: dict[str, Any]
    ) -> RegistroPedido:
        """Devolve a resposta humana à pausa pendente e continua o workflow."""
        registro = self._armazenamento.obter_pedido(pedido_id)
        if registro is None:
            raise PedidoInexistente(pedido_id)
        pendencia = registro.pendencia
        if pendencia is None or pendencia.id != pendencia_id:
            raise PendenciaInexistente(pendencia_id)
        formato = FORMATOS_DE_RESPOSTA.get(pendencia.tipo)
        if formato is None:
            raise PendenciaInexistente(pendencia_id)
        try:
            conteudo = formato.model_validate(resposta).model_dump()
        except ValidationError as erro:
            raise RespostaInvalida(erro.errors(include_url=False)) from erro
        parte = types.Part(
            function_response=types.FunctionResponse(
                id=pendencia_id, name=FUNCAO_PAUSA, response=conteudo
            )
        )
        return await self._executar(registro, types.Content(role="user", parts=[parte]))

    async def _executar(self, registro: RegistroPedido, mensagem: types.Content) -> RegistroPedido:
        falhou = False
        try:
            async for _ in self._runner.run_async(
                user_id=USUARIO, session_id=registro.id, new_message=mensagem
            ):
                pass
        except Exception:
            log.exception("o pedido %s falhou durante a execução", registro.id)
            falhou = True
        sessao = await self._sessoes.get_session(
            app_name=NOME_APP, user_id=USUARIO, session_id=registro.id
        )
        return self._armazenamento.atualizar_pedido(projetar(registro, sessao, falhou=falhou))
