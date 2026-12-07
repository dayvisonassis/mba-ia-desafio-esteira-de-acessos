"""Testes de integração da aprovação do gestor pela API (F05, superfície API-05).

O fluxo inteiro em processo: `abrir_api` com o modelo falso, o servidor MCP real e os sistemas reais
da Nimbus. A fixture `nimbus` (de que `abrir_api` depende) reseta os sistemas antes e depois do
teste. O reinício da API é simulado fechando a aplicação e abrindo outra sobre a mesma pasta de
dados. Os valores esperados vêm do enunciado (passos 5, 6, 7 e 11) e de `dados/politica.json`.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from esteira.sistemas import ClienteSistemas
from tests.integration.conftest import URL_SISTEMAS, ModeloFalso
from tests.integration.test_api_leitura import CRIADOS_CARLA, TEXTO_CARLA, abrir_pedido
from tests.integration.test_api_provisionamento import LEITURAS_F04, TEXTO_BEATRIZ

TEXTO_TIAGO = "Admissão do Tiago Prado, engenheiro de software sênior no time de Plataforma."
LEITURAS_F05 = [
    *LEITURAS_F04,
    (
        "Tiago Prado",
        {
            "tipo": "admissao",
            "pessoa": "Tiago Prado",
            "time": "plataforma",
            "cargo": "engenheiro-de-software",
            "nivel": "senior",
        },
    ),
]
SOFIA = {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"}
SENSIVEIS = ["github:infraestrutura", "nuvem:deploy-producao"]
Verificador = Callable[..., subprocess.CompletedProcess[str]]


def comuns(email: str) -> list[str]:
    return [
        f"email:{email}",
        "github:plataforma",
        "chat:geral",
        "chat:avisos",
        "chat:plataforma",
        "nuvem:leitura-basica",
        "nuvem:infra-leitura",
        "nuvem:deploy-homolog",
    ]


def abrir(abrir_api: Callable[..., Any], **ajustes: Any) -> Any:
    return abrir_api(modelo=ModeloFalso(respostas=LEITURAS_F05), **ajustes)


def decidir(api: Any, pedido: dict[str, Any], resposta: Any) -> httpx.Response:
    retorno: httpx.Response = api.cliente.post(
        f"/pedidos/{pedido['pedido_id']}/respostas",
        json={"pendencia_id": pedido["pendencia"]["id"], "resposta": resposta},
    )
    return retorno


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


def verificar(verificador: Verificador, email: str, *extras: str) -> int:
    processo = verificador(
        "--pessoa", email, "--time", "plataforma", "--cargo", "engenheiro-de-software",
        "--nivel", "senior", *extras,
    )  # fmt: skip
    return processo.returncode


def test_admissao_da_beatriz_espera_a_gestora_com_os_comuns_ja_criados(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)

    resposta = abrir_pedido(api, TEXTO_BEATRIZ)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"]) == (201, "aguardando_resposta")
    assert corpo["pendencia"] == {
        "id": corpo["pendencia"]["id"],
        "tipo": "aprovacao",
        "mensagem": (
            "Sofia Arantes, aprova os acessos sensíveis de Beatriz Nunes: "
            "github:infraestrutura, nuvem:deploy-producao?"
        ),
        "gestor": SOFIA,
        "acessos": SENSIVEIS,
    }
    assert corpo["acessos"] == {"criados": comuns("beatriz.nunes@nimbus.dev"), "revogados": []}
    consolidado = estado(nimbus, "beatriz.nunes@nimbus.dev")
    assert consolidado["times_github"] == ["plataforma"]
    assert "infraestrutura" not in consolidado["times_github"]
    papeis = [p["papel"] for p in consolidado["papeis_nuvem"]]
    assert (papeis, "deploy-producao" in papeis) == (
        ["deploy-homolog", "infra-leitura", "leitura-basica"],
        False,
    )


def test_recusa_conclui_sem_os_sensiveis_e_o_verificador_aprova(
    abrir_api: Callable[..., Any], verificador: Verificador
) -> None:
    api = abrir(abrir_api)
    aberto = abrir_pedido(api, TEXTO_BEATRIZ).json()

    resposta = decidir(api, aberto, {"aprovado": False})

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]) == (200, "concluido", None)
    assert corpo["acessos"]["criados"] == comuns("beatriz.nunes@nimbus.dev")
    assert verificar(verificador, "beatriz.nunes@nimbus.dev", "--sem-sensiveis") == 0
    decisoes = [
        (e["etapa"], e["detalhe"])
        for e in trilha(api, aberto["pedido_id"])
        if e["etapa"] in ("aprovacao_solicitada", "decisao_gestor")
    ]
    assert decisoes == [
        (
            "aprovacao_solicitada",
            {
                "pendencia_id": aberto["pendencia"]["id"],
                "mensagem": aberto["pendencia"]["mensagem"],
                "gestor": SOFIA,
                "acessos": SENSIVEIS,
            },
        ),
        ("decisao_gestor", {"pendencia_id": aberto["pendencia"]["id"], "aprovado": False}),
    ]


def test_pendencia_do_tiago_sobrevive_ao_reinicio_e_a_aprovacao_cria_os_sensiveis(
    abrir_api: Callable[..., Any], verificador: Verificador
) -> None:
    primeira = abrir(abrir_api)
    aberto = abrir_pedido(primeira, TEXTO_TIAGO).json()
    primeira.fechar()

    segunda = abrir(abrir_api)
    depois_do_reinicio = segunda.cliente.get(f"/pedidos/{aberto['pedido_id']}")
    resposta = decidir(segunda, aberto, {"aprovado": True})

    assert (aberto["situacao"], aberto["pendencia"]["tipo"]) == ("aguardando_resposta", "aprovacao")
    assert (depois_do_reinicio.status_code, depois_do_reinicio.json()) == (200, aberto)
    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]) == (200, "concluido", None)
    assert corpo["acessos"]["criados"] == [*comuns("tiago.prado@nimbus.dev"), *SENSIVEIS]
    assert verificar(verificador, "tiago.prado@nimbus.dev") == 0


def test_resposta_repetida_recebe_409_e_nada_muda(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)
    aberto = abrir_pedido(api, TEXTO_TIAGO).json()
    concluido = decidir(api, aberto, {"aprovado": True}).json()
    registro_antes = nimbus.get("/admin/registro").json()

    repetida = decidir(api, aberto, {"aprovado": True})

    assert (repetida.status_code, repetida.json()) == (
        409,
        {"erro": "não existe pendência com esse id nesse pedido"},
    )
    assert api.cliente.get(f"/pedidos/{aberto['pedido_id']}").json() == concluido
    assert nimbus.get("/admin/registro").json() == registro_antes


def test_trilha_do_tiago_traz_a_decisao_do_gestor_e_as_chamadas_dos_sensiveis(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir(abrir_api)
    aberto = abrir_pedido(api, TEXTO_TIAGO).json()
    decidir(api, aberto, {"aprovado": True})

    entradas = trilha(api, aberto["pedido_id"])

    etapas = [e["etapa"] for e in entradas if e["etapa"] != "chamada_sistema"]
    assert etapas == [
        "pedido_recebido",
        "diretorio_consultado",
        "diretorio_consultado",
        "pedido_estruturado",
        "acessos_calculados",
        "aprovacao_solicitada",
        "decisao_gestor",
        "pedido_concluido",
    ]
    decisao = next(e["detalhe"] for e in entradas if e["etapa"] == "decisao_gestor")
    assert decisao == {"pendencia_id": aberto["pendencia"]["id"], "aprovado": True}
    posicao = [e["etapa"] for e in entradas].index("decisao_gestor")
    sensiveis = [
        (e["detalhe"]["acesso"], e["detalhe"]["operacao"], e["detalhe"]["resultado"])
        for e in entradas[posicao:]
        if e["etapa"] == "chamada_sistema"
    ]
    assert sorted(sensiveis) == [
        ("github:infraestrutura", "adicionar_membro", "criado"),
        ("nuvem:deploy-producao", "atribuir_papel", "criado"),
        ("nuvem:deploy-producao", "listar_atribuicoes", "consultado"),
    ]


def test_resposta_de_aprovacao_sem_booleano_recebe_422_e_a_pendencia_continua(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir(abrir_api)
    aberto = abrir_pedido(api, TEXTO_BEATRIZ).json()

    texto = decidir(api, aberto, {"aprovado": "sim"})
    vazia = decidir(api, aberto, {})
    outro_formato = decidir(api, aberto, {"texto": "aprovado"})

    assert [r.status_code for r in (texto, vazia, outro_formato)] == [422, 422, 422]
    assert texto.json()["erro"] == "requisição inválida"
    assert api.cliente.get(f"/pedidos/{aberto['pedido_id']}").json() == aberto


def test_perfil_sem_sensivel_nao_gera_pendencia(abrir_api: Callable[..., Any]) -> None:
    api = abrir(abrir_api)

    corpo = abrir_pedido(api, TEXTO_CARLA).json()

    assert (corpo["situacao"], corpo["pendencia"], corpo["acessos"]["criados"]) == (
        "concluido",
        None,
        CRIADOS_CARLA,
    )
    etapas = [e["etapa"] for e in trilha(api, corpo["pedido_id"])]
    assert "aprovacao_solicitada" not in etapas


def test_sensivel_aprovado_que_falha_alem_do_limite_leva_a_falhou(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    sistemas = ClienteSistemas(URL_SISTEMAS, tentativas=3, espera_inicial=0.01, espera_maxima=0.02)
    api = abrir(abrir_api, sistemas=sistemas)
    aberto = abrir_pedido(api, TEXTO_TIAGO).json()
    falhas = {"github": {"modo": "indisponivel", "vezes": 10}}
    assert nimbus.post("/admin/falhas", json=falhas).status_code == 200

    resposta = decidir(api, aberto, {"aprovado": True})

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"]) == (200, "falhou")
    assert corpo["acessos"]["criados"] == [
        *comuns("tiago.prado@nimbus.dev"),
        "nuvem:deploy-producao",
    ]
    ultima = trilha(api, aberto["pedido_id"])[-1]
    assert (ultima["etapa"], ultima["detalhe"]) == (
        "pedido_falhou",
        {
            "erro": "FalhaDeSistema",
            "mensagem": "github:infraestrutura: sem sucesso depois de 3 tentativas",
        },
    )


def test_duas_respostas_simultaneas_a_mesma_pendencia_dao_200_e_409_sem_duplicar(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir(abrir_api)
    aberto = abrir_pedido(api, TEXTO_TIAGO).json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        respostas = list(pool.map(lambda _: decidir(api, aberto, {"aprovado": True}), range(2)))

    assert sorted(r.status_code for r in respostas) == [200, 409]
    chamadas = nimbus.get("/admin/registro").json()
    assert [c for c in chamadas if c["efeito"] == "duplicado"] == []
    final = api.cliente.get(f"/pedidos/{aberto['pedido_id']}").json()
    assert (final["situacao"], final["acessos"]["criados"]) == (
        "concluido",
        [*comuns("tiago.prado@nimbus.dev"), *SENSIVEIS],
    )
