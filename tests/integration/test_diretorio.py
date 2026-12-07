"""Testes de integração de esteira/diretorio.py (F02, DIR-01), contra o servidor MCP real.

O diretório é somente leitura: os testes não criam nem removem nada. As consultas ficam no log do
próprio servidor, `var/diretorio-consultas.log`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from esteira.diretorio import DiretorioIndisponivel, DiretorioMcp

LOG = Path(__file__).resolve().parents[2] / "var" / "diretorio-consultas.log"


async def test_catalogo_traz_times_com_gestor_cargos_e_niveis(url_diretorio: str) -> None:
    catalogo = await DiretorioMcp(url_diretorio).catalogo()

    assert (
        [(t.id, t.gestor.nome) for t in catalogo.times],
        [c.id for c in catalogo.cargos],
        catalogo.niveis,
    ) == (
        [
            ("pagamentos", "Helena Braga"),
            ("risco", "Otávio Lins"),
            ("plataforma", "Sofia Arantes"),
            ("dados", "Caio Ferraz"),
        ],
        ["engenheiro-de-software", "engenheiro-de-dados", "analista-de-produto"],
        ["junior", "pleno", "senior"],
    )


@pytest.mark.parametrize("termo", ["Dados", "dados", "DADOS"], ids=["nome", "id", "maiusculas"])
async def test_consultar_time_encontra_pelo_nome_ou_pelo_id(url_diretorio: str, termo: str) -> None:
    time = await DiretorioMcp(url_diretorio).consultar_time(termo)

    assert (time.id, time.gestor.email) == ("dados", "caio.ferraz@nimbus.dev")  # type: ignore[union-attr]


async def test_consultar_time_inexistente_devolve_none(url_diretorio: str) -> None:
    assert await DiretorioMcp(url_diretorio).consultar_time("Jurídico") is None


async def test_consultar_colaborador_devolve_o_email_do_diretorio(url_diretorio: str) -> None:
    colaborador = await DiretorioMcp(url_diretorio).consultar_colaborador("Marcos Vieira")

    assert (colaborador.email, colaborador.situacao) == ("marcos.vieira@nimbus.dev", "ativo")  # type: ignore[union-attr]


async def test_consultar_colaborador_inexistente_devolve_none(url_diretorio: str) -> None:
    assert await DiretorioMcp(url_diretorio).consultar_colaborador("Fulano de Tal") is None


async def test_diretorio_fora_do_ar_lanca_diretorio_indisponivel() -> None:
    with pytest.raises(DiretorioIndisponivel, match=r"127\.0\.0\.1:9/mcp"):
        await DiretorioMcp("http://127.0.0.1:9/mcp").consultar_time("Dados")


async def test_cada_consulta_fica_no_log_do_servidor(url_diretorio: str) -> None:
    antes = LOG.read_text(encoding="utf-8").count("\n") if LOG.exists() else 0

    await DiretorioMcp(url_diretorio).consultar_time("Risco")

    assert LOG.read_text(encoding="utf-8").count("\n") == antes + 1
