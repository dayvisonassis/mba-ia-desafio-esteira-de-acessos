"""Gate `adk-fixado`: Google ADK com versão exata, na série 2 e igual ou superior à 2.2.0.

Reprova quando `pyproject.toml` não declara `google-adk==X.Y.Z` (com ou sem extras) nas
dependências do projeto, quando a versão está fora da série 2 ou abaixo de 2.2.0, ou quando o
`uv.lock` resolve outra versão.
"""

from __future__ import annotations

import re
import sys
import tomllib

from _comum import RAIZ, preparar_saida, relatar

ESPECIFICADOR = re.compile(r"^google-adk(\[[^\]]*\])?\s*==\s*(\d+)\.(\d+)\.(\d+)\s*$")


def verificar() -> int:
    falhas: list[str] = []
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    dependencias = projeto.get("project", {}).get("dependencies", [])
    declaradas = [d for d in dependencias if re.match(r"^google-adk\b", d.strip())]
    versao: tuple[int, int, int] | None = None
    if not declaradas:
        falhas.append("pyproject.toml não declara google-adk nas dependências do projeto")
    elif len(declaradas) > 1:
        falhas.append(f"google-adk declarado mais de uma vez: {declaradas}")
    else:
        achado = ESPECIFICADOR.match(declaradas[0].strip())
        if not achado:
            falhas.append(f"versão não fixada com '==X.Y.Z': {declaradas[0]!r}")
        else:
            versao = (int(achado[2]), int(achado[3]), int(achado[4]))
            if versao[0] != 2 or versao < (2, 2, 0):
                falhas.append(
                    f"versão {'.'.join(map(str, versao))} fora da série 2 ou abaixo de 2.2.0"
                )

    if versao is not None:
        trava = tomllib.loads((RAIZ / "uv.lock").read_text(encoding="utf-8"))
        travadas = [p["version"] for p in trava.get("package", []) if p.get("name") == "google-adk"]
        esperada = ".".join(map(str, versao))
        if travadas != [esperada]:
            falhas.append(f"uv.lock resolve google-adk {travadas}, esperado [{esperada!r}]")

    texto_versao = ".".join(map(str, versao)) if versao else "?"
    return relatar(
        "adk-fixado", falhas, f"google-adk=={texto_versao} no pyproject.toml e no uv.lock"
    )


if __name__ == "__main__":
    preparar_saida()
    sys.exit(verificar())
