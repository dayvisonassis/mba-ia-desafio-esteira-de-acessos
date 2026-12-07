"""Regra do endereço de e-mail (regra de negócio 3 do enunciado).

O endereço é o primeiro nome e o último sobrenome, em minúsculas, sem acentos, separados por
ponto, seguidos de `@nimbus.dev`.
"""

from __future__ import annotations

import unicodedata

DOMINIO = "nimbus.dev"


def _normalizar(parte: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", parte)
    letras = (c for c in sem_acentos if not unicodedata.combining(c))
    return "".join(c for c in "".join(letras).lower() if c.isascii() and c.isalnum())


def partes_do_nome(nome: str) -> list[str]:
    """As palavras do nome que sobram depois de tirar acentos e sinais."""
    return [parte for parte in (_normalizar(p) for p in nome.split()) if parte]


def tem_sobrenome(nome: str) -> bool:
    """O nome tem ao menos um nome e um sobrenome."""
    return len(partes_do_nome(nome)) >= 2


def derivar_email(nome: str) -> str:
    """`primeiro.ultimo@nimbus.dev`; lança `ValueError` quando o nome não tem sobrenome."""
    partes = partes_do_nome(nome)
    if len(partes) < 2:
        raise ValueError(f"o nome {nome!r} não tem sobrenome")
    return f"{partes[0]}.{partes[-1]}@{DOMINIO}"
