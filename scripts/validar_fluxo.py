"""Roteiro de validação: executa e confere os 12 passos do fluxo do avaliador, na ordem.

Uso, a partir da raiz do projeto, com o `.env` preenchido, `uv sync` feito, os dois serviços da
Nimbus no ar (`uv run nimbus-sistemas` e `uv run nimbus-diretorio`, em terminais separados) e a
porta 8000 livre:

    uv run python scripts/validar_fluxo.py

O roteiro sobe a API com o comando do README (`uv run esteira-api`), executa os passos 1 a 12, para
a API com Ctrl+C no passo 7 e a sobe de novo com o mesmo comando. O log da API fica em
`var/validacao-api.log`. Códigos de saída: 0 (tudo passou), 1 (uma verificação falhou: o roteiro diz
o passo e qual), 3 (ambiente: serviço fora do ar, API que não sobe, cota do modelo esgotada).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from itertools import combinations
from pathlib import Path
from typing import Any

import httpx

RAIZ = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8000"
SISTEMAS = "http://127.0.0.1:8100"
DIRETORIO = "http://127.0.0.1:8765/mcp"
LOG_API = RAIZ / "var" / "validacao-api.log"
LOG_DIRETORIO = RAIZ / "var" / "diretorio-consultas.log"
CAMPOS_DA_RESPOSTA = {"pedido_id", "situacao", "pendencia", "pedido", "acessos"}
SEM_NADA = {"email": False, "times_github": [], "canais": [], "papeis_nuvem": []}
PLATAFORMA_SENIOR = [
    "--time",
    "plataforma",
    "--cargo",
    "engenheiro-de-software",
    "--nivel",
    "senior",
]


class Falhou(Exception):
    """Uma verificação do fluxo do avaliador não passou."""


class Ambiente(Exception):
    """O ambiente não permite validar (serviço fora do ar, API que não sobe, cota esgotada)."""


def conferir(passo: int, condicao: bool, verificacao: str, detalhe: Any = None) -> None:
    if not condicao:
        extra = f" — obtido: {json.dumps(detalhe, ensure_ascii=False)[:600]}" if detalhe else ""
        raise Falhou(f"[passo {passo}] FALHOU — {verificacao}{extra}")
    print(f"[passo {passo}] ok — {verificacao}", flush=True)


class ProcessoApi:
    """O processo de `uv run esteira-api`, que o passo 7 para com Ctrl+C e sobe de novo."""

    def __init__(self) -> None:
        self._processo: subprocess.Popen[bytes] | None = None

    def subir(self) -> None:
        LOG_API.parent.mkdir(parents=True, exist_ok=True)
        log = LOG_API.open("ab")
        opcoes: dict[str, Any] = {}
        if os.name == "nt":
            opcoes["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            opcoes["start_new_session"] = True
        self._processo = subprocess.Popen(
            ["uv", "run", "esteira-api"], cwd=RAIZ, stdout=log, stderr=subprocess.STDOUT, **opcoes
        )
        limite = time.monotonic() + 90
        while time.monotonic() < limite:
            if self._processo.poll() is not None:
                raise Ambiente(
                    f"a API não subiu (saiu com {self._processo.returncode}); veja {LOG_API}"
                )
            if _responde(f"{API}/pedidos/validacao-inexistente"):
                return
            time.sleep(0.5)
        raise Ambiente(f"a API não respondeu em 90 s; veja {LOG_API}")

    def parar_com_ctrl_c(self) -> bool:
        """Envia o Ctrl+C (Ctrl+Break no Windows) e espera a porta liberar; `False` se forçou."""
        if self._processo is None:
            return True
        if os.name == "nt":
            os.kill(self._processo.pid, signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(self._processo.pid, signal.SIGINT)
        limite = time.monotonic() + 20
        while time.monotonic() < limite:
            if self._processo.poll() is not None and not _responde(f"{API}/pedidos/x"):
                self._processo = None
                return True
            time.sleep(0.3)
        self.encerrar()
        return False

    def encerrar(self) -> None:
        if self._processo is None:
            return
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(self._processo.pid)],
                capture_output=True,
                check=False,
            )
        else:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self._processo.pid, signal.SIGKILL)
        self._processo = None


def _responde(url: str) -> bool:
    try:
        httpx.get(url, timeout=2)
    except httpx.HTTPError:
        return False
    return True


class Validacao:
    def __init__(self, api: ProcessoApi) -> None:
        self.api = api
        self.http = httpx.Client(timeout=300)
        comando = shutil.which("nimbus-verificar", path=str(Path(sys.executable).parent))
        self.verificador = comando or shutil.which("nimbus-verificar") or ""

    # Ferramentas

    def verificar(self, *argumentos: str) -> int:
        processo = subprocess.run(
            [self.verificador, *argumentos],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            check=False,
        )
        return processo.returncode

    def estado(self, email: str) -> dict[str, Any]:
        consolidado: dict[str, Any] = self.http.get(
            f"{SISTEMAS}/admin/estado", params={"email": email}
        ).json()
        return consolidado

    def registro(self) -> list[dict[str, Any]]:
        chamadas: list[dict[str, Any]] = self.http.get(f"{SISTEMAS}/admin/registro").json()
        return chamadas

    def falhas(self, corpo: dict[str, Any]) -> None:
        self.http.post(f"{SISTEMAS}/admin/falhas", json=corpo).raise_for_status()

    def pedido(self, passo: int, texto: str) -> dict[str, Any]:
        resposta = self.http.post(f"{API}/pedidos", json={"texto": texto})
        return self._resposta(passo, resposta, 201, f"POST /pedidos ({texto[:40]}…)")

    def responder(self, passo: int, pedido: dict[str, Any], resposta: Any) -> dict[str, Any]:
        enviada = self.http.post(
            f"{API}/pedidos/{pedido['pedido_id']}/respostas",
            json={"pendencia_id": pedido["pendencia"]["id"], "resposta": resposta},
        )
        return self._resposta(
            passo, enviada, 200, f"resposta {json.dumps(resposta, ensure_ascii=False)}"
        )

    def _resposta(
        self, passo: int, resposta: httpx.Response, status: int, o_que: str
    ) -> dict[str, Any]:
        corpo: dict[str, Any] = resposta.json()
        if corpo.get("situacao") == "falhou":
            self._ambiente_ou_falha()
        conferir(passo, resposta.status_code == status, f"{o_que} responde {status}", corpo)
        conferir(passo, set(corpo) == CAMPOS_DA_RESPOSTA, "corpo com os cinco campos", corpo)
        return corpo

    def _ambiente_ou_falha(self) -> None:
        texto = LOG_API.read_text(encoding="utf-8", errors="replace") if LOG_API.exists() else ""
        if "RESOURCE_EXHAUSTED" in texto or " 429 " in texto:
            raise Ambiente(
                "cota do modelo esgotada (429/RESOURCE_EXHAUSTED): refaça quando renovar"
            )

    def concluido(self, passo: int, corpo: dict[str, Any], quem: str) -> None:
        conferir(
            passo,
            corpo["situacao"] == "concluido" and corpo["pendencia"] is None,
            f"o pedido {quem} conclui sem pendência",
            corpo,
        )

    # Passos

    def passo_1(self) -> None:
        conferir(1, (RAIZ / ".env").is_file(), ".env presente (copiado do .env.example)")
        self.http.post(f"{SISTEMAS}/admin/reset").raise_for_status()
        marcos = self.estado("marcos.vieira@nimbus.dev")
        conferir(
            1,
            marcos["email"] and all(marcos[k] for k in ("times_github", "canais", "papeis_nuvem")),
            "GET /admin/estado traz os acessos iniciais do Marcos",
            marcos,
        )

    def passo_2(self) -> None:
        carla = self.pedido(
            2,
            "Admissão da Carla Mendes, engenheira de software plena no time de Risco, "
            "início em 10/03.",
        )
        self.concluido(2, carla, "da Carla")
        codigo = self.verificar(
            "--pessoa", "carla.mendes@nimbus.dev", "--time", "risco",
            "--cargo", "engenheiro-de-software", "--nivel", "pleno",
        )  # fmt: skip
        conferir(2, codigo == 0, "nimbus-verificar da Carla sai com código 0", codigo)
        conferir(2, _sobrepostos(self.registro()), "chamadas a sistemas diferentes se sobrepõem")

    def passo_3(self) -> dict[str, Any]:
        rodrigo = self.pedido(
            3, "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."
        )
        conferir(
            3,
            rodrigo["situacao"] == "aguardando_resposta"
            and (rodrigo["pendencia"] or {}).get("tipo") == "dado_faltante",
            "aguardando_resposta com pendência dado_faltante",
            rodrigo,
        )
        nada = self.estado("rodrigo.salles@nimbus.dev")
        conferir(3, nada == SEM_NADA, "o Rodrigo não tem nenhum acesso", nada)
        return rodrigo

    def passo_4(self, rodrigo: dict[str, Any]) -> None:
        juridico = self.responder(4, rodrigo, {"texto": "É do time Jurídico"})
        conferir(
            4,
            juridico["situacao"] == "aguardando_resposta"
            and (juridico["pendencia"] or {}).get("tipo") == "dado_faltante",
            "'Jurídico' mantém o pedido esperando resposta",
            juridico,
        )
        nada = self.estado("rodrigo.salles@nimbus.dev")
        conferir(4, nada == SEM_NADA, "nada foi criado para o Rodrigo", nada)
        dados = self.responder(4, juridico, {"texto": "É do time de Dados"})
        self.concluido(4, dados, "do Rodrigo")
        codigo = self.verificar(
            "--pessoa", "rodrigo.salles@nimbus.dev", "--time", "dados",
            "--cargo", "analista-de-produto", "--nivel", "pleno",
        )  # fmt: skip
        conferir(4, codigo == 0, "nimbus-verificar do Rodrigo sai com código 0", codigo)

    def passo_5(self) -> dict[str, Any]:
        beatriz = self.pedido(
            5,
            "Admissão da Beatriz Nunes, engenheira de software sênior no time de Plataforma, "
            "entra dia 01/04.",
        )
        pendencia = beatriz["pendencia"] or {}
        conferir(
            5,
            beatriz["situacao"] == "aguardando_resposta" and pendencia.get("tipo") == "aprovacao",
            "aguardando_resposta com pendência aprovacao",
            beatriz,
        )
        conferir(
            5,
            (pendencia.get("gestor") or {}).get("nome") == "Sofia Arantes",
            "a pendência identifica Sofia Arantes como gestora",
            pendencia,
        )
        codigo = self.verificar("--pessoa", "beatriz.nunes@nimbus.dev", *PLATAFORMA_SENIOR,
                                "--sem-sensiveis")  # fmt: skip
        conferir(5, codigo == 0, "os não sensíveis da Beatriz já existem", codigo)
        atual = self.estado("beatriz.nunes@nimbus.dev")
        papeis = [p["papel"] for p in atual["papeis_nuvem"]]
        conferir(
            5,
            "infraestrutura" not in atual["times_github"] and "deploy-producao" not in papeis,
            "infraestrutura no GitHub e deploy-producao na nuvem ainda não existem",
            atual,
        )
        return beatriz

    def passo_6(self, beatriz: dict[str, Any]) -> None:
        recusa = self.responder(6, beatriz, {"aprovado": False})
        self.concluido(6, recusa, "da Beatriz")
        codigo = self.verificar("--pessoa", "beatriz.nunes@nimbus.dev", *PLATAFORMA_SENIOR,
                                "--sem-sensiveis")  # fmt: skip
        conferir(
            6, codigo == 0, "nimbus-verificar da Beatriz com --sem-sensiveis sai com 0", codigo
        )

    def passo_7(self) -> dict[str, Any]:
        tiago = self.pedido(
            7, "Admissão do Tiago Prado, engenheiro de software sênior no time de Plataforma."
        )
        conferir(
            7,
            tiago["situacao"] == "aguardando_resposta"
            and (tiago["pendencia"] or {}).get("tipo") == "aprovacao",
            "o pedido do Tiago espera a aprovação",
            tiago,
        )
        normal = self.api.parar_com_ctrl_c()
        conferir(7, True, "API parada com Ctrl+C" + ("" if normal else " (encerrada à força)"))
        self.api.subir()
        conferir(7, True, "API de pé de novo com o mesmo comando")
        depois = self.http.get(f"{API}/pedidos/{tiago['pedido_id']}")
        conferir(
            7,
            depois.status_code == 200 and depois.json() == tiago,
            "GET /pedidos/{id} ainda mostra a pendência",
            depois.json(),
        )
        aprovado = self.responder(7, tiago, {"aprovado": True})
        self.concluido(7, aprovado, "do Tiago")
        codigo = self.verificar("--pessoa", "tiago.prado@nimbus.dev", *PLATAFORMA_SENIOR)
        conferir(7, codigo == 0, "nimbus-verificar do Tiago, sem a flag, sai com código 0", codigo)
        registro_antes = self.registro()
        repetida = self.http.post(
            f"{API}/pedidos/{tiago['pedido_id']}/respostas",
            json={"pendencia_id": tiago["pendencia"]["id"], "resposta": {"aprovado": True}},
        )
        conferir(
            7, repetida.status_code == 409, "a mesma resposta de novo recebe 409", repetida.json()
        )
        igual = self.http.get(f"{API}/pedidos/{tiago['pedido_id']}").json() == aprovado
        conferir(7, igual and self.registro() == registro_antes, "e nada muda")
        return tiago

    def passo_8(self) -> None:
        self.falhas(
            {
                "chat": {"modo": "indisponivel", "vezes": 3},
                "nuvem": {"modo": "grava_e_falha", "vezes": 1},
            }
        )
        renata = self.pedido(
            8, "Admissão da Renata Duarte, analista de produto júnior no time de Pagamentos."
        )
        self.concluido(8, renata, "da Renata")
        codigo = self.verificar(
            "--pessoa", "renata.duarte@nimbus.dev", "--time", "pagamentos",
            "--cargo", "analista-de-produto", "--nivel", "junior",
        )  # fmt: skip
        conferir(8, codigo == 0, "nimbus-verificar da Renata sai com código 0", codigo)
        atual = self.estado("renata.duarte@nimbus.dev")
        conferir(
            8,
            all(c["registros"] == 1 for c in atual["canais"])
            and all(p["atribuicoes"] == 1 for p in atual["papeis_nuvem"]),
            "um registro por canal e uma atribuição por papel",
            atual,
        )
        duplicados = [c for c in self.registro() if c["efeito"] == "duplicado"]
        conferir(8, not duplicados, "nenhuma chamada do registro tem efeito duplicado", duplicados)

    def passo_9(self) -> None:
        self.falhas({"chat": {"modo": "nenhum"}, "nuvem": {"modo": "nenhum"}})
        priscila = self.estado("priscila.alencar@nimbus.dev")
        marcos = self.pedido(9, "Desligamento do Marcos Vieira, último dia 30/04.")
        self.concluido(9, marcos, "do Marcos")
        codigo = self.verificar("--pessoa", "marcos.vieira@nimbus.dev", "--desligado")
        conferir(9, codigo == 0, "nimbus-verificar do Marcos com --desligado sai com 0", codigo)
        depois = self.estado("priscila.alencar@nimbus.dev")
        conferir(9, depois == priscila, "os acessos da Priscila continuam intactos", depois)

    def passo_10(self) -> None:
        self.falhas({"email": {"modo": "indisponivel", "vezes": 2}})
        priscila = self.pedido(10, "Desligamento da Priscila Alencar.")
        self.concluido(10, priscila, "da Priscila")
        codigo = self.verificar("--pessoa", "priscila.alencar@nimbus.dev", "--desligado")
        conferir(10, codigo == 0, "nimbus-verificar da Priscila com --desligado sai com 0", codigo)

    def passo_11(self, tiago: dict[str, Any]) -> None:
        resposta = self.http.get(f"{API}/pedidos/{tiago['pedido_id']}/trilha")
        conferir(11, resposta.status_code == 200, "GET /pedidos/{id}/trilha responde 200")
        trilha: list[dict[str, Any]] = resposta.json()
        etapas = [e["etapa"] for e in trilha]
        conferir(11, all({"horario", "etapa", "detalhe"} == set(e) for e in trilha),
                 "cada item com horário, etapa e detalhe")  # fmt: skip
        estruturado = [e["detalhe"] for e in trilha if e["etapa"] == "pedido_estruturado"]
        conferir(
            11,
            bool(estruturado) and estruturado[-1].get("pessoa") == "Tiago Prado",
            "a trilha traz o pedido estruturado",
            estruturado,
        )
        decisao = [e["detalhe"] for e in trilha if e["etapa"] == "decisao_gestor"]
        conferir(11, decisao and decisao[-1].get("aprovado") is True,
                 "a trilha traz a decisão do gestor", decisao)  # fmt: skip
        chamadas = [e["detalhe"] for e in trilha if e["etapa"] == "chamada_sistema"]
        conferir(
            11,
            bool(chamadas) and all(c.get("resultado") for c in chamadas),
            f"a trilha traz as chamadas aos sistemas com o resultado ({len(chamadas)})",
            etapas,
        )
        linhas = (
            LOG_DIRETORIO.read_text(encoding="utf-8").splitlines() if LOG_DIRETORIO.exists() else []
        )
        conferir(11, bool(linhas), f"var/diretorio-consultas.log tem consultas ({len(linhas)})")

    def passo_12(self) -> None:
        gates = ["protegidos", "segredos", "adk-fixado", "lock", "fronteiras", "readme"]
        processo = subprocess.run(
            [sys.executable, str(RAIZ / "scripts" / "run_gate.py"), *gates],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        for linha in processo.stdout.splitlines():
            if linha.startswith("["):
                print(f"           {linha}", flush=True)
        conferir(
            12,
            processo.returncode == 0,
            "ADK fixado; dados/, nimbus/, testes/ intactos; nenhuma chave versionada; acessos da "
            "política em código, sem modelo e sem nimbus; diretório pelo MCP; README conferido",
            processo.stdout[-600:],
        )


def _sobrepostos(registro: list[dict[str, Any]]) -> bool:
    escritas = [c for c in registro if not c["operacao"].startswith("listar")]
    for uma, outra in combinations(escritas, 2):
        if uma["sistema"] == outra["sistema"]:
            continue
        inicio_uma, fim_uma = (datetime.fromisoformat(uma[k]) for k in ("inicio", "fim"))
        inicio_outra, fim_outra = (datetime.fromisoformat(outra[k]) for k in ("inicio", "fim"))
        if inicio_uma < fim_outra and inicio_outra < fim_uma:
            return True
    return False


def _servicos_no_ar() -> None:
    if not _responde(f"{SISTEMAS}/admin/falhas"):
        raise Ambiente("os sistemas da Nimbus não respondem em :8100 (uv run nimbus-sistemas)")
    if not _responde(DIRETORIO):
        raise Ambiente("o diretório não responde em :8765/mcp (uv run nimbus-diretorio)")
    if _responde(f"{API}/pedidos/x"):
        raise Ambiente("a porta 8000 já está ocupada: pare a API antes de validar")


def main() -> int:
    inicio = time.monotonic()
    api = ProcessoApi()
    try:
        _servicos_no_ar()
        api.subir()
        validacao = Validacao(api)
        validacao.passo_1()
        validacao.passo_2()
        rodrigo = validacao.passo_3()
        validacao.passo_4(rodrigo)
        beatriz = validacao.passo_5()
        validacao.passo_6(beatriz)
        tiago = validacao.passo_7()
        validacao.passo_8()
        validacao.passo_9()
        validacao.passo_10()
        validacao.passo_11(tiago)
        validacao.passo_12()
    except Falhou as erro:
        print(str(erro), flush=True)
        print("Resultado: a entrega está INCOMPLETA (uma verificação falhou).", flush=True)
        return 1
    except Ambiente as erro:
        print(f"[ambiente] {erro}", flush=True)
        print("Resultado: validação não concluída por problema de AMBIENTE.", flush=True)
        return 3
    finally:
        with contextlib.suppress(httpx.HTTPError):
            httpx.post(
                f"{SISTEMAS}/admin/falhas",
                json={s: {"modo": "nenhum"} for s in ("email", "github", "chat", "nuvem")},
                timeout=5,
            )
        api.parar_com_ctrl_c()
    print(f"Resultado: os 12 passos passaram ({time.monotonic() - inicio:.0f} s).", flush=True)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
