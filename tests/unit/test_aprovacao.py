"""Testes de unidade de esteira/aprovacao.py (F05, superfície APR-01)."""

from __future__ import annotations

from esteira.aprovacao import mensagem_de_aprovacao, payload_de_aprovacao
from esteira.modelos import Gestor

SOFIA = Gestor(id="g3", nome="Sofia Arantes", email="sofia.arantes@nimbus.dev")
SENSIVEIS = ["github:infraestrutura", "nuvem:deploy-producao"]


def test_mensagem_de_aprovacao_diz_o_gestor_a_pessoa_e_os_acessos() -> None:
    assert mensagem_de_aprovacao(SOFIA, "Beatriz Nunes", SENSIVEIS) == (
        "Sofia Arantes, aprova os acessos sensíveis de Beatriz Nunes: "
        "github:infraestrutura, nuvem:deploy-producao?"
    )


def test_mensagem_de_aprovacao_com_um_acesso_so() -> None:
    assert mensagem_de_aprovacao(SOFIA, "Tiago Prado", ["nuvem:deploy-producao"]) == (
        "Sofia Arantes, aprova os acessos sensíveis de Tiago Prado: nuvem:deploy-producao?"
    )


def test_payload_de_aprovacao_traz_tipo_gestor_e_acessos() -> None:
    payload = payload_de_aprovacao(SOFIA, SENSIVEIS)

    assert payload == {
        "tipo": "aprovacao",
        "gestor": {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"},
        "acessos": ["github:infraestrutura", "nuvem:deploy-producao"],
    }
    assert payload["acessos"] is not SENSIVEIS
