"""Gate `segredos`: nenhuma chave de API versionada e um .env.example completo e sem segredo.

Reprova quando:
- um arquivo `.env` está versionado, ou `.env` não está ignorado pelo Git;
- `.env.example` não existe, não está versionado, não lista `GOOGLE_API_KEY` ou alguma variável que
  o código de `esteira/` lê, ou traz valor numa variável secreta (nome com KEY, SECRET, TOKEN,
  PASSWORD, SENHA ou CHAVE);
- uma chave do Google (`AIza` + 35 caracteres, ou `AQ.` + 40 ou mais) aparece num arquivo
  versionado, num arquivo novo não ignorado ou em qualquer commit do histórico;
- o valor de uma variável secreta do `.env` local aparece num desses lugares.

Nunca imprime o valor encontrado: só o arquivo e a linha, ou o commit.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

from _comum import RAIZ, git, preparar_saida, relatar

PADRAO_CHAVE = re.compile(r"AIza[0-9A-Za-z_\-]{35}|AQ\.[0-9A-Za-z_\-]{40,}")
NOME_SECRETO = re.compile(r"KEY|SECRET|TOKEN|PASSWORD|SENHA|CHAVE", re.IGNORECASE)
OBRIGATORIAS = ("GOOGLE_API_KEY",)


def ler_env(caminho: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        valores[nome.strip().removeprefix("export ").strip()] = valor.strip().strip("'\"")
    return valores


def variaveis_lidas_pelo_codigo() -> set[str]:
    """Nomes passados a os.getenv / os.environ.get / os.environ[...] em esteira/."""
    nomes: set[str] = set()
    pasta = RAIZ / "esteira"
    if not pasta.is_dir():
        return nomes
    for arquivo in pasta.rglob("*.py"):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"), filename=str(arquivo))
        for no in ast.walk(arvore):
            alvo = None
            if isinstance(no, ast.Call) and no.args:
                funcao = ast.unparse(no.func)
                if funcao.endswith(("getenv", "environ.get", "environ.setdefault")):
                    alvo = no.args[0]
            elif isinstance(no, ast.Subscript) and ast.unparse(no.value).endswith("environ"):
                alvo = no.slice
            if isinstance(alvo, ast.Constant) and isinstance(alvo.value, str):
                nomes.add(alvo.value)
    return nomes


def arquivos_a_examinar() -> list[str]:
    saida = git("ls-files", "--cached", "--others", "--exclude-standard").stdout
    return [linha for linha in sorted(set(saida.splitlines())) if (RAIZ / linha).is_file()]


def verificar() -> int:
    falhas: list[str] = []

    versionados = git("ls-files").stdout.splitlines()
    for caminho in versionados:
        if Path(caminho).name == ".env":
            falhas.append(f"arquivo .env versionado: {caminho}")
    if git("check-ignore", "-q", ".env", verificar=False).returncode != 0:
        falhas.append(".env não está ignorado pelo .gitignore")

    exemplo = RAIZ / ".env.example"
    if not exemplo.is_file():
        falhas.append(".env.example não existe na raiz")
    else:
        if (
            ".env.example" not in versionados
            and git("ls-files", "--others", "--exclude-standard", ".env.example").stdout.strip()
            == ""
        ):
            falhas.append(".env.example existe mas está ignorado pelo Git")
        valores = ler_env(exemplo)
        for nome in sorted(set(OBRIGATORIAS) | variaveis_lidas_pelo_codigo()):
            if nome not in valores:
                falhas.append(f".env.example não lista a variável {nome}")
        for nome, valor in valores.items():
            if NOME_SECRETO.search(nome) and valor:
                falhas.append(
                    f".env.example traz valor na variável secreta {nome} (valor ocultado)"
                )

    segredos_locais: list[str] = []
    env_local = RAIZ / ".env"
    if env_local.is_file():
        segredos_locais = [
            v for n, v in ler_env(env_local).items() if NOME_SECRETO.search(n) and len(v) >= 8
        ]

    for caminho in arquivos_a_examinar():
        try:
            texto = (RAIZ / caminho).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for numero, linha in enumerate(texto.splitlines(), start=1):
            if PADRAO_CHAVE.search(linha):
                falhas.append(f"chave do Google em {caminho}:{numero} (valor ocultado)")
            if any(segredo in linha for segredo in segredos_locais):
                falhas.append(f"valor de variável secreta do .env em {caminho}:{numero} (ocultado)")

    historico = git("log", "-p", "--all", "--no-color", "--format=commit %H").stdout
    commit_atual = "?"
    vistos: set[str] = set()
    for linha in historico.splitlines():
        if linha.startswith("commit "):
            commit_atual = linha.split()[1][:10]
            continue
        if not linha.startswith(("+", "-")):
            continue
        achou_chave = PADRAO_CHAVE.search(linha)
        achou_local = any(segredo in linha for segredo in segredos_locais)
        if (achou_chave or achou_local) and commit_atual not in vistos:
            vistos.add(commit_atual)
            tipo = "chave do Google" if achou_chave else "valor de variável secreta do .env"
            falhas.append(f"{tipo} no histórico, commit {commit_atual} (valor ocultado)")

    return relatar(
        "segredos",
        falhas,
        ".env fora do Git, .env.example completo e sem segredo, nenhuma chave no repositório "
        "nem no histórico",
    )


if __name__ == "__main__":
    preparar_saida()
    sys.exit(verificar())
