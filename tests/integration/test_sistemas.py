"""Testes de integração de esteira/sistemas.py e da política (F04, SIS-02; F06, REV-02).

O cliente fala com os sistemas reais da Nimbus (escrita de ~800 ms). A fixture `nimbus` reseta o
estado antes e depois do teste e desliga as falhas no fim; as falhas de cada cenário são ligadas por
`POST /admin/falhas`. A espera da repetição é reduzida (0,01 s) para a suíte não ficar lenta; o
comportamento conferido é o do registro dos sistemas, não o tempo.
"""

from __future__ import annotations

import asyncio
import subprocess
from collections.abc import Callable
from typing import Any

import httpx

from esteira.politica import (
    CAMINHO_POLITICA,
    alvos_de_revogacao,
    calcular_acessos,
    carregar_politica,
)
from esteira.sistemas import ChamadaSistema, ClienteSistemas, Provisionamento, Revogacao
from tests.integration.conftest import URL_SISTEMAS

RENATA = "renata.duarte@nimbus.dev"
FALHAS_DO_PASSO_8 = {
    "chat": {"modo": "indisponivel", "vezes": 3},
    "nuvem": {"modo": "grava_e_falha", "vezes": 1},
}


def cliente() -> ClienteSistemas:
    return ClienteSistemas(URL_SISTEMAS, espera_inicial=0.01, espera_maxima=0.05)


def registro(nimbus: httpx.Client) -> list[dict[str, Any]]:
    resposta = nimbus.get("/admin/registro")
    assert resposta.status_code == 200
    chamadas: list[dict[str, Any]] = resposta.json()
    return chamadas


def ligar_falhas(nimbus: httpx.Client, falhas: dict[str, Any]) -> None:
    assert nimbus.post("/admin/falhas", json=falhas).status_code == 200


async def provisionar_renata(
    chamadas: list[ChamadaSistema],
) -> list[list[Provisionamento]]:
    calculo = calcular_acessos(carregar_politica(), email=RENATA, time="pagamentos", nivel="junior")
    sistemas = cliente()

    async def ramo(sistema: Any) -> list[Provisionamento]:
        return [
            await sistemas.garantir(acesso, calculo.email, chamadas.append)
            for acesso in calculo.comuns_de(sistema)
        ]

    return list(await asyncio.gather(*(ramo(s) for s in ("email", "github", "chat", "nuvem"))))


def test_carregar_politica_le_o_arquivo_da_raiz_do_projeto() -> None:
    politica = carregar_politica()

    assert CAMINHO_POLITICA.parts[-2:] == ("dados", "politica.json")
    assert sorted(politica.por_time) == ["dados", "pagamentos", "plataforma", "risco"]
    assert politica.sensiveis.times_github == ["infraestrutura"]
    assert politica.sensiveis.papeis_nuvem == ["deploy-producao"]


async def test_cliente_com_as_falhas_do_passo_8_cria_cada_acesso_uma_vez(
    nimbus: httpx.Client,
    verificador: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    ligar_falhas(nimbus, FALHAS_DO_PASSO_8)
    chamadas: list[ChamadaSistema] = []

    ramos = await provisionar_renata(chamadas)

    assert [[(p.acesso, p.efeito) for p in ramo] for ramo in ramos] == [
        [(f"email:{RENATA}", "criado")],
        [("github:pagamentos", "criado")],
        [("chat:geral", "criado"), ("chat:avisos", "criado"), ("chat:pagamentos", "criado")],
        [("nuvem:leitura-basica", "criado"), ("nuvem:pagamentos-leitura", "criado")],
    ]
    efeitos = [c["efeito"] for c in registro(nimbus)]
    assert "duplicado" not in efeitos
    assert nimbus.get("/admin/estado", params={"email": RENATA}).json() == {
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
    verificacao = verificador(
        "--pessoa", RENATA, "--time", "pagamentos", "--cargo", "analista-de-produto",
        "--nivel", "junior",
    )  # fmt: skip
    assert verificacao.returncode == 0, verificacao.stdout


async def test_cliente_relata_as_tres_recusas_do_chat_e_o_504_da_nuvem(
    nimbus: httpx.Client,
) -> None:
    ligar_falhas(nimbus, FALHAS_DO_PASSO_8)
    chamadas: list[ChamadaSistema] = []

    await provisionar_renata(chamadas)

    escritas_chat = [
        (c.status, c.resultado)
        for c in chamadas
        if (c.sistema, c.operacao) == ("chat", "adicionar_membro")
    ]
    escritas_nuvem = [(c.status, c.resultado) for c in chamadas if c.operacao == "atribuir_papel"]
    assert escritas_chat == [(503, "falha")] * 3 + [(201, "criado")] * 3
    assert escritas_nuvem == [(504, "falha"), (201, "criado")]
    registro_nuvem = [
        (c["status"], c["efeito"]) for c in registro(nimbus) if c["operacao"] == "atribuir_papel"
    ]
    assert registro_nuvem == [(504, "criado"), (201, "criado")]


async def test_email_que_grava_e_falha_recebe_409_e_conta_como_criado(
    nimbus: httpx.Client,
) -> None:
    ligar_falhas(nimbus, {"email": {"modo": "grava_e_falha", "vezes": 1}})

    feito = await cliente().garantir_email(RENATA, lambda _c: None)

    contas = [(c["status"], c["efeito"]) for c in registro(nimbus) if c["sistema"] == "email"]
    assert (feito.efeito, contas) == ("criado", [(504, "criado"), (409, "ja_existia")])


async def test_github_indisponivel_duas_vezes_conclui_na_terceira(nimbus: httpx.Client) -> None:
    ligar_falhas(nimbus, {"github": {"modo": "indisponivel", "vezes": 2}})
    chamadas: list[ChamadaSistema] = []

    feito = await cliente().garantir_github("pagamentos", RENATA, chamadas.append)

    assert (feito.efeito, [(c.tentativa, c.status) for c in chamadas]) == (
        "criado",
        [(1, 503), (2, 503), (3, 200)],
    )
    membros = nimbus.get("/github/times/pagamentos/membros").json()["membros"]
    assert RENATA in membros


async def test_chat_de_quem_ja_esta_no_canal_nao_escreve(nimbus: httpx.Client) -> None:
    marcos = "marcos.vieira@nimbus.dev"

    feito = await cliente().garantir_chat("geral", marcos, lambda _c: None)

    escritas = [
        c for c in registro(nimbus) if c["sistema"] == "chat" and c["operacao"] != "listar_membros"
    ]
    assert (feito.efeito, escritas) == ("ja_existia", [])
    consolidado = nimbus.get("/admin/estado", params={"email": marcos}).json()
    assert {"canal": "geral", "registros": 1} in consolidado["canais"]


async def test_nuvem_de_quem_ja_tem_o_papel_nao_escreve(nimbus: httpx.Client) -> None:
    marcos = "marcos.vieira@nimbus.dev"

    feito = await cliente().garantir_nuvem("leitura-basica", marcos, lambda _c: None)

    escritas = [c for c in registro(nimbus) if c["operacao"] == "atribuir_papel"]
    assert (feito.efeito, escritas) == ("ja_existia", [])


MARCOS = "marcos.vieira@nimbus.dev"
PRISCILA = "priscila.alencar@nimbus.dev"


async def revogar_tudo(email: str, chamadas: list[ChamadaSistema]) -> list[Revogacao]:
    alvos = alvos_de_revogacao(carregar_politica())
    sistemas = cliente()

    async def github() -> list[Revogacao]:
        return [
            await sistemas.revogar_github(t, email, chamadas.append) for t in alvos.times_github
        ]

    async def chat() -> list[Revogacao]:
        return [await sistemas.revogar_chat(c, email, chamadas.append) for c in alvos.canais]

    conta, times, canais, papeis = await asyncio.gather(
        sistemas.revogar_email(email, chamadas.append),
        github(),
        chat(),
        sistemas.revogar_nuvem(email, chamadas.append),
    )
    return [conta, *times, *canais, *papeis]


async def test_cliente_revoga_tudo_do_marcos_sem_tocar_a_priscila(
    nimbus: httpx.Client,
    verificador: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    priscila_antes = nimbus.get("/admin/estado", params={"email": PRISCILA}).json()

    revogadas = await revogar_tudo(MARCOS, [])

    assert [(r.acesso, r.efeito) for r in revogadas if r.efeito == "removido"] == [
        (f"email:{MARCOS}", "removido"),
        ("github:pagamentos", "removido"),
        ("chat:geral", "removido"),
        ("chat:avisos", "removido"),
        ("chat:pagamentos", "removido"),
        ("nuvem:leitura-basica", "removido"),
        ("nuvem:pagamentos-leitura", "removido"),
        ("nuvem:deploy-homolog", "removido"),
        ("nuvem:deploy-producao", "removido"),
    ]
    assert nimbus.get("/admin/estado", params={"email": MARCOS}).json() == {
        "email": False,
        "times_github": [],
        "canais": [],
        "papeis_nuvem": [],
    }
    assert nimbus.get("/admin/estado", params={"email": PRISCILA}).json() == priscila_antes
    verificacao = verificador("--pessoa", MARCOS, "--desligado")
    assert verificacao.returncode == 0, verificacao.stdout


async def test_revogacao_com_o_email_indisponivel_duas_vezes_remove_a_conta(
    nimbus: httpx.Client,
) -> None:
    ligar_falhas(nimbus, {"email": {"modo": "indisponivel", "vezes": 2}})

    feito = await cliente().revogar_email(PRISCILA, lambda _c: None)

    contas = [(c["status"], c["efeito"]) for c in registro(nimbus) if c["sistema"] == "email"]
    assert (feito.efeito, contas) == (
        "removido",
        [(503, "nenhum"), (503, "nenhum"), (204, "removido")],
    )


async def test_revogacao_da_nuvem_que_grava_e_falha_conta_o_404_como_removido(
    nimbus: httpx.Client,
) -> None:
    ligar_falhas(nimbus, {"nuvem": {"modo": "grava_e_falha", "vezes": 1}})

    revogadas = await cliente().revogar_nuvem(MARCOS, lambda _c: None)

    remocoes = [
        (c["status"], c["efeito"])
        for c in registro(nimbus)
        if c["operacao"] == "remover_atribuicao"
    ]
    assert [r.efeito for r in revogadas] == ["removido"] * 4
    assert remocoes == [(504, "removido"), (404, "nao_encontrado")] + [(204, "removido")] * 3
    assert nimbus.get("/admin/estado", params={"email": MARCOS}).json()["papeis_nuvem"] == []
