"""Gate `protegidos`: dados/, nimbus/ e testes/ idênticas ao repositório base.

Reprova quando, sob essas pastas, o HEAD ou a cópia de trabalho diferem do commit base, ou quando
há arquivo novo não ignorado. Corrigir: `git checkout <base> -- <pasta>` e apagar o arquivo novo.
"""

from __future__ import annotations

import sys

from _comum import COMMIT_BASE, PASTAS_PROTEGIDAS, git, preparar_saida, relatar


def verificar() -> int:
    if git("cat-file", "-e", f"{COMMIT_BASE}^{{commit}}", verificar=False).returncode != 0:
        print(f"[protegidos] AMBIENTE: commit base {COMMIT_BASE} não encontrado neste clone")
        return 3
    falhas: list[str] = []
    pastas = list(PASTAS_PROTEGIDAS)
    no_head = git("diff", "--name-status", COMMIT_BASE, "HEAD", "--", *pastas).stdout.strip()
    if no_head:
        falhas += [f"commitado diferente da base: {linha}" for linha in no_head.splitlines()]
    na_copia = git("diff", "--name-status", COMMIT_BASE, "--", *pastas).stdout.strip()
    if na_copia:
        falhas += [
            f"cópia de trabalho diferente da base: {linha}" for linha in na_copia.splitlines()
        ]
    novos = git("ls-files", "--others", "--exclude-standard", "--", *pastas).stdout.strip()
    if novos:
        falhas += [f"arquivo novo em pasta protegida: {linha}" for linha in novos.splitlines()]
    return relatar(
        "protegidos",
        falhas,
        f"{', '.join(p + '/' for p in pastas)} idênticas ao commit base {COMMIT_BASE}",
    )


if __name__ == "__main__":
    preparar_saida()
    sys.exit(verificar())
