"""Testes de integração de GET /pedidos/{pedido_id}/trilha (F03, superfície API-03).

A trilha é produzida pelo fluxo real: a aplicação entra por `abrir_api`, com o servidor MCP real e o
modelo falso do harness no lugar do Gemini. Os pedidos e as trilhas ficam no banco privado do teste,
numa pasta temporária. Os valores esperados vêm do enunciado (requisito 7, passos 7 e 11) e da spec
da F03 (etapas, detalhes e chaves).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from typing import Any

from tests.integration.conftest import ModeloFalso
from tests.integration.test_api_leitura import (
    LEITURAS,
    RESPOSTA_DADOS,
    RESPOSTA_JURIDICO,
    TEXTO_CARLA,
    TEXTO_MARCOS,
    TEXTO_RODRIGO,
    abrir_pedido,
    responder,
)

PEDIDO_CARLA = {
    "tipo": "admissao",
    "pessoa": "Carla Mendes",
    "time": "risco",
    "cargo": "engenheiro-de-software",
    "nivel": "pleno",
}
CATALOGO = {
    "consulta": "catalogo",
    "times": ["pagamentos", "risco", "plataforma", "dados"],
    "cargos": ["engenheiro-de-software", "engenheiro-de-dados", "analista-de-produto"],
    "niveis": ["junior", "pleno", "senior"],
}
CHAVE_DO_TESTE = "chave-secreta-do-teste-123"


def abrir(abrir_api: Callable[..., Any], **ajustes: Any) -> Any:
    return abrir_api(modelo=ModeloFalso(respostas=LEITURAS), **ajustes)


def trilha(api: Any, pedido_id: str) -> list[dict[str, Any]]:
    resposta = api.cliente.get(f"/pedidos/{pedido_id}/trilha")
    assert resposta.status_code == 200
    corpo: list[dict[str, Any]] = resposta.json()
    return corpo


def etapas(entradas: list[dict[str, Any]]) -> list[str]:
    return [entrada["etapa"] for entrada in entradas]


def sem_chamadas(entradas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A trilha sem as `chamada_sistema` da F04, que os testes de provisionamento conferem."""
    return [entrada for entrada in entradas if entrada["etapa"] != "chamada_sistema"]


def chave(entrada: dict[str, Any]) -> tuple[Any, ...]:
    detalhe = entrada["detalhe"]
    if entrada["etapa"] == "chamada_sistema":
        return ("chamada_sistema", detalhe["acesso"], detalhe["operacao"], detalhe["tentativa"])
    if entrada["etapa"] == "diretorio_consultado":
        # a conferência acontece a cada rodada; o conteúdo distingue uma rodada da outra
        return ("diretorio_consultado", json.dumps(detalhe, sort_keys=True))
    return (entrada["etapa"], detalhe.get("pendencia_id", detalhe.get("consulta")))


def detalhes(entradas: list[dict[str, Any]], etapa: str) -> list[dict[str, Any]]:
    return [entrada["detalhe"] for entrada in entradas if entrada["etapa"] == etapa]


def rodrigo_ate_o_juridico(api: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    aberto = abrir_pedido(api, TEXTO_RODRIGO).json()
    juridico = responder(api, aberto["pedido_id"], aberto["pendencia"]["id"], RESPOSTA_JURIDICO)
    return aberto, juridico.json()


def test_trilha_de_pedido_inexistente_responde_404(api: Any) -> None:
    resposta = api.cliente.get("/pedidos/pedido-que-nao-existe/trilha")

    assert (resposta.status_code, resposta.json()) == (404, {"erro": "pedido não encontrado"})


def test_trilha_de_pedido_sem_entradas_responde_lista_vazia(api: Any) -> None:
    pedido_id = api.armazenamento.criar_pedido("Admissão gravada fora do fluxo").id

    resposta = api.cliente.get(f"/pedidos/{pedido_id}/trilha")

    assert (resposta.status_code, resposta.json()) == (200, [])


def test_trilha_da_carla_traz_o_pedido_estruturado_em_ordem(abrir_api: Callable[..., Any]) -> None:
    api = abrir(abrir_api)
    pedido_id = abrir_pedido(api, TEXTO_CARLA).json()["pedido_id"]

    entradas = trilha(api, pedido_id)

    principais = sem_chamadas(entradas)
    assert etapas(principais) == [
        "pedido_recebido",
        "diretorio_consultado",
        "diretorio_consultado",
        "pedido_estruturado",
        "acessos_calculados",
        "pedido_concluido",
    ]
    assert [entrada["detalhe"] for entrada in principais] == [
        {"texto": TEXTO_CARLA},
        CATALOGO,
        {
            "consulta": "conferencia",
            "tipo": "admissao",
            "pessoa": "Carla Mendes",
            "email": "carla.mendes@nimbus.dev",
            "time": "risco",
            "cargo": "engenheiro-de-software",
            "nivel": "pleno",
            "gestor": {"id": "g2", "nome": "Otávio Lins", "email": "otavio.lins@nimbus.dev"},
        },
        PEDIDO_CARLA,
        {
            "email": "carla.mendes@nimbus.dev",
            "comuns": [
                "email:carla.mendes@nimbus.dev",
                "github:risco",
                "chat:geral",
                "chat:avisos",
                "chat:risco",
                "nuvem:leitura-basica",
                "nuvem:risco-leitura",
                "nuvem:deploy-homolog",
            ],
            "sensiveis": [],
        },
        {"situacao": "concluido"},
    ]
    chamadas = etapas(entradas).count("chamada_sistema")
    assert etapas(entradas)[5 : 5 + chamadas] == ["chamada_sistema"] * chamadas


def test_trilha_tem_horarios_iso_8601_com_fuso_em_ordem(abrir_api: Callable[..., Any]) -> None:
    api = abrir(abrir_api)
    pedido_id = abrir_pedido(api, TEXTO_CARLA).json()["pedido_id"]

    horarios = [datetime.fromisoformat(entrada["horario"]) for entrada in trilha(api, pedido_id)]

    assert all(horario.tzinfo is not None for horario in horarios)
    assert horarios == sorted(horarios)
    assert len(horarios) == 20


def test_trilha_do_rodrigo_traz_perguntas_e_respostas_em_ordem(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir(abrir_api)
    aberto, juridico = rodrigo_ate_o_juridico(api)
    responder(api, aberto["pedido_id"], juridico["pendencia"]["id"], RESPOSTA_DADOS)

    entradas = trilha(api, aberto["pedido_id"])

    assert etapas(sem_chamadas(entradas)) == [
        "pedido_recebido",
        "diretorio_consultado",
        "diretorio_consultado",
        "pergunta_rh",
        "resposta_rh",
        "diretorio_consultado",
        "pergunta_rh",
        "resposta_rh",
        "diretorio_consultado",
        "pedido_estruturado",
        "acessos_calculados",
        "pedido_concluido",
    ]
    conferencias = [d for d in detalhes(entradas, "diretorio_consultado") if "faltas" in d]
    assert [(d["lido"], d["faltas"]) for d in conferencias] == [
        (
            {
                "tipo": "admissao",
                "pessoa": "Rodrigo Salles",
                "cargo": "analista-de-produto",
                "nivel": "pleno",
            },
            [{"campo": "time", "citado": None}],
        ),
        (
            {
                "tipo": "admissao",
                "pessoa": "Rodrigo Salles",
                "time_citado": "Jurídico",
                "cargo": "analista-de-produto",
                "nivel": "pleno",
            },
            [{"campo": "time", "citado": "Jurídico"}],
        ),
    ]
    assert {d["consulta"] for d in conferencias} == {"conferencia"}
    primeira, segunda = aberto["pendencia"], juridico["pendencia"]
    assert detalhes(entradas, "pergunta_rh") == [
        {"pendencia_id": primeira["id"], "mensagem": primeira["mensagem"]},
        {"pendencia_id": segunda["id"], "mensagem": segunda["mensagem"]},
    ]
    assert detalhes(entradas, "resposta_rh") == [
        {"pendencia_id": primeira["id"], "resposta": {"texto": RESPOSTA_JURIDICO}},
        {"pendencia_id": segunda["id"], "resposta": {"texto": RESPOSTA_DADOS}},
    ]
    assert detalhes(entradas, "pedido_estruturado") == [
        {
            "tipo": "admissao",
            "pessoa": "Rodrigo Salles",
            "time": "dados",
            "cargo": "analista-de-produto",
            "nivel": "pleno",
        }
    ]


def test_trilha_sobrevive_ao_reinicio_sem_entradas_repetidas(
    abrir_api: Callable[..., Any],
) -> None:
    primeira = abrir(abrir_api)
    aberto, juridico = rodrigo_ate_o_juridico(primeira)
    antes = trilha(primeira, aberto["pedido_id"])
    primeira.fechar()

    segunda = abrir(abrir_api)
    depois_do_reinicio = trilha(segunda, aberto["pedido_id"])
    resposta = responder(segunda, aberto["pedido_id"], juridico["pendencia"]["id"], RESPOSTA_DADOS)
    final = trilha(segunda, aberto["pedido_id"])

    assert depois_do_reinicio == antes
    assert (resposta.status_code, final[: len(antes)]) == (200, antes)
    chaves = Counter(chave(entrada) for entrada in final)
    assert [repetida for repetida, vezes in chaves.items() if vezes > 1] == []
    assert etapas(final).count("pedido_recebido") == 1
    assert etapas(sem_chamadas(final))[-4:] == [
        "diretorio_consultado",
        "pedido_estruturado",
        "acessos_calculados",
        "pedido_concluido",
    ]


def test_trilha_de_pedido_com_diretorio_fora_do_ar_termina_em_pedido_falhou(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir(abrir_api, url_diretorio="http://127.0.0.1:9/mcp")
    pedido_id = abrir_pedido(api, TEXTO_CARLA).json()["pedido_id"]

    entradas = trilha(api, pedido_id)

    assert etapas(entradas) == ["pedido_recebido", "pedido_falhou"]
    assert entradas[-1]["detalhe"] == {
        "erro": "DiretorioIndisponivel",
        "mensagem": "diretório indisponível em http://127.0.0.1:9/mcp",
    }


def test_trilha_de_pedido_com_falha_do_modelo_termina_em_pedido_falhou(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir_api(modelo=ModeloFalso(respostas=[]))
    pedido_id = abrir_pedido(api, TEXTO_CARLA).json()["pedido_id"]

    entradas = trilha(api, pedido_id)

    assert etapas(entradas) == ["pedido_recebido", "diretorio_consultado", "pedido_falhou"]
    assert "modelo falso sem resposta" in entradas[-1]["detalhe"]["mensagem"]


def test_trilha_do_desligamento_traz_a_pessoa_conferida_no_diretorio(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir(abrir_api)
    pedido_id = abrir_pedido(api, TEXTO_MARCOS).json()["pedido_id"]

    entradas = trilha(api, pedido_id)

    assert detalhes(entradas, "diretorio_consultado")[-1] == {
        "consulta": "conferencia",
        "tipo": "desligamento",
        "pessoa": "Marcos Vieira",
        "email": "marcos.vieira@nimbus.dev",
    }
    assert detalhes(entradas, "pedido_estruturado") == [
        {
            "tipo": "desligamento",
            "pessoa": "Marcos Vieira",
            "time": None,
            "cargo": None,
            "nivel": None,
        }
    ]


def test_trilha_nunca_contem_a_chave_da_api(abrir_api: Callable[..., Any]) -> None:
    chave_google = "AIza" + "Q" * 35
    api = abrir(abrir_api, chave_api=CHAVE_DO_TESTE)
    texto = f"{TEXTO_CARLA} Chave colada por engano: {CHAVE_DO_TESTE} e {chave_google}."
    pedido_id = abrir_pedido(api, texto).json()["pedido_id"]

    entradas = trilha(api, pedido_id)

    serializada = json.dumps(entradas, ensure_ascii=False)
    assert CHAVE_DO_TESTE not in serializada
    assert chave_google not in serializada
    assert detalhes(entradas, "pedido_recebido") == [
        {"texto": f"{TEXTO_CARLA} Chave colada por engano: *** e ***."}
    ]
