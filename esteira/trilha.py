"""Trilha de auditoria: o registro das etapas de cada pedido e o plugin do ADK que o alimenta.

A trilha tem dois caminhos de entrada:

- `PluginTrilha`, um `BasePlugin` do ADK, registra o que passa pelo `Runner`: o texto recebido
  (`pedido_recebido`), cada pausa `adk_request_input` (`pergunta_rh` ou `aprovacao_solicitada`, pelo
  `tipo` do `payload`) e cada resposta humana a uma pausa (`resposta_rh` ou `decisao_gestor`);
- os nós de código do workflow chamam `Trilha.registrar` para o que só eles sabem (o diretório
  consultado, o pedido estruturado, os acessos calculados, cada chamada aos sistemas, o fim).

A saída do agente não passa pelo plugin como saída de nó (dica do enunciado): por isso o pedido
estruturado entra pelo nó de código que o confere. Quando um pedido é retomado, o ADK reapresenta ao
plugin os eventos já ocorridos; as entradas do plugin usam chaves estáveis (`recebido`,
`pausa:<id>`, `resposta:<id>`), e o armazenamento ignora uma chave que o pedido já tem.

Nenhum segredo chega à trilha: `Trilha.registrar` troca por `***` o valor de cada segredo
configurado (a chave da API) e qualquer trecho no formato de chave do Google. Um segredo com menos
de `TAMANHO_MINIMO_SEGREDO` caracteres não é mascarado: nenhuma chave de API é tão curta, e trocar
um valor curto em todo texto destruiria a trilha (uma chave "x" apagaria cada letra x).
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Sequence
from typing import Any, Protocol

from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.sessions.session import Session
from google.genai import types

from esteira.modelos import Etapa

FUNCAO_PAUSA = "adk_request_input"
MASCARA = "***"
TAMANHO_MINIMO_SEGREDO = 8
PADRAO_CHAVE_GOOGLE = re.compile(r"AIza[0-9A-Za-z_\-]{35}|AQ\.[0-9A-Za-z_\-]{40,}")

log = logging.getLogger("esteira.trilha")


class RegistroDeEtapas(Protocol):
    """O que a trilha precisa do armazenamento (ponto de troca dos testes de unidade)."""

    def registrar_etapa(
        self, pedido_id: str, etapa: Etapa, detalhe: dict[str, Any], *, chave: str
    ) -> bool: ...


def mascarar(valor: Any, segredos: Sequence[str]) -> Any:
    """O valor com cada segredo e cada trecho em formato de chave do Google trocados por `***`.

    Percorre dicionários (chaves e valores), listas e tuplas; outros tipos voltam como vieram.
    Segredos com menos de `TAMANHO_MINIMO_SEGREDO` caracteres são ignorados.
    """
    if isinstance(valor, str):
        for segredo in segredos:
            if len(segredo) >= TAMANHO_MINIMO_SEGREDO:
                valor = valor.replace(segredo, MASCARA)
        return PADRAO_CHAVE_GOOGLE.sub(MASCARA, valor)
    if isinstance(valor, dict):
        return {
            mascarar(chave, segredos): mascarar(item, segredos) for chave, item in valor.items()
        }
    if isinstance(valor, list | tuple):
        return [mascarar(item, segredos) for item in valor]
    return valor


class Trilha:
    """Registra etapas na trilha dos pedidos, sem segredos e sem derrubar o pedido."""

    def __init__(self, armazenamento: RegistroDeEtapas, segredos: Sequence[str] = ()) -> None:
        self._armazenamento = armazenamento
        self._segredos = tuple(segredo for segredo in segredos if segredo)

    def registrar(
        self, pedido_id: str, etapa: Etapa, detalhe: dict[str, Any], *, chave: str | None = None
    ) -> bool:
        """Grava a etapa; devolve `False` quando a chave já existia ou a gravação falhou.

        Sem `chave`, a entrada recebe uma nova. Uma falha de gravação vai para o log e não propaga.
        """
        try:
            return self._armazenamento.registrar_etapa(
                pedido_id,
                etapa,
                mascarar(detalhe, self._segredos),
                chave=chave or uuid.uuid4().hex,
            )
        except Exception:
            log.exception("não foi possível gravar a etapa %s do pedido %s", etapa, pedido_id)
            return False


def _pausas(sessao: Session) -> dict[str, dict[str, Any]]:
    """Os argumentos de cada pausa `adk_request_input` da sessão, pelo id da pausa."""
    pausas: dict[str, dict[str, Any]] = {}
    for evento in sessao.events:
        partes = evento.content.parts if evento.content and evento.content.parts else []
        for parte in partes:
            chamada = parte.function_call
            if chamada and chamada.name == FUNCAO_PAUSA and chamada.id:
                pausas[chamada.id] = dict(chamada.args or {})
    return pausas


class PluginTrilha(BasePlugin):
    """Plugin do ADK que leva à trilha o texto recebido, as pausas e as respostas humanas."""

    def __init__(self, trilha: Trilha) -> None:
        super().__init__(name="trilha")
        self._trilha = trilha

    async def on_user_message_callback(
        self, *, invocation_context: InvocationContext, user_message: types.Content
    ) -> types.Content | None:
        try:
            self._registrar_mensagem(invocation_context.session, user_message)
        except Exception:
            log.exception("o plugin da trilha não registrou a mensagem recebida")
        return None

    async def on_event_callback(
        self, *, invocation_context: InvocationContext, event: Event
    ) -> Event | None:
        try:
            self._registrar_evento(invocation_context.session.id, event)
        except Exception:
            log.exception("o plugin da trilha não registrou um evento")
        return None

    def _registrar_mensagem(self, sessao: Session, mensagem: types.Content) -> None:
        textos: list[str] = []
        for parte in mensagem.parts or []:
            resposta = parte.function_response
            if resposta and resposta.name == FUNCAO_PAUSA and resposta.id:
                self._registrar_resposta(sessao, resposta.id, dict(resposta.response or {}))
            elif parte.text:
                textos.append(parte.text)
        if textos:
            self._trilha.registrar(
                sessao.id, "pedido_recebido", {"texto": "".join(textos)}, chave="recebido"
            )

    def _registrar_resposta(self, sessao: Session, pausa_id: str, resposta: dict[str, Any]) -> None:
        payload = _pausas(sessao).get(pausa_id, {}).get("payload") or {}
        chave = f"resposta:{pausa_id}"
        if payload.get("tipo") == "aprovacao":
            detalhe = {"pendencia_id": pausa_id, "aprovado": resposta.get("aprovado")}
            self._trilha.registrar(sessao.id, "decisao_gestor", detalhe, chave=chave)
            return
        detalhe = {"pendencia_id": pausa_id, "resposta": resposta}
        self._trilha.registrar(sessao.id, "resposta_rh", detalhe, chave=chave)

    def _registrar_evento(self, pedido_id: str, evento: Event) -> None:
        partes = evento.content.parts if evento.content and evento.content.parts else []
        for parte in partes:
            chamada = parte.function_call
            if not (chamada and chamada.name == FUNCAO_PAUSA and chamada.id):
                continue
            argumentos = dict(chamada.args or {})
            payload = argumentos.get("payload") or {}
            mensagem = str(argumentos.get("message") or "")
            chave = f"pausa:{chamada.id}"
            if payload.get("tipo") == "aprovacao":
                detalhe = {
                    "pendencia_id": chamada.id,
                    "mensagem": mensagem,
                    "gestor": payload.get("gestor"),
                    "acessos": payload.get("acessos"),
                }
                self._trilha.registrar(pedido_id, "aprovacao_solicitada", detalhe, chave=chave)
            else:
                detalhe = {"pendencia_id": chamada.id, "mensagem": mensagem}
                self._trilha.registrar(pedido_id, "pergunta_rh", detalhe, chave=chave)
