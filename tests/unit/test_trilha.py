"""Testes de unidade de esteira/trilha.py (F03, superfície TRI-01).

O armazenamento é a fronteira (SQLite em disco): entra pelo ponto de troca `RegistroDeEtapas`, com
um falso que guarda o que recebe e, como a tabela real, ignora uma chave que o pedido já tem. As
sessões e os eventos são os objetos de dados do próprio ADK, montados em memória.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pytest
from google.adk.events.event import Event
from google.adk.sessions.session import Session
from google.genai import types

from esteira.trilha import PluginTrilha, Trilha, mascarar

CHAVE_API = "chave-configurada-do-teste"
CHAVE_GOOGLE = "AIza" + "B" * 35
CHAVE_GOOGLE_NOVA = "AQ." + "c" * 44


class ArmazenamentoFalso:
    """Guarda cada etapa recebida; uma chave repetida no mesmo pedido não grava (como o UNIQUE)."""

    def __init__(self) -> None:
        self.entradas: list[dict[str, Any]] = []

    def registrar_etapa(
        self, pedido_id: str, etapa: str, detalhe: dict[str, Any], *, chave: str
    ) -> bool:
        if any(e["pedido_id"] == pedido_id and e["chave"] == chave for e in self.entradas):
            return False
        self.entradas.append(
            {"pedido_id": pedido_id, "etapa": etapa, "detalhe": detalhe, "chave": chave}
        )
        return True


class ArmazenamentoQuebrado:
    def registrar_etapa(self, *_args: Any, **_kwargs: Any) -> bool:
        raise OSError("disco cheio")


def pausa(pausa_id: str, mensagem: str, payload: dict[str, Any]) -> Event:
    chamada = types.FunctionCall(
        id=pausa_id, name="adk_request_input", args={"message": mensagem, "payload": payload}
    )
    return Event(author="esteira", content=types.Content(parts=[types.Part(function_call=chamada)]))


def resposta(pausa_id: str, conteudo: dict[str, Any]) -> types.Content:
    funcao = types.FunctionResponse(id=pausa_id, name="adk_request_input", response=conteudo)
    return types.Content(role="user", parts=[types.Part(function_response=funcao)])


def contexto(pedido_id: str = "pedido-1", eventos: list[Event] | None = None) -> Any:
    sessao = Session(id=pedido_id, app_name="esteira", user_id="rh", events=eventos or [])
    return SimpleNamespace(session=sessao)


def plugin() -> tuple[PluginTrilha, ArmazenamentoFalso]:
    armazenamento = ArmazenamentoFalso()
    return PluginTrilha(Trilha(armazenamento, segredos=[CHAVE_API])), armazenamento


def etapas(armazenamento: ArmazenamentoFalso) -> list[tuple[str, str, dict[str, Any]]]:
    return [(e["etapa"], e["chave"], e["detalhe"]) for e in armazenamento.entradas]


APROVACAO = {
    "tipo": "aprovacao",
    "gestor": {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"},
    "acessos": ["github:infraestrutura", "nuvem:deploy-producao"],
}


def test_mascarar_troca_a_chave_configurada_em_textos_aninhados() -> None:
    detalhe = {
        "erro": f"falhou com a chave {CHAVE_API} no cabeçalho",
        "lista": ["ok", f"x{CHAVE_API}y"],
        CHAVE_API: 1,
    }

    assert mascarar(detalhe, [CHAVE_API]) == {
        "erro": "falhou com a chave *** no cabeçalho",
        "lista": ["ok", "x***y"],
        "***": 1,
    }


def test_mascarar_troca_trechos_no_formato_de_chave_do_google() -> None:
    texto = f"chaves {CHAVE_GOOGLE} e {CHAVE_GOOGLE_NOVA} vazaram"

    assert mascarar({"mensagem": texto}, []) == {"mensagem": "chaves *** e *** vazaram"}


def test_mascarar_deixa_o_resto_como_veio() -> None:
    detalhe = {"tipo": "admissao", "pessoa": "Carla Mendes", "nivel": None, "tentativa": 2}

    assert mascarar(detalhe, [CHAVE_API, ""]) == detalhe


def test_mascarar_ignora_segredo_curto_demais_para_ser_chave() -> None:
    detalhe = {"texto": "Admissão da Carla Mendes, texto com x e chave1"}

    assert mascarar(detalhe, ["x", "chave1"]) == detalhe
    assert mascarar({"texto": "a chave12 vazou"}, ["chave12x"]) == {"texto": "a chave12 vazou"}
    assert mascarar({"texto": "a chave123 vazou"}, ["chave123"]) == {"texto": "a *** vazou"}


def test_registrar_grava_o_detalhe_mascarado_com_a_chave_dada() -> None:
    armazenamento = ArmazenamentoFalso()

    gravou = Trilha(armazenamento, segredos=[CHAVE_API]).registrar(
        "pedido-1", "pedido_falhou", {"mensagem": f"recusada: {CHAVE_API}"}, chave="falha"
    )

    assert (gravou, armazenamento.entradas) == (
        True,
        [
            {
                "pedido_id": "pedido-1",
                "etapa": "pedido_falhou",
                "detalhe": {"mensagem": "recusada: ***"},
                "chave": "falha",
            }
        ],
    )


def test_registrar_sem_chave_usa_uma_chave_nova_a_cada_vez() -> None:
    armazenamento = ArmazenamentoFalso()
    trilha = Trilha(armazenamento)

    primeira = trilha.registrar("pedido-1", "chamada_sistema", {"tentativa": 1})
    segunda = trilha.registrar("pedido-1", "chamada_sistema", {"tentativa": 1})

    chaves = [e["chave"] for e in armazenamento.entradas]
    assert (primeira, segunda, len(chaves), len(set(chaves))) == (True, True, 2, 2)


def test_registrar_falha_de_gravacao_vai_para_o_log_e_nao_propaga(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR, logger="esteira.trilha"):
        gravou = Trilha(ArmazenamentoQuebrado()).registrar("pedido-1", "pedido_concluido", {})

    assert gravou is False
    assert "pedido_concluido" in caplog.text and "pedido-1" in caplog.text


async def test_plugin_registra_o_texto_recebido_como_pedido_recebido() -> None:
    plugin_trilha, armazenamento = plugin()
    mensagem = types.Content(role="user", parts=[types.Part(text="Admissão da Carla Mendes")])

    devolvido = await plugin_trilha.on_user_message_callback(
        invocation_context=contexto(), user_message=mensagem
    )

    assert devolvido is None
    assert etapas(armazenamento) == [
        ("pedido_recebido", "recebido", {"texto": "Admissão da Carla Mendes"})
    ]


async def test_plugin_registra_a_pausa_de_dado_faltante_como_pergunta_rh() -> None:
    plugin_trilha, armazenamento = plugin()
    evento = pausa("p1", "Qual é o time de Rodrigo Salles?", {"tipo": "dado_faltante"})

    devolvido = await plugin_trilha.on_event_callback(invocation_context=contexto(), event=evento)

    assert devolvido is None
    assert etapas(armazenamento) == [
        (
            "pergunta_rh",
            "pausa:p1",
            {"pendencia_id": "p1", "mensagem": "Qual é o time de Rodrigo Salles?"},
        )
    ]


async def test_plugin_registra_a_pausa_de_aprovacao_com_gestor_e_acessos() -> None:
    plugin_trilha, armazenamento = plugin()
    evento = pausa("p2", "Sofia Arantes, aprova?", APROVACAO)

    await plugin_trilha.on_event_callback(invocation_context=contexto(), event=evento)

    assert etapas(armazenamento) == [
        (
            "aprovacao_solicitada",
            "pausa:p2",
            {
                "pendencia_id": "p2",
                "mensagem": "Sofia Arantes, aprova?",
                "gestor": APROVACAO["gestor"],
                "acessos": APROVACAO["acessos"],
            },
        )
    ]


async def test_plugin_registra_a_resposta_a_dado_faltante_como_resposta_rh() -> None:
    plugin_trilha, armazenamento = plugin()
    sessao = contexto(eventos=[pausa("p1", "Qual é o time?", {"tipo": "dado_faltante"})])

    await plugin_trilha.on_user_message_callback(
        invocation_context=sessao, user_message=resposta("p1", {"texto": "É do time de Dados"})
    )

    assert etapas(armazenamento) == [
        (
            "resposta_rh",
            "resposta:p1",
            {"pendencia_id": "p1", "resposta": {"texto": "É do time de Dados"}},
        )
    ]


async def test_plugin_registra_a_resposta_a_aprovacao_como_decisao_gestor() -> None:
    plugin_trilha, armazenamento = plugin()
    sessao = contexto(eventos=[pausa("p2", "Sofia Arantes, aprova?", APROVACAO)])

    await plugin_trilha.on_user_message_callback(
        invocation_context=sessao, user_message=resposta("p2", {"aprovado": False})
    )

    assert etapas(armazenamento) == [
        ("decisao_gestor", "resposta:p2", {"pendencia_id": "p2", "aprovado": False})
    ]


async def test_plugin_ignora_eventos_que_nao_sao_pausas() -> None:
    plugin_trilha, armazenamento = plugin()
    texto = Event(author="leitor_pedido", content=types.Content(parts=[types.Part(text="{}")]))
    outra_funcao = types.FunctionCall(id="f1", name="consultar_time", args={"nome_ou_id": "x"})
    ferramenta = Event(
        author="leitor_pedido",
        content=types.Content(parts=[types.Part(function_call=outra_funcao)]),
    )
    sem_conteudo = Event(author="esteira")

    for evento in (texto, ferramenta, sem_conteudo):
        await plugin_trilha.on_event_callback(invocation_context=contexto(), event=evento)

    assert armazenamento.entradas == []


async def test_plugin_nao_repete_a_pausa_reapresentada_na_retomada() -> None:
    plugin_trilha, armazenamento = plugin()
    evento = pausa("p1", "Qual é o time?", {"tipo": "dado_faltante"})

    await plugin_trilha.on_event_callback(invocation_context=contexto(), event=evento)
    await plugin_trilha.on_event_callback(invocation_context=contexto(), event=evento)

    assert [e["chave"] for e in armazenamento.entradas] == ["pausa:p1"]


async def test_plugin_mascara_a_chave_da_api_no_texto_recebido() -> None:
    plugin_trilha, armazenamento = plugin()
    mensagem = types.Content(role="user", parts=[types.Part(text=f"use a chave {CHAVE_API}")])

    await plugin_trilha.on_user_message_callback(
        invocation_context=contexto(), user_message=mensagem
    )

    assert armazenamento.entradas[0]["detalhe"] == {"texto": "use a chave ***"}


async def test_plugin_nao_derruba_o_pedido_quando_a_gravacao_falha() -> None:
    plugin_trilha = PluginTrilha(Trilha(ArmazenamentoQuebrado()))
    evento = pausa("p1", "Qual é o time?", {"tipo": "dado_faltante"})
    mensagem = types.Content(role="user", parts=[types.Part(text="Admissão")])

    eventos = await plugin_trilha.on_event_callback(invocation_context=contexto(), event=evento)
    mensagens = await plugin_trilha.on_user_message_callback(
        invocation_context=contexto(), user_message=mensagem
    )

    assert (eventos, mensagens) == (None, None)
