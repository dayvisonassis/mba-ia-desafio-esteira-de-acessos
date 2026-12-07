"""Testes de integração de esteira/armazenamento.py (F01, ARM-01; F03, TRI-02: a trilha).

O banco é um SQLite real, privado de cada teste, numa pasta temporária. As conexões abertas são
fechadas no fim do teste pela fixture `abrir`.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from esteira.armazenamento import Armazenamento, PedidoInexistente
from esteira.modelos import EntradaTrilha, RegistroPedido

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


def test_listar_trilha_devolve_as_entradas_na_ordem_de_gravacao(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO, SEGUNDO, TERCEIRO)
    pedido_id = armazenamento.criar_pedido("Admissão da Carla Mendes").id

    gravou = [
        armazenamento.registrar_etapa(
            pedido_id, "pedido_recebido", {"texto": "Admissão da Carla Mendes"}, chave="recebido"
        ),
        armazenamento.registrar_etapa(
            pedido_id, "pedido_concluido", {"situacao": "concluido"}, chave="fim"
        ),
    ]

    assert (gravou, armazenamento.listar_trilha(pedido_id)) == (
        [True, True],
        [
            EntradaTrilha(
                horario="2026-12-06T23:05:30.456-03:00",
                etapa="pedido_recebido",
                detalhe={"texto": "Admissão da Carla Mendes"},
            ),
            EntradaTrilha(
                horario="2026-12-06T23:09:00.000-03:00",
                etapa="pedido_concluido",
                detalhe={"situacao": "concluido"},
            ),
        ],
    )


def test_registrar_etapa_ignora_chave_repetida_no_mesmo_pedido(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO, SEGUNDO, TERCEIRO, PRIMEIRO, SEGUNDO)
    pedido_id = armazenamento.criar_pedido("Admissão do Rodrigo Salles").id
    outro_id = armazenamento.criar_pedido("Admissão da Carla Mendes").id

    primeira = armazenamento.registrar_etapa(
        pedido_id,
        "pergunta_rh",
        {"pendencia_id": "p1", "mensagem": "Qual é o time?"},
        chave="pausa:p1",
    )
    repetida = armazenamento.registrar_etapa(
        pedido_id, "pergunta_rh", {"pendencia_id": "p1", "mensagem": "outra"}, chave="pausa:p1"
    )
    em_outro_pedido = armazenamento.registrar_etapa(
        outro_id, "pergunta_rh", {"pendencia_id": "p1", "mensagem": "x"}, chave="pausa:p1"
    )

    assert (primeira, repetida, em_outro_pedido) == (True, False, True)
    assert [e.detalhe for e in armazenamento.listar_trilha(pedido_id)] == [
        {"pendencia_id": "p1", "mensagem": "Qual é o time?"}
    ]


def test_registrar_etapa_recusa_etapa_fora_da_lista(abrir: Callable[..., Armazenamento]) -> None:
    armazenamento = abrir(PRIMEIRO, SEGUNDO)
    pedido_id = armazenamento.criar_pedido("Admissão da Carla Mendes").id

    with pytest.raises(ValueError, match="etapa desconhecida: etapa_inventada"):
        armazenamento.registrar_etapa(pedido_id, "etapa_inventada", {}, chave="x")  # type: ignore[arg-type]

    assert armazenamento.listar_trilha(pedido_id) == []


def test_tabela_trilha_recusa_etapa_fora_da_lista_mesmo_sem_passar_pelo_codigo(
    abrir: Callable[..., Armazenamento], tmp_path: Path
) -> None:
    armazenamento = abrir(PRIMEIRO)
    pedido_id = armazenamento.criar_pedido("Admissão da Carla Mendes").id
    armazenamento.fechar()

    conexao = sqlite3.connect(tmp_path / "dados" / "esteira.db")
    try:
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            conexao.execute(
                "INSERT INTO trilha (pedido_id, chave, horario, etapa, detalhe)"
                " VALUES (?, 'x', '2026-12-06T23:00:00.000-03:00', 'etapa_inventada', '{}')",
                (pedido_id,),
            )
    finally:
        conexao.close()


def test_listar_trilha_de_pedido_sem_entradas_devolve_lista_vazia(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO)
    pedido_id = armazenamento.criar_pedido("Admissão da Carla Mendes").id

    assert armazenamento.listar_trilha(pedido_id) == []


def test_trilha_sobrevive_a_reabertura_do_banco(abrir: Callable[..., Armazenamento]) -> None:
    primeiro = abrir(PRIMEIRO, SEGUNDO)
    pedido_id = primeiro.criar_pedido("Admissão da Carla Mendes").id
    primeiro.registrar_etapa(
        pedido_id, "pedido_estruturado", {"tipo": "admissao", "pessoa": "Carla Mendes"}, chave="e1"
    )
    antes = primeiro.listar_trilha(pedido_id)
    primeiro.fechar()

    segundo = abrir(TERCEIRO)
    repetida = segundo.registrar_etapa(pedido_id, "pedido_estruturado", {}, chave="e1")

    assert (segundo.listar_trilha(pedido_id), repetida) == (antes, False)
    assert len(antes) == 1


def test_registrar_etapa_guarda_texto_com_aspas_e_comandos_sql_como_veio(
    abrir: Callable[..., Armazenamento],
) -> None:
    armazenamento = abrir(PRIMEIRO, SEGUNDO)
    pedido_id = armazenamento.criar_pedido("x").id
    texto = 'Robert\'); DROP TABLE trilha;-- "ação"'

    armazenamento.registrar_etapa(pedido_id, "pedido_recebido", {"texto": texto}, chave="recebido")

    assert armazenamento.listar_trilha(pedido_id)[0].detalhe == {"texto": texto}
