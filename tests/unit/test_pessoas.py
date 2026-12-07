"""Testes de unidade de esteira/pessoas.py (F02, superfície PES-01: regra de negócio 3)."""

from __future__ import annotations

import pytest

from esteira.pessoas import derivar_email, tem_sobrenome


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("Carla Mendes", "carla.mendes@nimbus.dev"),
        ("Otávio Lins", "otavio.lins@nimbus.dev"),
        ("Maria da Silva Souza", "maria.souza@nimbus.dev"),
        ("  Rodrigo   Salles  ", "rodrigo.salles@nimbus.dev"),
        ("Ana D'Ávila", "ana.davila@nimbus.dev"),
        ("TIAGO PRADO", "tiago.prado@nimbus.dev"),
    ],
    ids=["simples", "acentos", "nomes-do-meio", "espacos-extras", "apostrofo", "maiusculas"],
)
def test_derivar_email_usa_primeiro_nome_e_ultimo_sobrenome(nome: str, esperado: str) -> None:
    assert derivar_email(nome) == esperado


def test_derivar_email_recusa_nome_sem_sobrenome() -> None:
    with pytest.raises(ValueError, match="não tem sobrenome"):
        derivar_email("Carla")


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [("Carla Mendes", True), ("Carla", False), ("  Carla   ", False), ("", False)],
    ids=["com-sobrenome", "so-o-nome", "so-o-nome-com-espacos", "vazio"],
)
def test_tem_sobrenome_diz_se_ha_nome_e_sobrenome(nome: str, esperado: bool) -> None:
    assert tem_sobrenome(nome) is esperado
