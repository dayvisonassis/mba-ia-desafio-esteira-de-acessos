"""Testes de integração de GET /pedidos/{pedido_id} (F01, superfície API-01).

A aplicação entra pelas fixtures `api` e `abrir_api` do harness, sobre um banco privado do teste
numa pasta temporária; os pedidos são gravados pelo armazenamento que a própria aplicação abriu.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from esteira.modelos import RegistroPedido

PEDIDO_BEATRIZ = {
    "tipo": "admissao",
    "pessoa": "Beatriz Nunes",
    "time": "plataforma",
    "cargo": "engenheiro-de-software",
    "nivel": "senior",
}
PENDENCIA_APROVACAO = {
    "id": "int-1",
    "tipo": "aprovacao",
    "mensagem": "Sofia Arantes, aprova os acessos sensíveis de Beatriz Nunes?",
    "gestor": {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"},
    "acessos": ["github:infraestrutura", "nuvem:deploy-producao"],
}


def gravar_pedido_da_beatriz(api: Any) -> str:
    criado = api.armazenamento.criar_pedido("Admissão da Beatriz Nunes")
    api.armazenamento.atualizar_pedido(
        RegistroPedido.model_validate(
            {
                **criado.model_dump(),
                "pedido": PEDIDO_BEATRIZ,
                "pendencia": PENDENCIA_APROVACAO,
                "criados": ["email:beatriz.nunes@nimbus.dev", "github:plataforma"],
            }
        )
    )
    return criado.id


def test_consultar_pedido_responde_404_em_json_para_id_inexistente(api: Any) -> None:
    resposta = api.cliente.get("/pedidos/id-que-nao-existe")

    assert (resposta.status_code, resposta.json()) == (404, {"erro": "pedido não encontrado"})


def test_consultar_pedido_responde_200_com_os_cinco_campos_do_pedido_gravado(api: Any) -> None:
    pedido_id = gravar_pedido_da_beatriz(api)

    resposta = api.cliente.get(f"/pedidos/{pedido_id}")

    assert (resposta.status_code, resposta.json()) == (
        200,
        {
            "pedido_id": pedido_id,
            "situacao": "aguardando_resposta",
            "pendencia": PENDENCIA_APROVACAO,
            "pedido": PEDIDO_BEATRIZ,
            "acessos": {
                "criados": ["email:beatriz.nunes@nimbus.dev", "github:plataforma"],
                "revogados": [],
            },
        },
    )


def test_consultar_pedido_mostra_as_cinco_chaves_do_pedido_mesmo_sem_dados(api: Any) -> None:
    pedido_id = api.armazenamento.criar_pedido("Admissão do Rodrigo Salles").id

    resposta = api.cliente.get(f"/pedidos/{pedido_id}")

    assert (resposta.status_code, resposta.json()["pedido"]) == (
        200,
        {"tipo": None, "pessoa": None, "time": None, "cargo": None, "nivel": None},
    )


def test_consultar_pedido_devolve_o_mesmo_pedido_depois_do_reinicio_da_aplicacao(
    abrir_api: Callable[..., Any],
) -> None:
    primeira = abrir_api()
    pedido_id = gravar_pedido_da_beatriz(primeira)
    antes = primeira.cliente.get(f"/pedidos/{pedido_id}")
    primeira.fechar()

    depois = abrir_api().cliente.get(f"/pedidos/{pedido_id}")

    assert (antes.status_code, depois.status_code, depois.json()) == (200, 200, antes.json())


def test_consultar_pedido_responde_404_para_id_com_aspas_e_sql(api: Any) -> None:
    resposta = api.cliente.get("/pedidos/x' OR '1'='1")

    assert (resposta.status_code, resposta.json()) == (404, {"erro": "pedido não encontrado"})
