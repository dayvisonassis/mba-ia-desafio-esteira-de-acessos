"""Testes de unidade de esteira/config.py (F01, superfície CFG-01)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from esteira import config
from esteira.config import (
    RAIZ_PROJETO,
    Configuracao,
    ConfiguracaoInvalida,
    carregar_configuracao,
)

VARIAVEIS = (
    "GOOGLE_API_KEY",
    "GEMINI_MODELO",
    "NIMBUS_SISTEMAS_URL",
    "NIMBUS_DIRETORIO_URL",
    "ESTEIRA_DIR_DADOS",
)


class ArquivoFalso:
    """Caminho de .env que diz se existe, sem tocar no sistema de arquivos."""

    def __init__(self, existe: bool) -> None:
        self.existe = existe

    def is_file(self) -> bool:
        return self.existe


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    for nome in VARIAVEIS:
        # setenv antes de delenv: o desfazer remove o que `load_dotenv` puser no ambiente
        monkeypatch.setenv(nome, "")
        monkeypatch.delenv(nome)


def test_carregar_configuracao_aplica_os_padroes_quando_so_a_chave_existe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "chave-de-teste")

    resultado = carregar_configuracao(arquivo_env=None)

    assert resultado == Configuracao(
        chave_api="chave-de-teste",
        modelo="gemini-3.1-flash-lite",
        url_sistemas="http://127.0.0.1:8100",
        url_diretorio="http://127.0.0.1:8765/mcp",
        dir_dados=RAIZ_PROJETO / "var",
        host="127.0.0.1",
        porta=8000,
    )


def test_carregar_configuracao_usa_cada_variavel_definida(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "chave-de-teste")
    monkeypatch.setenv("GEMINI_MODELO", "gemini-3.5-flash-lite")
    monkeypatch.setenv("NIMBUS_SISTEMAS_URL", "http://sistemas.exemplo:9100")
    monkeypatch.setenv("NIMBUS_DIRETORIO_URL", "http://diretorio.exemplo:9765/mcp")
    monkeypatch.setenv("ESTEIRA_DIR_DADOS", "dados-locais")

    resultado = carregar_configuracao(arquivo_env=None)

    assert (
        resultado.modelo,
        resultado.url_sistemas,
        resultado.url_diretorio,
        resultado.dir_dados,
    ) == (
        "gemini-3.5-flash-lite",
        "http://sistemas.exemplo:9100",
        "http://diretorio.exemplo:9765/mcp",
        RAIZ_PROJETO / "dados-locais",
    )


def test_carregar_configuracao_volta_ao_padrao_quando_a_variavel_esta_vazia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "chave-de-teste")
    monkeypatch.setenv("GEMINI_MODELO", "   ")
    monkeypatch.setenv("ESTEIRA_DIR_DADOS", "")

    resultado = carregar_configuracao(arquivo_env=None)

    assert (resultado.modelo, resultado.dir_dados) == (
        "gemini-3.1-flash-lite",
        RAIZ_PROJETO / "var",
    )


def test_carregar_configuracao_remove_espacos_em_volta_da_chave(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "  chave-de-teste  ")

    assert carregar_configuracao(arquivo_env=None).chave_api == "chave-de-teste"


def test_carregar_configuracao_recusa_quando_a_chave_esta_ausente() -> None:
    with pytest.raises(ConfiguracaoInvalida, match=r"Defina GOOGLE_API_KEY .*README"):
        carregar_configuracao(arquivo_env=None)


@pytest.mark.parametrize("valor", ["", "   "], ids=["vazia", "so-espacos"])
def test_carregar_configuracao_recusa_quando_a_chave_esta_vazia(
    monkeypatch: pytest.MonkeyPatch, valor: str
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", valor)

    with pytest.raises(ConfiguracaoInvalida, match=r"Defina GOOGLE_API_KEY .*README"):
        carregar_configuracao(arquivo_env=None)


def test_carregar_configuracao_le_o_env_existente_sem_sobrescrever_o_ambiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chamadas: list[tuple[Any, bool]] = []

    def carregar_falso(caminho: Any, override: bool) -> bool:
        chamadas.append((caminho, override))
        monkeypatch.setenv("GOOGLE_API_KEY", "chave-do-arquivo")
        return True

    monkeypatch.setattr(config, "load_dotenv", carregar_falso)
    arquivo = ArquivoFalso(existe=True)

    resultado = carregar_configuracao(arquivo_env=arquivo)  # type: ignore[arg-type]

    assert (chamadas, resultado.chave_api) == ([(arquivo, False)], "chave-do-arquivo")


def test_carregar_configuracao_ignora_env_inexistente(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[Any] = []
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: chamadas.append(args))
    monkeypatch.setenv("GOOGLE_API_KEY", "chave-de-teste")

    carregar_configuracao(arquivo_env=ArquivoFalso(existe=False))  # type: ignore[arg-type]

    assert chamadas == []


def test_carregar_configuracao_nao_le_arquivo_quando_recebe_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chamadas: list[Any] = []
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: chamadas.append(args))
    monkeypatch.setenv("GOOGLE_API_KEY", "chave-de-teste")

    carregar_configuracao(arquivo_env=None)

    assert chamadas == []


def test_configuracao_nao_mostra_a_chave_na_representacao() -> None:
    texto = repr(Configuracao(chave_api="segredo-que-nao-aparece"))

    assert "segredo-que-nao-aparece" not in texto


def test_configuracao_monta_os_caminhos_dos_bancos_na_pasta_de_dados() -> None:
    resultado = Configuracao(chave_api="x", dir_dados=Path("base"))

    assert (resultado.caminho_banco, resultado.caminho_sessoes) == (
        Path("base") / "esteira.db",
        Path("base") / "adk-sessoes.db",
    )


def test_carregar_configuracao_mantem_a_pasta_de_dados_absoluta(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "chave-de-teste")
    monkeypatch.setenv("ESTEIRA_DIR_DADOS", str(tmp_path))

    assert carregar_configuracao(arquivo_env=None).dir_dados == tmp_path


def test_carregar_configuracao_sem_argumento_le_o_env_da_pasta_atual(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text("GOOGLE_API_KEY=chave-da-pasta-atual\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert carregar_configuracao().chave_api == "chave-da-pasta-atual"


def test_carregar_configuracao_sem_argumento_procura_o_env_na_raiz_do_projeto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    raiz = tmp_path / "raiz"
    subpasta = tmp_path / "outra-pasta"
    raiz.mkdir()
    subpasta.mkdir()
    (raiz / ".env").write_text("GOOGLE_API_KEY=chave-da-raiz\n", encoding="utf-8")
    monkeypatch.setattr(config, "RAIZ_PROJETO", raiz)
    monkeypatch.chdir(subpasta)

    assert carregar_configuracao().chave_api == "chave-da-raiz"


def test_carregar_configuracao_sem_env_em_lugar_nenhum_recusa(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(config, "RAIZ_PROJETO", tmp_path / "raiz")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ConfiguracaoInvalida, match="GOOGLE_API_KEY"):
        carregar_configuracao()
