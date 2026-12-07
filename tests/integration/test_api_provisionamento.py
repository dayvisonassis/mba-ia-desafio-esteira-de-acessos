"""Testes de integração da admissão pela API (F04, superfície API-04).

O fluxo inteiro roda em processo: `abrir_api` com o modelo falso do harness, o servidor MCP real e
os sistemas reais da Nimbus (escrita de ~800 ms). A fixture `nimbus` (de que `abrir_api` depende)
reseta os sistemas antes e depois do teste; as falhas de cada cenário são ligadas por
`POST /admin/falhas`.
Os valores esperados vêm do enunciado (passos 2, 4 e 8) e de `dados/politica.json`.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from datetime import datetime
from itertools import combinations
from typing import Any

import httpx
from google.genai import errors

from esteira.sistemas import ClienteSistemas
from tests.integration.conftest import URL_SISTEMAS, ModeloFalso
from tests.integration.test_api_leitura import (
    CRIADOS_CARLA,
    CRIADOS_RODRIGO,
    LEITURAS,
    RESPOSTA_DADOS,
    TEXTO_CARLA,
    TEXTO_RODRIGO,
    abrir_pedido,
    responder,
)

TEXTO_RENATA = "Admissão da Renata Duarte, analista de produto júnior no time de Pagamentos."
TEXTO_BEATRIZ = (
    "Admissão da Beatriz Nunes, engenheira de software sênior no time de Plataforma, "
    "entra dia 01/04."
)
LEITURAS_F04 = [
    *LEITURAS,
    (
        "Renata Duarte",
        {
            "tipo": "admissao",
            "pessoa": "Renata Duarte",
            "time": "pagamentos",
            "cargo": "analista-de-produto",
            "nivel": "junior",
        },
    ),
    (
        "Beatriz Nunes",
        {
            "tipo": "admissao",
            "pessoa": "Beatriz Nunes",
            "time": "plataforma",
            "cargo": "engenheiro-de-software",
            "nivel": "senior",
        },
    ),
]
FALHAS_DO_PASSO_8 = {
    "chat": {"modo": "indisponivel", "vezes": 3},
    "nuvem": {"modo": "grava_e_falha", "vezes": 1},
}
Verificador = Callable[..., subprocess.CompletedProcess[str]]


def abrir(abrir_api: Callable[..., Any], **ajustes: Any) -> Any:
    return abrir_api(modelo=ModeloFalso(respostas=LEITURAS_F04), **ajustes)


def registro(nimbus: httpx.Client) -> list[dict[str, Any]]:
    resposta = nimbus.get("/admin/registro")
    assert resposta.status_code == 200
    chamadas: list[dict[str, Any]] = resposta.json()
    return chamadas


def estado(nimbus: httpx.Client, email: str) -> dict[str, Any]:
    resposta = nimbus.get("/admin/estado", params={"email": email})
    assert resposta.status_code == 200
    consolidado: dict[str, Any] = resposta.json()
    return consolidado


def trilha(api: Any, pedido_id: str) -> list[dict[str, Any]]:
    resposta = api.cliente.get(f"/pedidos/{pedido_id}/trilha")
    assert resposta.status_code == 200
    entradas: list[dict[str, Any]] = resposta.json()
    return entradas


def verificar(verificador: Verificador, email: str, *argumentos: str) -> int:
    processo = verificador("--pessoa", email, *argumentos)
    return processo.returncode


def test_admissao_da_carla_conclui_com_os_oito_acessos_e_o_verificador_aprova(
    abrir_api: Callable[..., Any], verificador: Verificador
) -> None:
    api = abrir(abrir_api)

    resposta = abrir_pedido(api, TEXTO_CARLA)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]) == (201, "concluido", None)
    assert corpo["acessos"] == {"criados": CRIADOS_CARLA, "revogados": []}
    codigo = verificar(
        verificador, "carla.mendes@nimbus.dev", "--time", "risco",
        "--cargo", "engenheiro-de-software", "--nivel", "pleno",
    )  # fmt: skip
    assert codigo == 0


def test_admissao_atende_os_quatro_sistemas_em_paralelo(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)

    assert abrir_pedido(api, TEXTO_CARLA).status_code == 201

    escritas = [c for c in registro(nimbus) if not c["operacao"].startswith("listar")]
    primeiras: dict[str, dict[str, Any]] = {}
    for chamada in sorted(escritas, key=lambda c: c["seq"]):
        primeiras.setdefault(chamada["sistema"], chamada)
    assert sorted(primeiras) == ["chat", "email", "github", "nuvem"]
    for uma, outra in combinations(primeiras.values(), 2):
        inicio_uma, fim_uma = (datetime.fromisoformat(uma[k]) for k in ("inicio", "fim"))
        inicio_outra, fim_outra = (datetime.fromisoformat(outra[k]) for k in ("inicio", "fim"))
        assert inicio_uma < fim_outra and inicio_outra < fim_uma, (uma, outra)


def test_rodrigo_conclui_depois_de_dados_e_o_verificador_aprova(
    abrir_api: Callable[..., Any], nimbus: httpx.Client, verificador: Verificador
) -> None:
    api = abrir(abrir_api)
    aberto = abrir_pedido(api, TEXTO_RODRIGO).json()
    nada_antes = estado(nimbus, "rodrigo.salles@nimbus.dev")

    resposta = responder(api, aberto["pedido_id"], aberto["pendencia"]["id"], RESPOSTA_DADOS)

    assert nada_antes == {"email": False, "times_github": [], "canais": [], "papeis_nuvem": []}
    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["acessos"]["criados"]) == (
        200,
        "concluido",
        CRIADOS_RODRIGO,
    )
    codigo = verificar(
        verificador, "rodrigo.salles@nimbus.dev", "--time", "dados",
        "--cargo", "analista-de-produto", "--nivel", "pleno",
    )  # fmt: skip
    assert codigo == 0


def test_renata_com_as_falhas_do_passo_8_conclui_sem_duplicar_nada(
    abrir_api: Callable[..., Any], nimbus: httpx.Client, verificador: Verificador
) -> None:
    assert nimbus.post("/admin/falhas", json=FALHAS_DO_PASSO_8).status_code == 200
    api = abrir(abrir_api)

    resposta = abrir_pedido(api, TEXTO_RENATA)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]) == (201, "concluido", None)
    codigo = verificar(
        verificador, "renata.duarte@nimbus.dev", "--time", "pagamentos",
        "--cargo", "analista-de-produto", "--nivel", "junior",
    )  # fmt: skip
    assert codigo == 0
    assert estado(nimbus, "renata.duarte@nimbus.dev") == {
        "email": True,
        "times_github": ["pagamentos"],
        "canais": [
            {"canal": "avisos", "registros": 1},
            {"canal": "geral", "registros": 1},
            {"canal": "pagamentos", "registros": 1},
        ],
        "papeis_nuvem": [
            {"papel": "leitura-basica", "atribuicoes": 1},
            {"papel": "pagamentos-leitura", "atribuicoes": 1},
        ],
    }
    chamadas = registro(nimbus)
    assert [c for c in chamadas if c["efeito"] == "duplicado"] == []
    assert [c["status"] for c in chamadas if c["sistema"] == "chat" and c["status"] == 503] == [
        503,
        503,
        503,
    ]
    assert [(c["status"], c["efeito"]) for c in chamadas if c["status"] == 504] == [(504, "criado")]


def test_sistema_indisponivel_alem_do_limite_leva_a_falhou_com_os_criados_parciais(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    falhas = {"github": {"modo": "indisponivel", "vezes": 10}}
    assert nimbus.post("/admin/falhas", json=falhas).status_code == 200
    sistemas = ClienteSistemas(URL_SISTEMAS, tentativas=3, espera_inicial=0.01, espera_maxima=0.02)
    api = abrir(abrir_api, sistemas=sistemas)

    resposta = abrir_pedido(api, TEXTO_CARLA)

    corpo = resposta.json()
    parciais = [rotulo for rotulo in CRIADOS_CARLA if rotulo != "github:risco"]
    assert (resposta.status_code, corpo["situacao"], corpo["acessos"]["criados"]) == (
        201,
        "falhou",
        parciais,
    )
    assert api.cliente.get(f"/pedidos/{corpo['pedido_id']}").json() == corpo
    entradas = trilha(api, corpo["pedido_id"])
    tentativas_github = [
        (e["detalhe"]["tentativa"], e["detalhe"]["status"], e["detalhe"]["resultado"])
        for e in entradas
        if e["etapa"] == "chamada_sistema" and e["detalhe"]["sistema"] == "github"
    ]
    assert tentativas_github == [(1, 503, "falha"), (2, 503, "falha"), (3, 503, "falha")]
    assert entradas[-1] == {
        "horario": entradas[-1]["horario"],
        "etapa": "pedido_falhou",
        "detalhe": {
            "erro": "FalhaDeSistema",
            "mensagem": "github:risco: sem sucesso depois de 3 tentativas",
        },
    }
    assert [e["etapa"] for e in entradas].count("pedido_falhou") == 1


def test_cada_chamada_aos_sistemas_aparece_na_trilha_com_o_resultado(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)
    pedido_id = abrir_pedido(api, TEXTO_CARLA).json()["pedido_id"]

    entradas = trilha(api, pedido_id)

    chamadas = [e["detalhe"] for e in entradas if e["etapa"] == "chamada_sistema"]
    assert len(chamadas) == len(registro(nimbus)) == 14
    assert sorted({c["acesso"] for c in chamadas}) == sorted(CRIADOS_CARLA)
    assert sorted((c["sistema"], c["operacao"], c["resultado"]) for c in chamadas) == sorted(
        [("email", "criar_conta", "criado"), ("github", "adicionar_membro", "criado")]
        + [("chat", "listar_membros", "consultado"), ("chat", "adicionar_membro", "criado")] * 3
        + [("nuvem", "listar_atribuicoes", "consultado"), ("nuvem", "atribuir_papel", "criado")] * 3
    )
    assert all(
        set(c) == {
            "sistema", "operacao", "metodo", "alvo", "acesso", "tentativa", "status",
            "resultado", "duracao_ms",
        }
        for c in chamadas
    )  # fmt: skip
    calculados = [e["detalhe"] for e in entradas if e["etapa"] == "acessos_calculados"]
    assert calculados == [
        {"email": "carla.mendes@nimbus.dev", "comuns": CRIADOS_CARLA, "sensiveis": []}
    ]


def test_beatriz_ganha_os_comuns_e_nenhum_sensivel_sem_o_gestor(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)

    resposta = abrir_pedido(api, TEXTO_BEATRIZ)

    assert resposta.status_code == 201
    consolidado = estado(nimbus, "beatriz.nunes@nimbus.dev")
    assert consolidado["email"] is True
    assert consolidado["times_github"] == ["plataforma"]
    assert [p["papel"] for p in consolidado["papeis_nuvem"]] == [
        "deploy-homolog",
        "infra-leitura",
        "leitura-basica",
    ]
    calculados = [
        e["detalhe"]["sensiveis"]
        for e in trilha(api, resposta.json()["pedido_id"])
        if e["etapa"] == "acessos_calculados"
    ]
    assert calculados == [["github:infraestrutura", "nuvem:deploy-producao"]]


def test_erro_5xx_do_gemini_e_repetido_e_a_admissao_da_carla_conclui(
    abrir_api: Callable[..., Any],
) -> None:
    modelo = ModeloFalso(
        respostas=LEITURAS_F04,
        erros=[errors.ServerError(503, {"error": {"message": "overloaded"}})],
    )
    api = abrir_api(modelo=modelo)

    resposta = abrir_pedido(api, TEXTO_CARLA)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"]) == (201, "concluido")
    assert (len(modelo.chamadas), modelo.erros) == (2, [])


def test_erro_429_do_gemini_nao_e_repetido_e_o_pedido_falha(
    abrir_api: Callable[..., Any],
) -> None:
    modelo = ModeloFalso(
        respostas=LEITURAS_F04,
        erros=[errors.ClientError(429, {"error": {"message": "RESOURCE_EXHAUSTED"}})],
    )
    api = abrir_api(modelo=modelo)

    resposta = abrir_pedido(api, TEXTO_CARLA)

    assert (resposta.json()["situacao"], len(modelo.chamadas)) == ("falhou", 1)
