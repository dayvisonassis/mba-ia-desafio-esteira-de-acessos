"""Gate `readme`: o README da entrega tem as seções pedidas e só aponta o que existe.

Fora da lista padrão até a feature de entrega (F07), que substitui o enunciado pelo README.

Reprova quando:
- faltam as seções (títulos) "Arquitetura", "Garantias" ou "Como rodar";
- um link relativo do README aponta um arquivo que não existe, ou linhas (#L10-L20) além do fim;
- um caminho de arquivo citado entre crases (`esteira/x.py`) não existe;
- a seção Garantias não tem as subseções "Garantia 1" a "Garantia 5", cada uma com ao menos um
  link para um arquivo de código que existe;
- um bloco de código da seção Garantias traz uma linha que não existe no arquivo do link que o
  precede (trecho inventado ou desatualizado).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from _comum import RAIZ, preparar_saida, relatar

SECOES = ("Arquitetura", "Garantias", "Como rodar")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
CAMINHO_EM_CRASE = re.compile(r"`((?:[\w.\-]+/)+[\w.\-]+\.(?:py|md|json|toml|lock|example))`")
LINHAS = re.compile(r"#L(\d+)(?:-L(\d+))?$")
BLOCO = re.compile(r"```[^\n]*\n(.*?)```", re.S)


def _titulos(texto: str) -> dict[str, int]:
    return {m[2].strip(): m.start() for m in re.finditer(r"^(#{1,3})\s+(.+)$", texto, re.M)}


def _secao(texto: str, titulo: str) -> str:
    achado = re.search(rf"^(#{{1,3}})\s+{re.escape(titulo)}\s*$", texto, re.M)
    if not achado:
        return ""
    nivel = len(achado[1])
    resto = texto[achado.end() :]
    fim = re.search(rf"^#{{1,{nivel}}}\s+", resto, re.M)
    return resto[: fim.start()] if fim else resto


def _alvo_local(destino: str) -> tuple[Path, str] | None:
    if re.match(r"^[a-z]+://|^mailto:|^#", destino):
        return None
    caminho, _, ancora = destino.partition("#")
    return Path(caminho), ancora


def _arquivos_py(trecho: str) -> list[Path]:
    """Arquivos .py locais apontados pelos links de um trecho, na ordem em que aparecem."""
    arquivos = []
    for destino in LINK.findall(trecho):
        alvo = _alvo_local(destino)
        if alvo is not None and alvo[0].suffix == ".py":
            arquivos.append(RAIZ / alvo[0])
    return arquivos


def verificar() -> int:
    falhas: list[str] = []
    readme = RAIZ / "README.md"
    if not readme.is_file():
        return relatar("readme", ["README.md não existe"], "")
    texto = readme.read_text(encoding="utf-8")
    titulos = _titulos(texto)
    for secao in SECOES:
        if secao not in titulos:
            falhas.append(f"falta a seção '{secao}'")

    for destino in LINK.findall(texto):
        alvo = _alvo_local(destino)
        if alvo is None:
            continue
        caminho, ancora = alvo
        arquivo = RAIZ / caminho
        if not arquivo.exists():
            falhas.append(f"link para arquivo inexistente: {destino}")
            continue
        linhas = LINHAS.search("#" + ancora) if ancora else None
        if linhas and arquivo.is_file():
            total = len(arquivo.read_text(encoding="utf-8").splitlines())
            ultima = int(linhas[2] or linhas[1])
            if ultima > total:
                falhas.append(f"link {destino} aponta a linha {ultima}, mas o arquivo tem {total}")

    for citado in CAMINHO_EM_CRASE.findall(texto):
        if not (RAIZ / citado).exists():
            falhas.append(f"caminho citado não existe: {citado}")

    garantias = _secao(texto, "Garantias")
    titulos_garantias = list(_titulos(garantias))
    for numero in range(1, 6):
        titulo = next((t for t in titulos_garantias if t.startswith(f"Garantia {numero}")), None)
        sub = _secao(garantias, titulo) if titulo else ""
        if not sub:
            falhas.append(f"seção Garantias sem a subseção 'Garantia {numero}'")
            continue
        if not any(arquivo.is_file() for arquivo in _arquivos_py(sub)):
            falhas.append(f"Garantia {numero} não aponta nenhum arquivo .py que exista")
        posicao = 0
        for bloco in BLOCO.finditer(sub):
            anteriores = _arquivos_py(sub[posicao : bloco.start()])
            posicao = bloco.end()
            if not anteriores or not anteriores[-1].is_file():
                continue
            arquivo = anteriores[-1]
            existentes = {li.strip() for li in arquivo.read_text(encoding="utf-8").splitlines()}
            for linha in bloco[1].splitlines():
                limpa = linha.strip()
                if limpa and limpa not in ("...", "…", "# ...") and limpa not in existentes:
                    falhas.append(
                        f"Garantia {numero}: trecho não encontrado em "
                        f"{arquivo.relative_to(RAIZ).as_posix()}: {limpa[:70]!r}"
                    )

    return relatar("readme", falhas, "seções presentes; arquivos, linhas e trechos citados existem")


if __name__ == "__main__":
    preparar_saida()
    sys.exit(verificar())
