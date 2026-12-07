"""Workflow da esteira (Google ADK 2.x).

Grafo da leitura do pedido:

    START → receber → consultar_diretorio → leitor_pedido → conferir_pedido
    conferir_pedido --faltando--> perguntar_rh → leitor_pedido   (até o pedido ficar completo)
    conferir_pedido --completo--> concluir

O agente (`leitor_pedido`) só interpreta o texto. Os nós de código consultam o diretório pelo MCP,
conferem o que o agente leu e decidem o caminho; a pausa para o RH é um `RequestInput`, retomado
quando a API devolve a resposta à mesma sessão.

Trilha (F03): os nós de código registram o que só eles sabem — o catálogo lido e a conferência no
diretório (`diretorio_consultado`), o pedido estruturado já conferido (`pedido_estruturado`) e o fim
(`pedido_concluido`). O texto recebido, as perguntas e as respostas entram pelo `PluginTrilha`. O id
da sessão é o id do pedido.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.events.event_actions import EventActions
from google.adk.events.request_input import RequestInput
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import node
from google.genai import types

from esteira.diretorio import Catalogo, ClienteDiretorio
from esteira.leitura import PedidoLido, conferir, criar_leitor
from esteira.trilha import Trilha

NOME_FLUXO = "esteira"


def texto_da_mensagem(entrada: Any) -> str:
    """O texto de uma mensagem do usuário (o `node_input` do primeiro nó)."""
    if isinstance(entrada, types.Content):
        return "".join(parte.text or "" for parte in entrada.parts or [])
    return str(entrada)


def montar_texto(original: str, conversa: list[dict[str, str]]) -> str:
    """O pedido original seguido das perguntas do sistema e das respostas do RH."""
    linhas = [original]
    for troca in conversa:
        linhas.append(f"Pergunta do sistema: {troca['pergunta']}")
        linhas.append(f"Resposta do RH: {troca['resposta']}")
    return "\n".join(linhas)


def criar_fluxo(diretorio: ClienteDiretorio, modelo: str | BaseLlm, trilha: Trilha) -> Workflow:
    """Monta o workflow da esteira sobre o diretório, o modelo e a trilha dados."""

    async def receber(ctx: Context, node_input: Any) -> str:
        texto = texto_da_mensagem(node_input).strip()
        ctx.state["texto_original"] = texto
        ctx.state["conversa"] = []
        return texto

    async def consultar_diretorio(ctx: Context, node_input: str) -> str:
        catalogo = await diretorio.catalogo()
        ctx.state["catalogo"] = catalogo.model_dump(mode="json")
        detalhe = {
            "consulta": "catalogo",
            "times": [time.id for time in catalogo.times],
            "cargos": [cargo.id for cargo in catalogo.cargos],
            "niveis": list(catalogo.niveis),
        }
        trilha.registrar(ctx.session.id, "diretorio_consultado", detalhe)
        return node_input

    async def conferir_pedido(ctx: Context, node_input: PedidoLido) -> AsyncIterator[Event]:
        catalogo = Catalogo.model_validate(ctx.state["catalogo"])
        conferencia = await conferir(node_input, catalogo, diretorio)
        ctx.state["pedido"] = conferencia.pedido.model_dump(mode="json")
        if conferencia.conferido is None:
            saida = {"pergunta": conferencia.pergunta, "interrupcao": str(uuid.uuid4())}
            yield Event(output=saida, actions=EventActions(route="faltando"))
            return
        conferido = conferencia.conferido.model_dump(mode="json")
        ctx.state["pedido_conferido"] = conferido
        confirmado = {chave: valor for chave, valor in conferido.items() if valor is not None}
        trilha.registrar(
            ctx.session.id, "diretorio_consultado", {"consulta": "conferencia", **confirmado}
        )
        trilha.registrar(ctx.session.id, "pedido_estruturado", ctx.state["pedido"])
        yield Event(output=conferido, actions=EventActions(route="completo"))

    @node(rerun_on_resume=True)
    async def perguntar_rh(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Any]:
        interrupcao = str(node_input["interrupcao"])
        resposta = ctx.resume_inputs.get(interrupcao)
        if resposta is None:
            yield RequestInput(
                interrupt_id=interrupcao,
                message=node_input["pergunta"],
                payload={"tipo": "dado_faltante"},
                response_schema=None,
            )
            return
        texto = str(resposta.get("texto", "") if isinstance(resposta, dict) else resposta).strip()
        conversa = [
            *ctx.state.get("conversa", []),
            {"pergunta": node_input["pergunta"], "resposta": texto},
        ]
        ctx.state["conversa"] = conversa
        yield montar_texto(ctx.state["texto_original"], conversa)

    async def concluir(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        ctx.state["situacao"] = "concluido"
        trilha.registrar(ctx.session.id, "pedido_concluido", {"situacao": "concluido"})
        return {"situacao": "concluido"}

    leitor = criar_leitor(modelo)
    return Workflow(
        name=NOME_FLUXO,
        edges=[
            ("START", receber, consultar_diretorio, leitor, conferir_pedido),
            (conferir_pedido, {"faltando": perguntar_rh, "completo": concluir}),
            (perguntar_rh, leitor),
        ],
    )
