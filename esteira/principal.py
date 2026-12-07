"""Ponto de entrada do comando `uv run esteira-api`.

Carrega a configuração (recusando subir sem `GOOGLE_API_KEY`), registra o que está em uso sem
expor a chave e sobe a API em `http://localhost:8000`.
"""

from __future__ import annotations

import logging
import sys

import uvicorn

from esteira.api import criar_app
from esteira.config import ConfiguracaoInvalida, carregar_configuracao

CODIGO_CONFIGURACAO_INVALIDA = 2

log = logging.getLogger("esteira")


def main() -> None:
    """Sobe a API da esteira; sai com código 2 quando a configuração é inválida."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        configuracao = carregar_configuracao()
    except ConfiguracaoInvalida as erro:
        print(f"esteira-api: {erro}", file=sys.stderr)
        raise SystemExit(CODIGO_CONFIGURACAO_INVALIDA) from None

    log.info(
        "Esteira de acessos em http://localhost:%d | modelo %s | sistemas %s | diretório %s"
        " | dados em %s",
        configuracao.porta,
        configuracao.modelo,
        configuracao.url_sistemas,
        configuracao.url_diretorio,
        configuracao.dir_dados,
    )
    uvicorn.run(criar_app(configuracao), host=configuracao.host, port=configuracao.porta)
