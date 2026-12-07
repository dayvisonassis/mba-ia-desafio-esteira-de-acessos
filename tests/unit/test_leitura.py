"""Testes de unidade de esteira/leitura.py (F02, superfície LEI-01), com um diretório falso."""

from __future__ import annotations

import unicodedata
from types import SimpleNamespace

import pytest

from esteira.diretorio import Catalogo, Colaborador, TimeDiretorio
from esteira.leitura import (
    Falta,
    PedidoConferido,
    PedidoLido,
    conferir,
    instrucao_do_leitor,
    instrucao_para,
)
from esteira.modelos import Gestor, PedidoEstruturado

OTAVIO = Gestor(id="g2", nome="Otávio Lins", email="otavio.lins@nimbus.dev")
SOFIA = Gestor(id="g3", nome="Sofia Arantes", email="sofia.arantes@nimbus.dev")
CAIO = Gestor(id="g4", nome="Caio Ferraz", email="caio.ferraz@nimbus.dev")
CATALOGO = Catalogo(
    times=[
        TimeDiretorio(
            id="pagamentos",
            nome="Pagamentos",
            gestor=Gestor(id="g1", nome="Helena Braga", email="helena.braga@nimbus.dev"),
        ),
        TimeDiretorio(id="risco", nome="Risco", gestor=OTAVIO),
        TimeDiretorio(id="plataforma", nome="Plataforma", gestor=SOFIA),
        TimeDiretorio(id="dados", nome="Dados", gestor=CAIO),
    ],
    cargos=[
        {"id": "engenheiro-de-software", "nome": "Engenheiro de software"},
        {"id": "engenheiro-de-dados", "nome": "Engenheiro de dados"},
        {"id": "analista-de-produto", "nome": "Analista de produto"},
    ],
    niveis=["junior", "pleno", "senior"],
)
TIMES = "Times do diretório: Pagamentos, Risco, Plataforma, Dados."


def _chave(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.strip().casefold())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


class DiretorioFalso:
    """Responde como o servidor MCP: por id ou nome, sem diferenciar maiúsculas nem acentos."""

    def __init__(self) -> None:
        self.colaboradores = [
            Colaborador(
                id="c1",
                nome="Marcos Vieira",
                email="marcos.vieira@nimbus.dev",
                time="pagamentos",
                cargo="engenheiro-de-software",
                nivel="senior",
                situacao="ativo",
            )
        ]

    async def catalogo(self) -> Catalogo:
        return CATALOGO

    async def consultar_time(self, nome_ou_id: str) -> TimeDiretorio | None:
        procurado = _chave(nome_ou_id)
        return next(
            (t for t in CATALOGO.times if procurado in (_chave(t.id), _chave(t.nome))), None
        )

    async def consultar_colaborador(self, nome_ou_email: str) -> Colaborador | None:
        procurado = _chave(nome_ou_email)
        return next(
            (c for c in self.colaboradores if procurado in (_chave(c.nome), _chave(c.email))), None
        )


def lido(**campos: str | None) -> PedidoLido:
    return PedidoLido(**campos)  # type: ignore[arg-type]


async def test_conferir_pedido_completo_devolve_o_conferido_com_email_e_gestor() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Carla Mendes",
            time="risco",
            cargo="engenheiro-de-software",
            nivel="pleno",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.conferido == PedidoConferido(
        tipo="admissao",
        pessoa="Carla Mendes",
        email="carla.mendes@nimbus.dev",
        time="risco",
        cargo="engenheiro-de-software",
        nivel="pleno",
        gestor=OTAVIO,
    )


async def test_conferir_sem_time_pergunta_qual_e_o_time() -> None:
    resultado = await conferir(
        lido(tipo="admissao", pessoa="Rodrigo Salles", cargo="analista-de-produto", nivel="pleno"),
        CATALOGO,
        DiretorioFalso(),
    )

    assert (resultado.conferido, resultado.faltas, resultado.pergunta) == (
        None,
        [Falta(campo="time")],
        f"Qual é o time de Rodrigo Salles? {TIMES}",
    )


async def test_conferir_sem_time_mantem_o_pedido_parcial_com_time_nulo() -> None:
    resultado = await conferir(
        lido(tipo="admissao", pessoa="Rodrigo Salles", cargo="analista-de-produto", nivel="pleno"),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.pedido == PedidoEstruturado(
        tipo="admissao",
        pessoa="Rodrigo Salles",
        time=None,
        cargo="analista-de-produto",
        nivel="pleno",
    )


async def test_conferir_time_inexistente_diz_que_ele_nao_existe() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Rodrigo Salles",
            time_citado="Jurídico",
            cargo="analista-de-produto",
            nivel="pleno",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.pergunta == (
        f"O time Jurídico não existe no diretório. Qual é o time de Rodrigo Salles? {TIMES}"
    )


async def test_conferir_acha_o_time_pelo_termo_citado_quando_o_id_veio_nulo() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Rodrigo Salles",
            time_citado="Dados",
            cargo="analista-de-produto",
            nivel="pleno",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert (resultado.conferido.time, resultado.conferido.gestor) == ("dados", CAIO)  # type: ignore[union-attr]


async def test_conferir_id_de_time_que_nao_bate_com_o_termo_citado_vira_pergunta() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Rodrigo Salles",
            time="risco",
            time_citado="Jurídico",
            cargo="analista-de-produto",
            nivel="pleno",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert (resultado.conferido, resultado.faltas, resultado.pergunta) == (
        None,
        [Falta(campo="time", citado="Jurídico")],
        f"O time Jurídico não existe no diretório. Qual é o time de Rodrigo Salles? {TIMES}",
    )


async def test_conferir_termo_citado_manda_sobre_o_id_escolhido_pelo_modelo() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Rodrigo Salles",
            time="risco",
            time_citado="Dados",
            cargo="analista-de-produto",
            nivel="pleno",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert (resultado.conferido.time, resultado.conferido.gestor) == ("dados", CAIO)  # type: ignore[union-attr]


async def test_conferir_id_do_modelo_vale_quando_o_termo_citado_o_contem_como_palavra() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Rodrigo Salles",
            time="dados",
            time_citado="time de Dados",
            cargo="analista-de-produto",
            nivel="pleno",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.conferido.time == "dados"  # type: ignore[union-attr]


async def test_conferir_cargo_inexistente_pergunta_o_cargo_com_as_opcoes() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao", pessoa="Ana Souza", time="dados", cargo_citado="gerente", nivel="pleno"
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.pergunta == (
        "O cargo gerente não existe no diretório. Qual é o cargo de Ana Souza?"
        " Cargos do diretório: Engenheiro de software, Engenheiro de dados, Analista de produto."
    )


async def test_conferir_reconhece_o_nivel_citado_com_acento() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Tiago Prado",
            time="plataforma",
            cargo="engenheiro-de-software",
            nivel_citado="Sênior",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.conferido.nivel == "senior"  # type: ignore[union-attr]


async def test_conferir_id_de_nivel_que_nao_bate_com_o_termo_citado_vira_pergunta() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Ana Souza",
            time="dados",
            cargo="analista-de-produto",
            nivel="junior",
            nivel_citado="estagiário",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert (resultado.conferido, resultado.faltas) == (
        None,
        [Falta(campo="nivel", citado="estagiário")],
    )


@pytest.mark.parametrize(
    ("citado", "esperado"),
    [("Sr.", "senior"), ("plena", "pleno"), ("engenheira plena", "pleno"), ("Jr", "junior")],
)
async def test_conferir_reconhece_o_nivel_pelo_termo_citado_sem_o_id(
    citado: str, esperado: str
) -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Ana Souza",
            time="dados",
            cargo="analista-de-produto",
            nivel_citado=citado,
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.conferido.nivel == esperado  # type: ignore[union-attr]


async def test_conferir_nivel_inexistente_pergunta_o_nivel() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Ana Souza",
            time="dados",
            cargo="analista-de-produto",
            nivel_citado="estagiário",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.pergunta == (
        "O nível estagiário não existe no diretório. Qual é o nível de Ana Souza?"
        " Níveis do diretório: junior, pleno, senior."
    )


async def test_conferir_pergunta_todos_os_dados_que_faltam_de_uma_vez() -> None:
    resultado = await conferir(
        lido(tipo="admissao", pessoa="Ana Souza", cargo="analista-de-produto"),
        CATALOGO,
        DiretorioFalso(),
    )

    assert resultado.pergunta == (
        f"Qual é o time e o nível de Ana Souza? {TIMES} Níveis do diretório: junior, pleno, senior."
    )


async def test_conferir_sem_tipo_pergunta_se_e_admissao_ou_desligamento() -> None:
    resultado = await conferir(lido(pessoa="Ana Souza"), CATALOGO, DiretorioFalso())

    assert resultado.pergunta == "O pedido é uma admissão ou um desligamento?"


async def test_conferir_sem_tipo_e_sem_pessoa_pergunta_os_dois() -> None:
    resultado = await conferir(lido(), CATALOGO, DiretorioFalso())

    assert resultado.pergunta == (
        "O pedido é uma admissão ou um desligamento e qual é o nome completo da pessoa?"
    )


async def test_conferir_admissao_com_nome_sem_sobrenome_pede_o_nome_completo() -> None:
    resultado = await conferir(
        lido(
            tipo="admissao",
            pessoa="Carla",
            time="risco",
            cargo="engenheiro-de-software",
            nivel="pleno",
        ),
        CATALOGO,
        DiretorioFalso(),
    )

    assert (resultado.conferido, resultado.pergunta) == (
        None,
        "Qual é o nome completo de Carla, com sobrenome?",
    )


async def test_conferir_desligamento_usa_o_email_do_diretorio() -> None:
    resultado = await conferir(
        lido(tipo="desligamento", pessoa="Marcos Vieira"), CATALOGO, DiretorioFalso()
    )

    assert (resultado.conferido, resultado.pedido) == (
        PedidoConferido(
            tipo="desligamento", pessoa="Marcos Vieira", email="marcos.vieira@nimbus.dev"
        ),
        PedidoEstruturado(tipo="desligamento", pessoa="Marcos Vieira"),
    )


async def test_conferir_desligamento_de_pessoa_fora_do_diretorio_pergunta_quem_e() -> None:
    resultado = await conferir(
        lido(tipo="desligamento", pessoa="Fulano de Tal"), CATALOGO, DiretorioFalso()
    )

    assert (resultado.conferido, resultado.pergunta) == (
        None,
        "Não encontrei Fulano de Tal no diretório. Qual é o nome completo ou o e-mail da pessoa?",
    )


async def test_conferir_desligamento_sem_pessoa_pergunta_o_nome() -> None:
    resultado = await conferir(lido(tipo="desligamento"), CATALOGO, DiretorioFalso())

    assert resultado.pergunta == "Qual é o nome completo da pessoa?"


def test_instrucao_para_lista_os_ids_validos_do_diretorio() -> None:
    texto = instrucao_para(CATALOGO)

    assert [
        linha
        for linha in (
            "- pagamentos (Pagamentos)",
            "- risco (Risco)",
            "- plataforma (Plataforma)",
            "- dados (Dados)",
            "- engenheiro-de-software (Engenheiro de software)",
            "- engenheiro-de-dados (Engenheiro de dados)",
            "- analista-de-produto (Analista de produto)",
            "Níveis: junior, pleno, senior",
        )
        if linha not in texto
    ] == []


async def test_instrucao_do_leitor_le_o_catalogo_guardado_na_sessao() -> None:
    contexto = SimpleNamespace(state={"catalogo": CATALOGO.model_dump(mode="json")})

    texto = await instrucao_do_leitor(contexto)  # type: ignore[arg-type]

    assert "- dados (Dados)" in texto
