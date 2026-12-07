"""Utilidades compartilhadas pelos gates de qualidade (ver GATES.md).

Cada gate é um script que pode rodar sozinho (`uv run python scripts/gates/<id>.py`) e devolve um
código de saída: 0 passou, 1 reprovou, 3 o ambiente não permite verificar.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

PASSOU = 0
REPROVOU = 1
AMBIENTE = 3

# Pastas do repositório base que a solução não pode alterar (GATES.md, "Protected paths").
PASTAS_PROTEGIDAS = ("dados", "nimbus", "testes")
# Commit do repositório base, idêntico ao upstream devfullcycle/mba-ia-desafio-esteira-de-acessos.
COMMIT_BASE = "9acdff9"


def preparar_saida() -> None:
    """Garante UTF-8 na saída, inclusive no console do Windows."""
    for fluxo in (sys.stdout, sys.stderr):
        reconfigurar = getattr(fluxo, "reconfigure", None)
        if reconfigurar is not None:
            reconfigurar(encoding="utf-8", errors="replace")


def git(*args: str, verificar: bool = True) -> subprocess.CompletedProcess[str]:
    """Roda um comando git na raiz do repositório e devolve o resultado em texto."""
    return subprocess.run(
        ["git", "-C", str(RAIZ), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=verificar,
    )


def arquivos_python_da_solucao() -> list[Path]:
    """Arquivos .py versionados ou novos (não ignorados) fora das pastas protegidas."""
    saida = git("ls-files", "--cached", "--others", "--exclude-standard", "--", "*.py").stdout
    arquivos = []
    for linha in sorted(set(saida.splitlines())):
        caminho = Path(linha)
        if caminho.parts and caminho.parts[0] in PASTAS_PROTEGIDAS:
            continue
        if (RAIZ / caminho).is_file():
            arquivos.append(caminho)
    return arquivos


def relatar(gate: str, falhas: list[str], sucesso: str) -> int:
    """Imprime o resultado de um gate e devolve o código de saída."""
    if falhas:
        print(f"[{gate}] REPROVADO")
        for falha in falhas:
            print(f"  - {falha}")
        return REPROVOU
    print(f"[{gate}] ok — {sucesso}")
    return PASSOU
