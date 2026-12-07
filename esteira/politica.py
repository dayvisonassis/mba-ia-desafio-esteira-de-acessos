"""Política de acessos da Nimbus, aplicada em código (garantia 1: quem decide acesso é a política).

Este é o único módulo da esteira que lê o arquivo da política (`<raiz>/dados/politica.json`). Ele
não importa o ADK nem o SDK do Gemini: o modelo não escolhe, não acrescenta e não remove acesso. Na
admissão, a pessoa recebe a soma dos três blocos — `todos`, o bloco do time em `por_time` e o do
nível em `por_nivel` —, sem repetição; os acessos listados em `sensiveis` ficam separados, à espera
do gestor do time.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CAMINHO_POLITICA = Path(__file__).resolve().parents[1] / "dados" / "politica.json"

Sistema = Literal["email", "github", "chat", "nuvem"]
SISTEMAS: tuple[Sistema, ...] = ("email", "github", "chat", "nuvem")
CAMPOS_DA_POLITICA: dict[Sistema, str] = {
    "github": "times_github",
    "chat": "canais",
    "nuvem": "papeis_nuvem",
}


class PoliticaIncompleta(ValueError):
    """O time ou o nível do pedido não aparece na política."""


class BlocoPolitica(BaseModel):
    """Um bloco da política: e-mail, times do GitHub, canais do chat e papéis da nuvem."""

    model_config = ConfigDict(extra="forbid")

    email: bool = False
    times_github: list[str] = Field(default_factory=list)
    canais: list[str] = Field(default_factory=list)
    papeis_nuvem: list[str] = Field(default_factory=list)


class Politica(BaseModel):
    """O arquivo da política inteiro."""

    todos: BlocoPolitica = Field(default_factory=BlocoPolitica)
    por_time: dict[str, BlocoPolitica] = Field(default_factory=dict)
    por_nivel: dict[str, BlocoPolitica] = Field(default_factory=dict)
    sensiveis: BlocoPolitica = Field(default_factory=BlocoPolitica)


class Acesso(BaseModel):
    """Um acesso: a conta de e-mail, um time do GitHub, um canal do chat ou um papel na nuvem."""

    model_config = ConfigDict(frozen=True)

    sistema: Sistema
    recurso: str

    @property
    def rotulo(self) -> str:
        """`"<sistema>:<recurso>"`, como em `acessos.criados`."""
        return f"{self.sistema}:{self.recurso}"


class AcessosCalculados(BaseModel):
    """Os acessos de uma pessoa pela política: os comuns e os sensíveis, na ordem da política."""

    email: str
    comuns: list[Acesso]
    sensiveis: list[Acesso]

    def comuns_de(self, sistema: Sistema) -> list[Acesso]:
        """Os acessos comuns de um sistema."""
        return [acesso for acesso in self.comuns if acesso.sistema == sistema]

    def resumo(self) -> dict[str, object]:
        """O detalhe da etapa `acessos_calculados` da trilha."""
        return {
            "email": self.email,
            "comuns": [acesso.rotulo for acesso in self.comuns],
            "sensiveis": [acesso.rotulo for acesso in self.sensiveis],
        }


def carregar_politica(caminho: Path = CAMINHO_POLITICA) -> Politica:
    """Lê e valida o arquivo da política."""
    return Politica.model_validate(json.loads(caminho.read_text(encoding="utf-8")))


def _sem_repetir(itens: list[str]) -> list[str]:
    return list(dict.fromkeys(itens))


def calcular_acessos(politica: Politica, *, email: str, time: str, nivel: str) -> AcessosCalculados:
    """Os acessos que a política dá a quem entra no `time` com o `nivel`.

    Soma `todos`, `por_time[time]` e `por_nivel[nivel]`; um acesso repetido entre blocos conta uma
    vez, na posição da primeira aparição. Lança `PoliticaIncompleta` quando o time ou o nível não
    está na política.
    """
    if time not in politica.por_time:
        raise PoliticaIncompleta(f"o time {time} não está na política")
    if nivel not in politica.por_nivel:
        raise PoliticaIncompleta(f"o nível {nivel} não está na política")
    blocos = (politica.todos, politica.por_time[time], politica.por_nivel[nivel])
    sensiveis = politica.sensiveis
    todos: list[Acesso] = []
    if any(bloco.email for bloco in blocos):
        todos.append(Acesso(sistema="email", recurso=email))
    for sistema, campo in CAMPOS_DA_POLITICA.items():
        recursos = _sem_repetir([r for bloco in blocos for r in getattr(bloco, campo)])
        todos.extend(Acesso(sistema=sistema, recurso=recurso) for recurso in recursos)

    def sensivel(acesso: Acesso) -> bool:
        campo = CAMPOS_DA_POLITICA.get(acesso.sistema)
        return campo is not None and acesso.recurso in getattr(sensiveis, campo)

    return AcessosCalculados(
        email=email,
        comuns=[acesso for acesso in todos if not sensivel(acesso)],
        sensiveis=[acesso for acesso in todos if sensivel(acesso)],
    )


class AlvosDeRevogacao(BaseModel):
    """Onde o desligamento procura a pessoa: os times do GitHub e os canais do chat da política."""

    times_github: list[str]
    canais: list[str]


def alvos_de_revogacao(politica: Politica) -> AlvosDeRevogacao:
    """Todos os times e canais que aparecem em algum bloco da política, inclusive `sensiveis`.

    O GitHub e o chat não listam os times e canais de uma pessoa: o desligamento procura nos que a
    política usa (requisito 6). E-mail e nuvem são lidos pelo e-mail da pessoa.
    """
    blocos = [
        politica.todos,
        *politica.por_time.values(),
        *politica.por_nivel.values(),
        politica.sensiveis,
    ]
    return AlvosDeRevogacao(
        times_github=_sem_repetir([time for bloco in blocos for time in bloco.times_github]),
        canais=_sem_repetir([canal for bloco in blocos for canal in bloco.canais]),
    )
