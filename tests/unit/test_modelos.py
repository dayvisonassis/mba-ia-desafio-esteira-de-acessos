"""Testes de unidade de esteira/modelos.py (F01, superfície MOD-01; F05, APR-01)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from esteira.modelos import (
    Gestor,
    PedidoEstruturado,
    PendenciaAprovacao,
    PendenciaDadoFaltante,
    RegistroPedido,
    RespostaAprovacao,
)

GESTORA = {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"}


def registro(**campos: Any) -> RegistroPedido:
    base: dict[str, Any] = {
        "id": "p-1",
        "criado_em": "2026-12-06T23:00:00.000-03:00",
        "atualizado_em": "2026-12-06T23:00:01.000-03:00",
        "texto": "Admissão da Carla Mendes",
        "situacao": "concluido",
    }
    return RegistroPedido(**{**base, **campos})


def test_para_resposta_tem_exatamente_os_cinco_campos_do_contrato() -> None:
    resposta = registro().para_resposta().model_dump(mode="json")

    assert set(resposta) == {"pedido_id", "situacao", "pendencia", "pedido", "acessos"}


def test_para_resposta_copia_situacao_pedido_e_acessos_do_registro() -> None:
    origem = registro(
        pedido={
            "tipo": "admissao",
            "pessoa": "Carla Mendes",
            "time": "risco",
            "cargo": "engenheiro-de-software",
            "nivel": "pleno",
        },
        criados=["email:carla.mendes@nimbus.dev", "github:risco"],
    )

    assert origem.para_resposta().model_dump(mode="json") == {
        "pedido_id": "p-1",
        "situacao": "concluido",
        "pendencia": None,
        "pedido": {
            "tipo": "admissao",
            "pessoa": "Carla Mendes",
            "time": "risco",
            "cargo": "engenheiro-de-software",
            "nivel": "pleno",
        },
        "acessos": {"criados": ["email:carla.mendes@nimbus.dev", "github:risco"], "revogados": []},
    }


def test_pedido_estruturado_mantem_as_cinco_chaves_com_null_quando_desconhecidas() -> None:
    pedido = PedidoEstruturado(
        tipo="admissao", pessoa="Rodrigo Salles", cargo="analista-de-produto", nivel="pleno"
    )

    assert pedido.model_dump(mode="json") == {
        "tipo": "admissao",
        "pessoa": "Rodrigo Salles",
        "time": None,
        "cargo": "analista-de-produto",
        "nivel": "pleno",
    }


def test_pendencia_dado_faltante_tem_so_id_tipo_e_mensagem() -> None:
    pendencia = PendenciaDadoFaltante(id="int-1", mensagem="Qual é o time do Rodrigo Salles?")

    assert pendencia.model_dump(mode="json") == {
        "id": "int-1",
        "tipo": "dado_faltante",
        "mensagem": "Qual é o time do Rodrigo Salles?",
    }


def test_pendencia_aprovacao_traz_o_gestor_e_os_acessos_sensiveis() -> None:
    pendencia = PendenciaAprovacao(
        id="int-2",
        mensagem="Sofia Arantes, aprova os acessos sensíveis de Beatriz Nunes?",
        gestor=Gestor(**GESTORA),
        acessos=["github:infraestrutura", "nuvem:deploy-producao"],
    )

    assert pendencia.model_dump(mode="json") == {
        "id": "int-2",
        "tipo": "aprovacao",
        "mensagem": "Sofia Arantes, aprova os acessos sensíveis de Beatriz Nunes?",
        "gestor": GESTORA,
        "acessos": ["github:infraestrutura", "nuvem:deploy-producao"],
    }


def test_registro_reconhece_a_pendencia_de_aprovacao_pelo_campo_tipo() -> None:
    origem = registro(
        situacao="aguardando_resposta",
        pendencia={
            "id": "int-2",
            "tipo": "aprovacao",
            "mensagem": "Aprova?",
            "gestor": GESTORA,
            "acessos": ["nuvem:deploy-producao"],
        },
    )

    assert isinstance(origem.pendencia, PendenciaAprovacao)


def test_registro_reconhece_a_pendencia_de_dado_faltante_pelo_campo_tipo() -> None:
    origem = registro(
        situacao="aguardando_resposta",
        pendencia={"id": "int-1", "tipo": "dado_faltante", "mensagem": "Qual é o time?"},
    )

    assert isinstance(origem.pendencia, PendenciaDadoFaltante)


def test_registro_recusa_situacao_fora_do_contrato() -> None:
    with pytest.raises(ValidationError, match="situacao"):
        registro(situacao="pendente")


def test_registro_recusa_pendencia_de_tipo_desconhecido() -> None:
    with pytest.raises(ValidationError, match="pendencia"):
        registro(pendencia={"id": "int-9", "tipo": "outro", "mensagem": "?"})


@pytest.mark.parametrize("aprovado", [True, False])
def test_resposta_aprovacao_aceita_aprovado_booleano(aprovado: bool) -> None:
    assert RespostaAprovacao.model_validate({"aprovado": aprovado}).aprovado is aprovado


@pytest.mark.parametrize(
    "resposta",
    [{"aprovado": "true"}, {"aprovado": 1}, {"aprovado": None}, {}, {"texto": "sim"}],
    ids=["texto", "numero", "nulo", "vazia", "outro-formato"],
)
def test_resposta_aprovacao_recusa_aprovado_que_nao_e_booleano(resposta: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="aprovado"):
        RespostaAprovacao.model_validate(resposta)
