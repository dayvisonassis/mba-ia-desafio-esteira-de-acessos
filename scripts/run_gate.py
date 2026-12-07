"""Orquestrador dos gates de qualidade (ver GATES.md).

Uso:
  uv run python scripts/run_gate.py              # gates padrão, do mais barato ao mais caro
  uv run python scripts/run_gate.py lint unit    # só os gates pedidos (inclusive os fora do padrão)
  uv run python scripts/run_gate.py --lista      # lista os gates

Para na primeira falha. Saída: 0 tudo passou; 1 um gate reprovou; 3 o ambiente não permitiu
verificar (por exemplo, os serviços da Nimbus fora do ar para o gate de integração).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent / "gates"))

import adk_fixado
import fronteiras
import protegidos
import readme
import segredos
from _comum import AMBIENTE, PASSOU, RAIZ, REPROVOU, preparar_saida

PASTAS_DE_CODIGO = ("esteira", "scripts", "tests")
OPCOES_PYTEST = (
    "-q",
    "--import-mode=importlib",
    "-o",
    "asyncio_mode=auto",
    "-o",
    "pythonpath=.",
    "-p",
    "no:cacheprovider",
)


@dataclass(frozen=True)
class Gate:
    id: str
    label: str
    run: Callable[[], int]
    padrao: bool = True


def _rodar(comando: list[str]) -> int:
    print(f"  $ {' '.join(comando)}", flush=True)
    return subprocess.run(comando, cwd=RAIZ, check=False).returncode


def _pastas_existentes() -> list[str]:
    return [p for p in PASTAS_DE_CODIGO if (RAIZ / p).is_dir()]


def gate_lock() -> int:
    codigo = _rodar(["uv", "lock", "--check"])
    print(f"[lock] {'ok — uv.lock coerente com o pyproject.toml' if codigo == 0 else 'REPROVADO'}")
    return PASSOU if codigo == 0 else REPROVOU


def gate_lint() -> int:
    pastas = _pastas_existentes()
    verificacao = _rodar([sys.executable, "-m", "ruff", "check", *pastas])
    formato = _rodar([sys.executable, "-m", "ruff", "format", "--check", *pastas])
    ok = verificacao == 0 and formato == 0
    print(f"[lint] {'ok — ruff sem avisos e formatação conferida' if ok else 'REPROVADO'}")
    return PASSOU if ok else REPROVOU


def gate_typecheck() -> int:
    if not (RAIZ / "esteira").is_dir():
        print("[typecheck] ok — esteira/ ainda não existe; nada a verificar")
        return PASSOU
    codigo = _rodar([sys.executable, "-m", "mypy", "esteira"])
    print(f"[typecheck] {'ok — mypy sem erros' if codigo == 0 else 'REPROVADO'}")
    return PASSOU if codigo == 0 else REPROVOU


def _pytest(gate: str, pasta: str) -> int:
    if not (RAIZ / pasta).is_dir():
        print(f"[{gate}] ok — {pasta}/ ainda não existe; suíte vazia")
        return PASSOU
    codigo = _rodar([sys.executable, "-m", "pytest", pasta, *OPCOES_PYTEST])
    if codigo == 5:
        print(f"[{gate}] ok — nenhum teste ainda em {pasta}/; o gate cobra quando houver")
        return PASSOU
    print(f"[{gate}] {'ok — suíte verde' if codigo == 0 else 'REPROVADO'}")
    return PASSOU if codigo == 0 else REPROVOU


def gate_unit() -> int:
    return _pytest("unit", "tests/unit")


def _porta_aberta(url: str) -> bool:
    partes = urlparse(url)
    try:
        with socket.create_connection(
            (partes.hostname or "localhost", partes.port or 80), timeout=2
        ):
            return True
    except OSError:
        return False


def gate_integration() -> int:
    servicos = {
        "nimbus-sistemas": os.environ.get("NIMBUS_SISTEMAS_URL", "http://localhost:8100"),
        "nimbus-diretorio": os.environ.get("NIMBUS_DIRETORIO_URL", "http://localhost:8765/mcp"),
    }
    fora = [f"{nome} ({url})" for nome, url in servicos.items() if not _porta_aberta(url)]
    if fora:
        print(
            "[integration] AMBIENTE: serviços da Nimbus fora do ar: "
            + ", ".join(fora)
            + ". Suba-os a partir da raiz: `uv run nimbus-sistemas` e `uv run nimbus-diretorio`."
        )
        return AMBIENTE
    return _pytest("integration", "tests/integration")


GATES = (
    Gate("protegidos", "dados/, nimbus/ e testes/ idênticas à base", protegidos.verificar),
    Gate("segredos", "nenhuma chave versionada; .env.example completo", segredos.verificar),
    Gate("adk-fixado", "google-adk exato, série 2, >= 2.2.0", adk_fixado.verificar),
    Gate("lock", "uv.lock coerente", gate_lock),
    Gate(
        "fronteiras", "sem nimbus, sem diretório direto, política sem modelo", fronteiras.verificar
    ),
    Gate("lint", "ruff check + ruff format --check", gate_lint),
    Gate("typecheck", "mypy em esteira/", gate_typecheck),
    Gate("unit", "pytest tests/unit", gate_unit),
    Gate("integration", "pytest tests/integration (serviços da Nimbus no ar)", gate_integration),
    Gate(
        "readme", "README com as seções e referências que existem", readme.verificar, padrao=False
    ),
)


def main(argumentos: list[str]) -> int:
    preparar_saida()
    por_id = {gate.id: gate for gate in GATES}
    if argumentos[:1] == ["--lista"]:
        for gate in GATES:
            print(f"{gate.id:12} {'padrão' if gate.padrao else 'opcional'}  {gate.label}")
        return PASSOU
    desconhecidos = [a for a in argumentos if a not in por_id]
    if desconhecidos:
        print(f"gate desconhecido: {', '.join(desconhecidos)}. Use --lista.")
        return REPROVOU
    escolhidos = [por_id[a] for a in argumentos] if argumentos else [g for g in GATES if g.padrao]
    for gate in escolhidos:
        print(f"== {gate.id}: {gate.label}", flush=True)
        codigo = gate.run()
        if codigo != PASSOU:
            print(f"== parou em '{gate.id}' (saída {codigo})")
            return codigo
    print(f"== todos os {len(escolhidos)} gates passaram: {', '.join(g.id for g in escolhidos)}")
    return PASSOU


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
