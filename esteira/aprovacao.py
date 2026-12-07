"""Pendência de aprovação do gestor (garantia 2: nada sensível sem o gestor).

O ramo `aprovar_sensiveis` do workflow pausa com um `RequestInput` cuja mensagem e cujo payload saem
daqui. O payload carrega o tipo da pendência, o gestor do time (como o diretório o descreve) e os
acessos sensíveis em jogo; a projeção da API e o plugin da trilha leem esse formato.
"""

from __future__ import annotations

from typing import Any

from esteira.modelos import Gestor


def mensagem_de_aprovacao(gestor: Gestor, pessoa: str, acessos: list[str]) -> str:
    """A pergunta ao gestor, com o nome dele, a pessoa e os acessos sensíveis."""
    return f"{gestor.nome}, aprova os acessos sensíveis de {pessoa}: {', '.join(acessos)}?"


def payload_de_aprovacao(gestor: Gestor, acessos: list[str]) -> dict[str, Any]:
    """O payload da pausa: `{"tipo": "aprovacao", "gestor": {...}, "acessos": [...]}`."""
    return {"tipo": "aprovacao", "gestor": gestor.model_dump(), "acessos": list(acessos)}
