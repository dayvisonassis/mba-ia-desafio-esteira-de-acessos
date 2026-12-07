"""Configuração da esteira.

Único módulo da solução que lê variáveis de ambiente (gate `fronteiras`, regra F3). Carrega o
`.env` (o da pasta atual ou, na falta dele, o da raiz do projeto) sem sobrescrever o que já está
no ambiente, aplica os padrões e recusa a ausência da chave do Google AI Studio.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from types import EllipsisType

from dotenv import load_dotenv

RAIZ_PROJETO = Path(__file__).resolve().parents[1]
MODELO_PADRAO = "gemini-3.1-flash-lite"
# 127.0.0.1, e não "localhost": os serviços da Nimbus escutam só no IPv4, e no Windows cada conexão
# a "localhost" espera ~1 s pela recusa do IPv6 (::1) antes de tentar o IPv4.
URL_SISTEMAS_PADRAO = "http://127.0.0.1:8100"
URL_DIRETORIO_PADRAO = "http://127.0.0.1:8765/mcp"
DIR_DADOS_PADRAO = "var"
HOST = "127.0.0.1"
PORTA = 8000
MENSAGEM_SEM_CHAVE = "Defina GOOGLE_API_KEY no arquivo .env (veja o README, seção Como rodar)"


class ConfiguracaoInvalida(Exception):
    """A configuração não permite subir a esteira."""


@dataclass(frozen=True)
class Configuracao:
    """Parâmetros da esteira. A chave nunca aparece na representação do objeto."""

    chave_api: str = field(repr=False)
    modelo: str = MODELO_PADRAO
    url_sistemas: str = URL_SISTEMAS_PADRAO
    url_diretorio: str = URL_DIRETORIO_PADRAO
    dir_dados: Path = RAIZ_PROJETO / DIR_DADOS_PADRAO
    host: str = HOST
    porta: int = PORTA

    @property
    def caminho_banco(self) -> Path:
        """Banco dos pedidos e da trilha."""
        return self.dir_dados / "esteira.db"

    @property
    def caminho_sessoes(self) -> Path:
        """Banco das sessões do ADK (criado pela leitura do pedido)."""
        return self.dir_dados / "adk-sessoes.db"


def _arquivo_env_padrao() -> Path:
    """O `.env` da pasta atual; se não houver, o da raiz do projeto."""
    atual = Path(".env")
    return atual if atual.is_file() else RAIZ_PROJETO / ".env"


def carregar_configuracao(arquivo_env: Path | EllipsisType | None = ...) -> Configuracao:
    """Lê o `.env` (quando existe) e as variáveis de ambiente e monta a configuração.

    Sem argumento, procura o `.env` na pasta atual e, se não houver, na raiz do projeto (o
    `uv run` pode ser disparado de uma subpasta); `None` dispensa o arquivo. Variáveis vazias
    valem como ausentes e caem no padrão; `ESTEIRA_DIR_DADOS` relativo é resolvido a partir da
    raiz do projeto. Sem `GOOGLE_API_KEY`, lança `ConfiguracaoInvalida` com a mensagem que diz
    como corrigir.
    """
    if isinstance(arquivo_env, EllipsisType):
        arquivo_env = _arquivo_env_padrao()
    if arquivo_env is not None and arquivo_env.is_file():
        load_dotenv(arquivo_env, override=False)

    chave = os.getenv("GOOGLE_API_KEY", "").strip()
    if not chave:
        raise ConfiguracaoInvalida(MENSAGEM_SEM_CHAVE)

    return Configuracao(
        chave_api=chave,
        modelo=os.getenv("GEMINI_MODELO", "").strip() or MODELO_PADRAO,
        url_sistemas=os.getenv("NIMBUS_SISTEMAS_URL", "").strip() or URL_SISTEMAS_PADRAO,
        url_diretorio=os.getenv("NIMBUS_DIRETORIO_URL", "").strip() or URL_DIRETORIO_PADRAO,
        dir_dados=RAIZ_PROJETO / (os.getenv("ESTEIRA_DIR_DADOS", "").strip() or DIR_DADOS_PADRAO),
    )
