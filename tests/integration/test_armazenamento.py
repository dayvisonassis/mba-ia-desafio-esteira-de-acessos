"""Testes de integração de esteira/armazenamento.py (F01, superfície ARM-01).

O banco é um SQLite real, privado de cada teste, numa pasta temporária. As conexões abertas são
fechadas no fim do teste pela fixture `abrir`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from esteira.armazenamento import Armazenamento, PedidoInexistente
from esteira.modelos import RegistroPedido

FUSO = timezone(timedelta(hours=-3))
PRIMEIRO = datetime(2026, 12, 6, 23, 0, 0, 123000, tzinfo=FUSO)
SEGUNDO = datetime(2026, 12, 6, 23, 5, 30, 456000, tzinfo=FUSO)
TERCEIRO = datetime(2026, 12, 6, 23, 9, 0, 0, tzinfo=FUSO)


class RelogioFalso:
    """Devolve os horários na ordem dada, um por chamada."""

    def __init__(self, *momentos: datetime) -> None:
        self._momentos = list(momentos)

    def __call__(self) -> datetime:
        return self._momentos.pop(0)


@pytest.fixture
def abrir(tmp_path: Path) -> Iterator[Callable[..., Armazenamento]]:
    abertos: list[Armazenamento] = []

    def abrir_armazenamento(*momentos: datetime, pasta: Path | None = None) -> Armazenamento:
        caminho = (pasta or tmp_path / "dados") / "esteira.db"
        armazenamento = Armazenamento(caminho, relogio=RelogioFalso(*momentos))
        abertos.append(armazenamento)
        return armazenamento

    yield abrir_armazenamento
    for armazenamento in abertos:
        armazenamento.fechar()


def test_armazenamento_cria_a_pasta_e_o_banco_na_primeira_abertura(
    tmp_path: Path, abrir: Callable[..., Armazenamento]
) -> None:
    pasta = tmp_path / "nova" / "pasta"

    abrir(pasta=pasta)

    assert (pasta / "esteira.db").is_file()


def test_criar_pedido_grava_um_pedido_que_obter_pedido_le_de_volta(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO)

    criado = armazenamento.criar_pedido("Admissão da Carla Mendes")
    lido = armazenamento.obter_pedido(criado.id)

    assert lido is not None
    assert lido.model_dump(exclude={"id"}) == {
        "criado_em": "2026-12-06T23:00:00.123-03:00",
        "atualizado_em": "2026-12-06T23:00:00.123-03:00",
        "texto": "Admissão da Carla Mendes",
        "situacao": "aguardando_resposta",
        "pedido": {"tipo": None, "pessoa": None, "time": None, "cargo": None, "nivel": None},
        "pendencia": None,
        "criados": [],
        "revogados": [],
    }


def test_criar_pedido_usa_o_id_e_a_situacao_informados(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO)

    armazenamento.criar_pedido(
        "Desligamento da Priscila", pedido_id="pedido-fixo", situacao="falhou"
    )
    lido = armazenamento.obter_pedido("pedido-fixo")

    assert (lido.id, lido.situacao) == ("pedido-fixo", "falhou")  # type: ignore[union-attr]


def test_obter_pedido_devolve_none_para_id_inexistente(abrir: Callable[..., Armazenamento]) -> None:
    assert abrir().obter_pedido("id-que-nao-existe") is None


def test_atualizar_pedido_grava_situacao_pedido_pendencia_acessos_e_horario(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO, SEGUNDO)
    criado = armazenamento.criar_pedido("Admissão da Beatriz Nunes")
    mudado = RegistroPedido.model_validate(
        {
            **criado.model_dump(),
            "situacao": "aguardando_resposta",
            "pedido": {
                "tipo": "admissao",
                "pessoa": "Beatriz Nunes",
                "time": "plataforma",
                "cargo": "engenheiro-de-software",
                "nivel": "senior",
            },
            "pendencia": {
                "id": "int-7",
                "tipo": "aprovacao",
                "mensagem": "Aprova?",
                "gestor": {
                    "id": "g3",
                    "nome": "Sofia Arantes",
                    "email": "sofia.arantes@nimbus.dev",
                },
                "acessos": ["github:infraestrutura", "nuvem:deploy-producao"],
            },
            "criados": ["email:beatriz.nunes@nimbus.dev", "github:plataforma"],
            "revogados": ["chat:geral"],
        }
    )

    armazenamento.atualizar_pedido(mudado)
    lido = armazenamento.obter_pedido(criado.id)

    assert lido is not None
    assert lido.model_dump(mode="json", exclude={"id"}) == {
        "criado_em": "2026-12-06T23:00:00.123-03:00",
        "atualizado_em": "2026-12-06T23:05:30.456-03:00",
        "texto": "Admissão da Beatriz Nunes",
        "situacao": "aguardando_resposta",
        "pedido": {
            "tipo": "admissao",
            "pessoa": "Beatriz Nunes",
            "time": "plataforma",
            "cargo": "engenheiro-de-software",
            "nivel": "senior",
        },
        "pendencia": {
            "id": "int-7",
            "tipo": "aprovacao",
            "mensagem": "Aprova?",
            "gestor": {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"},
            "acessos": ["github:infraestrutura", "nuvem:deploy-producao"],
        },
        "criados": ["email:beatriz.nunes@nimbus.dev", "github:plataforma"],
        "revogados": ["chat:geral"],
    }


def test_atualizar_pedido_lanca_pedido_inexistente_para_id_desconhecido(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO, SEGUNDO)
    fantasma = armazenamento.criar_pedido("x", pedido_id="existe").model_copy(
        update={"id": "nao-existe"}
    )

    with pytest.raises(PedidoInexistente, match="nao-existe"):
        armazenamento.atualizar_pedido(fantasma)


def test_nova_instancia_sobre_a_mesma_pasta_le_o_que_a_anterior_gravou(
    tmp_path: Path, abrir: Callable[..., Armazenamento]
) -> None:
    pasta = tmp_path / "compartilhada"
    primeira = abrir(PRIMEIRO, SEGUNDO, pasta=pasta)
    criado = primeira.criar_pedido("Admissão do Tiago Prado")
    primeira.atualizar_pedido(criado.model_copy(update={"criados": ["github:plataforma"]}))
    primeira.fechar()

    lido = abrir(pasta=pasta).obter_pedido(criado.id)

    assert lido is not None
    assert (lido.texto, lido.criados, lido.atualizado_em) == (
        "Admissão do Tiago Prado",
        ["github:plataforma"],
        "2026-12-06T23:05:30.456-03:00",
    )


def test_criar_pedido_guarda_texto_com_aspas_e_comandos_sql_como_veio(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO, TERCEIRO)
    hostil = "Admissão d'Ana Souza'); DROP TABLE pedidos; -- <script>alert(1)</script>"

    criado = armazenamento.criar_pedido(hostil)
    outro = armazenamento.criar_pedido("Pedido seguinte")

    assert (
        armazenamento.obter_pedido(criado.id).texto,  # type: ignore[union-attr]
        armazenamento.obter_pedido(outro.id).texto,  # type: ignore[union-attr]
    ) == (hostil, "Pedido seguinte")
