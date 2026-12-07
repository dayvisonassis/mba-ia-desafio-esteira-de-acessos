"""Gate `fronteiras`: o que o código da solução não pode alcançar (análise da árvore sintática).

Regras, em todo arquivo .py da solução (fora de dados/, nimbus/ e testes/), inclusive testes
próprios e scripts:
  F1. nenhum import de `nimbus` (import, from-import, __import__ ou importlib.import_module);
  F2. nenhuma referência ao arquivo do diretório da empresa: ele só é consultado pelo servidor MCP.
Regras do pacote esteira/:
  F3. variáveis de ambiente (os.getenv, os.environ) só são lidas em esteira/config.py;
  F4. no máximo um módulo cita o arquivo da política, e esse módulo não importa o ADK nem o SDK do
      Gemini: a lista de acessos é calculada por código, nunca pelo modelo.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from _comum import RAIZ, arquivos_python_da_solucao, preparar_saida, relatar

# Montados por partes para este arquivo não acusar a si mesmo.
PACOTE_PROIBIDO = "nim" + "bus"
ARQUIVO_DIRETORIO = "diretorio" + ".json"
ARQUIVO_POLITICA = "politica" + ".json"
MODULOS_DO_MODELO = ("google.adk", "google.genai")
MODULO_CONFIG = Path("esteira") / "config.py"
AVISO_AMBIENTE = f"lê variável de ambiente fora de {MODULO_CONFIG.as_posix()}"
AVISO_DIRETORIO = "referência ao arquivo do diretório; consulte pelo servidor MCP"


def _e_pacote_proibido(nome: str | None) -> bool:
    return bool(nome) and (nome == PACOTE_PROIBIDO or nome.startswith(PACOTE_PROIBIDO + "."))


def _importa_modelo(arvore: ast.AST) -> bool:
    for no in ast.walk(arvore):
        nomes: list[str] = []
        if isinstance(no, ast.Import):
            nomes = [alias.name for alias in no.names]
        elif isinstance(no, ast.ImportFrom) and no.module:
            nomes = [no.module]
        if any(n == m or n.startswith(m + ".") for n in nomes for m in MODULOS_DO_MODELO):
            return True
    return False


def verificar() -> int:
    falhas: list[str] = []
    modulos_da_politica: list[tuple[Path, ast.AST]] = []

    for caminho in arquivos_python_da_solucao():
        texto = (RAIZ / caminho).read_text(encoding="utf-8")
        try:
            arvore = ast.parse(texto, filename=str(caminho))
        except SyntaxError as erro:
            falhas.append(f"{caminho}:{erro.lineno}: erro de sintaxe, não foi possível analisar")
            continue
        no_pacote = caminho.parts[0] == "esteira"
        cita_politica = False

        for no in ast.walk(arvore):
            linha = getattr(no, "lineno", "?")
            if isinstance(no, ast.Import):
                for alias in no.names:
                    if _e_pacote_proibido(alias.name):
                        falhas.append(f"F1 {caminho}:{linha}: importa {alias.name}")
            elif isinstance(no, ast.ImportFrom) and no.level == 0 and _e_pacote_proibido(no.module):
                falhas.append(f"F1 {caminho}:{linha}: importa de {no.module}")
            elif isinstance(no, ast.Call) and no.args:
                funcao = ast.unparse(no.func)
                primeiro = no.args[0]
                if (
                    funcao.endswith(("__import__", "import_module"))
                    and isinstance(primeiro, ast.Constant)
                    and isinstance(primeiro.value, str)
                    and _e_pacote_proibido(primeiro.value)
                ):
                    falhas.append(f"F1 {caminho}:{linha}: importa {primeiro.value} dinamicamente")
                if (
                    no_pacote
                    and caminho != MODULO_CONFIG
                    and funcao.endswith(("getenv", "environ.get", "environ.setdefault"))
                ):
                    falhas.append(f"F3 {caminho}:{linha}: {AVISO_AMBIENTE}")
            elif (
                isinstance(no, ast.Subscript)
                and no_pacote
                and caminho != MODULO_CONFIG
                and ast.unparse(no.value).endswith("environ")
            ):
                falhas.append(f"F3 {caminho}:{linha}: {AVISO_AMBIENTE}")
            elif isinstance(no, ast.Constant) and isinstance(no.value, str):
                if ARQUIVO_DIRETORIO in no.value:
                    falhas.append(f"F2 {caminho}:{linha}: {AVISO_DIRETORIO}")
                if ARQUIVO_POLITICA in no.value and no_pacote:
                    cita_politica = True

        if cita_politica:
            modulos_da_politica.append((caminho, arvore))

    if len(modulos_da_politica) > 1:
        lista = ", ".join(str(c) for c, _ in modulos_da_politica)
        falhas.append(f"F4 mais de um módulo de esteira/ cita o arquivo da política: {lista}")
    for caminho, arvore in modulos_da_politica:
        if _importa_modelo(arvore):
            falhas.append(f"F4 {caminho}: o módulo da política importa o ADK ou o SDK do Gemini")

    politica = str(modulos_da_politica[0][0]) if modulos_da_politica else "nenhum ainda"
    return relatar(
        "fronteiras",
        falhas,
        f"sem import de {PACOTE_PROIBIDO}, sem leitura direta do diretório, ambiente só em "
        f"{MODULO_CONFIG.as_posix()}, política em um módulo sem modelo ({politica})",
    )


if __name__ == "__main__":
    preparar_saida()
    sys.exit(verificar())
