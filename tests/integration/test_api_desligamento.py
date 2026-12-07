"""Testes de integração do desligamento pela API (F06, superfície API-06).

O fluxo inteiro em processo: `abrir_api` com o modelo falso, o servidor MCP real e os sistemas reais
da Nimbus, no estado inicial (Marcos e Priscila com os acessos que a Nimbus lhes dá). A fixture
`nimbus` (de que `abrir_api` depende) reseta os sistemas antes e depois do teste. Os valores
esperados vêm do enunciado (passos 9 e 10), do estado inicial da Nimbus e de `dados/politica.json`.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from typing import Any

import httpx

from esteira.sistemas import ClienteSistemas
from tests.integration.conftest import URL_SISTEMAS, ModeloFalso
from tests.integration.test_api_leitura import LEITURAS, TEXTO_MARCOS, abrir_pedido

MARCOS = "marcos.vieira@nimbus.dev"
PRISCILA = "priscila.alencar@nimbus.dev"
TEXTO_PRISCILA = "Desligamento da Priscila Alencar."
TEXTO_FULANO = "Desligamento do Fulano de Tal."
LEITURAS_F06 = [
    *LEITURAS,
    ("Priscila Alencar", {"tipo": "desligamento", "pessoa": "Priscila Alencar"}),
    ("Fulano de Tal", {"tipo": "desligamento", "pessoa": "Fulano de Tal"}),
]
REVOGADOS_MARCOS = [
    f"email:{MARCOS}",
    "github:pagamentos",
    "chat:geral",
    "chat:avisos",
    "chat:pagamentos",
    "nuvem:leitura-basica",
    "nuvem:pagamentos-leitura",
    "nuvem:deploy-homolog",
    "nuvem:deploy-producao",
]
SEM_NADA = {"email": False, "times_github": [], "canais": [], "papeis_nuvem": []}
Verificador = Callable[..., subprocess.CompletedProcess[str]]


def abrir(abrir_api: Callable[..., Any], **ajustes: Any) -> Any:
    return abrir_api(modelo=ModeloFalso(respostas=LEITURAS_F06), **ajustes)


def estado(nimbus: httpx.Client, email: str) -> dict[str, Any]:
    resposta = nimbus.get("/admin/estado", params={"email": email})
    assert resposta.status_code == 200
    consolidado: dict[str, Any] = resposta.json()
    return consolidado


def registro(nimbus: httpx.Client) -> list[dict[str, Any]]:
    resposta = nimbus.get("/admin/registro")
    assert resposta.status_code == 200
    chamadas: list[dict[str, Any]] = resposta.json()
    return chamadas


def escritas(nimbus: httpx.Client) -> list[dict[str, Any]]:
    return [c for c in registro(nimbus) if not c["operacao"].startswith("listar")]


def trilha(api: Any, pedido_id: str) -> list[dict[str, Any]]:
    resposta = api.cliente.get(f"/pedidos/{pedido_id}/trilha")
    assert resposta.status_code == 200
    entradas: list[dict[str, Any]] = resposta.json()
    return entradas


def test_desligamento_do_marcos_revoga_tudo_e_o_verificador_aprova(
    abrir_api: Callable[..., Any], nimbus: httpx.Client, verificador: Verificador
) -> None:
    api = abrir(abrir_api)

    resposta = abrir_pedido(api, TEXTO_MARCOS)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]) == (201, "concluido", None)
    assert corpo["acessos"] == {"criados": [], "revogados": REVOGADOS_MARCOS}
    assert estado(nimbus, MARCOS) == SEM_NADA
    assert verificador("--pessoa", MARCOS, "--desligado").returncode == 0


def test_desligamento_do_marcos_nao_toca_a_priscila_nem_ninguem(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    priscila_antes = estado(nimbus, PRISCILA)
    ids_do_marcos = {
        a["id"] for a in nimbus.get("/nuvem/papeis", params={"email": MARCOS}).json()["atribuicoes"]
    }
    api = abrir(abrir_api)

    assert abrir_pedido(api, TEXTO_MARCOS).status_code == 201

    assert estado(nimbus, PRISCILA) == priscila_antes
    for chamada in escritas(nimbus):
        if chamada["operacao"] == "remover_atribuicao":
            assert chamada["alvo"] in ids_do_marcos, chamada
        else:
            assert chamada["alvo"].endswith(MARCOS), chamada


def test_desligamento_da_priscila_com_o_email_indisponivel_duas_vezes_conclui(
    abrir_api: Callable[..., Any], nimbus: httpx.Client, verificador: Verificador
) -> None:
    falhas = {"email": {"modo": "indisponivel", "vezes": 2}}
    assert nimbus.post("/admin/falhas", json=falhas).status_code == 200
    api = abrir(abrir_api)

    resposta = abrir_pedido(api, TEXTO_PRISCILA)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"]) == (201, "concluido")
    assert corpo["acessos"]["revogados"][0] == f"email:{PRISCILA}"
    assert verificador("--pessoa", PRISCILA, "--desligado").returncode == 0
    contas = [(c["status"], c["efeito"]) for c in registro(nimbus) if c["sistema"] == "email"]
    assert contas == [(503, "nenhum"), (503, "nenhum"), (204, "removido")]


def test_desligamento_registra_cada_chamada_na_trilha(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)
    pedido_id = abrir_pedido(api, TEXTO_MARCOS).json()["pedido_id"]

    entradas = trilha(api, pedido_id)

    calculados = [e["detalhe"] for e in entradas if e["etapa"] == "acessos_calculados"]
    assert calculados == [
        {
            "email": MARCOS,
            "revogar_em": {
                "github": ["pagamentos", "risco", "plataforma", "infraestrutura", "dados"],
                "chat": ["geral", "avisos", "pagamentos", "risco", "plataforma", "dados"],
            },
        }
    ]
    chamadas = [e["detalhe"] for e in entradas if e["etapa"] == "chamada_sistema"]
    assert len(chamadas) == len(registro(nimbus))
    removidos = sorted({c["acesso"] for c in chamadas if c["resultado"] == "removido"})
    assert removidos == sorted(REVOGADOS_MARCOS)
    assert {c["resultado"] for c in chamadas} == {"removido", "consultado"}
    assert entradas[-1]["etapa"] == "pedido_concluido"


def test_desligamento_com_sistema_fora_do_ar_alem_do_limite_falha_com_os_parciais(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    falhas = {"chat": {"modo": "indisponivel", "vezes": 50}}
    assert nimbus.post("/admin/falhas", json=falhas).status_code == 200
    sistemas = ClienteSistemas(
        URL_SISTEMAS, tentativas_revogacao=3, espera_inicial=0.01, espera_maxima=0.02
    )
    api = abrir(abrir_api, sistemas=sistemas)

    resposta = abrir_pedido(api, TEXTO_MARCOS)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"]) == (201, "falhou")
    assert corpo["acessos"]["revogados"] == [
        rotulo for rotulo in REVOGADOS_MARCOS if not rotulo.startswith("chat:")
    ]
    ultima = trilha(api, corpo["pedido_id"])[-1]
    assert (ultima["etapa"], ultima["detalhe"]) == (
        "pedido_falhou",
        {
            "erro": "FalhaDeSistema",
            "mensagem": "; ".join(
                f"chat:{canal}: sem sucesso depois de 3 tentativas"
                for canal in ("geral", "avisos", "pagamentos")
            ),
        },
    )


def test_desligamento_de_quem_nao_esta_no_diretorio_pergunta_e_nao_remove_nada(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)

    resposta = abrir_pedido(api, TEXTO_FULANO)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]["tipo"]) == (
        201,
        "aguardando_resposta",
        "dado_faltante",
    )
    assert corpo["acessos"] == {"criados": [], "revogados": []}
    assert escritas(nimbus) == []
