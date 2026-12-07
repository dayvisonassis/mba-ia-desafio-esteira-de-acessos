"""Execução dos pedidos pelo `Runner` do ADK e projeção do resultado no armazenamento da API.

Cada pedido é uma sessão do ADK com o mesmo id. `Esteira` abre a sessão e roda o workflow
(`abrir_pedido`), ou devolve a resposta humana a uma pausa pendente como uma `FunctionResponse` de
`adk_request_input` com o id da pendência (`responder`). Ao fim de cada execução (concluída,
pausada ou com erro), o estado da sessão é projetado no `RegistroPedido` que as rotas devolvem;
um pedido que termina em `falhou` ganha a etapa `pedido_falhou` na trilha, com a classe e a mensagem
do erro que o derrubou — a menos que o próprio fluxo já a tenha registrado (falha definitiva de um
sistema, F04).
"""

from __future__ import annotations

import asyncio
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
    RespostaAprovacao,
    RespostaDadoFaltante,
)
from esteira.trilha import FUNCAO_PAUSA, Trilha

NOME_APP = "esteira"
USUARIO = "rh"

log = logging.getLogger("esteira.execucao")


class PendenciaInexistente(LookupError):
    """Não existe pendência com esse id nesse pedido."""


class RespostaInvalida(ValueError):
    """A resposta não tem o formato do tipo da pendência."""

    def __init__(self, detalhes: list[Any]) -> None:
        super().__init__("resposta fora do formato da pendência")
        self.detalhes = detalhes


FORMATOS_DE_RESPOSTA: dict[str, type[BaseModel]] = {
    "dado_faltante": RespostaDadoFaltante,
    "aprovacao": RespostaAprovacao,
}
CRIADOS_POR_RAMO = (
    "criados_email",
    "criados_github",
    "criados_chat",
    "criados_nuvem",
    "criados_sensiveis",
)
REVOGADOS_POR_RAMO = ("revogados_email", "revogados_github", "revogados_chat", "revogados_nuvem")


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


def causa_do_erro(erro: BaseException) -> BaseException:
    """A exceção que explica `erro`: a primeira da própria esteira na cadeia de causas, ou a última.

    Segue as causas encadeadas (`__cause__`) e o primeiro item dos grupos de exceções. O `Runner`
    embrulha a falha de um nó numa exceção do ADK; a causa útil é a da esteira
    (`DiretorioIndisponivel`, por exemplo), não a da biblioteca de rede por baixo dela.
    """
    cadeia: list[BaseException] = []
    atual: BaseException | None = erro
    while atual is not None and all(atual is not visto for visto in cadeia):
        cadeia.append(atual)
        if isinstance(atual, BaseExceptionGroup) and atual.exceptions:
            atual = atual.exceptions[0]
        else:
            atual = atual.__cause__
    propria = next((e for e in cadeia if type(e).__module__.startswith("esteira.")), None)
    return propria or cadeia[-1]


def acessos_criados(estado: dict[str, Any], anteriores: list[str]) -> list[str]:
    """Os acessos criados pelo pedido: os do fim do fluxo ou, antes, os dos ramos já concluídos.

    Enquanto um pedido espera o gestor, os ramos comuns já terminaram e gravaram
    `criados_<sistema>`; a lista sai na ordem do cálculo da política (comuns, depois sensíveis).
    """
    if "acessos_criados" in estado:
        return list(estado["acessos_criados"])
    parciais = {rotulo for chave in CRIADOS_POR_RAMO for rotulo in estado.get(chave) or []}
    if not parciais:
        return anteriores
    calculado = estado.get("acessos") or {}
    ordem = [
        f"{acesso['sistema']}:{acesso['recurso']}"
        for acesso in [*calculado.get("comuns", []), *calculado.get("sensiveis", [])]
    ]
    return [rotulo for rotulo in ordem if rotulo in parciais]


def acessos_revogados(estado: dict[str, Any], anteriores: list[str]) -> list[str]:
    """Os acessos revogados pelo pedido: os do fim do fluxo ou, antes, os dos ramos concluídos."""
    if "acessos_revogados" in estado:
        return list(estado["acessos_revogados"])
    parciais = [rotulo for chave in REVOGADOS_POR_RAMO for rotulo in estado.get(chave) or []]
    return parciais or anteriores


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
            "criados": acessos_criados(estado, registro.criados),
            "revogados": acessos_revogados(estado, registro.revogados),
        }
    )


class Esteira:
    """Abre pedidos e responde pendências, um pedido por sessão do ADK."""

    def __init__(
        self,
        armazenamento: Armazenamento,
        runner: Runner,
        sessoes: BaseSessionService,
        trilha: Trilha,
    ) -> None:
        self._armazenamento = armazenamento
        self._runner = runner
        self._sessoes = sessoes
        self._trilha = trilha
        self._travas: dict[str, asyncio.Lock] = {}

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
        """Devolve a resposta humana à pausa pendente e continua o workflow.

        Uma trava por pedido serializa as respostas: a pendência é relida dentro da trava, então
        uma segunda resposta simultânea à mesma pendência a encontra respondida e recebe o `409`.
        """
        trava = self._travas.setdefault(pedido_id, asyncio.Lock())
        async with trava:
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
        erro: BaseException | None = None
        try:
            async for _ in self._runner.run_async(
                user_id=USUARIO, session_id=registro.id, new_message=mensagem
            ):
                pass
        except Exception as excecao:
            log.exception("o pedido %s falhou durante a execução", registro.id)
            erro = excecao
        sessao = await self._sessoes.get_session(
            app_name=NOME_APP, user_id=USUARIO, session_id=registro.id
        )
        projetado = projetar(registro, sessao, falhou=erro is not None)
        falha_registrada = sessao is not None and sessao.state.get("situacao") == "falhou"
        if projetado.situacao == "falhou" and (erro is not None or not falha_registrada):
            self._registrar_falha(registro.id, erro)
        return self._armazenamento.atualizar_pedido(projetado)

    def _registrar_falha(self, pedido_id: str, erro: BaseException | None) -> None:
        if erro is None:
            detalhe = {
                "erro": "SemConclusao",
                "mensagem": "o fluxo terminou sem concluir nem pausar",
            }
        else:
            causa = causa_do_erro(erro)
            detalhe = {"erro": type(causa).__name__, "mensagem": str(causa)}
        self._trilha.registrar(pedido_id, "pedido_falhou", detalhe)
