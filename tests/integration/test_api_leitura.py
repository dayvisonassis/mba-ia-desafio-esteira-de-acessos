"""Testes de integração da leitura do pedido pela API (F02, superfície API-02).

`POST /pedidos` e `POST /pedidos/{pedido_id}/respostas` rodam pelo Runner do ADK, com o servidor
MCP real e o modelo falso do harness no lugar do Gemini. Os pedidos ficam no banco privado do teste,
numa pasta temporária; nada é criado nos sistemas simulados nesta feature, e a fixture `nimbus`
confere isso a partir do estado inicial. Os valores esperados vêm do enunciado e da spec da F02.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from tests.integration.conftest import ModeloFalso

LOG = Path(__file__).resolve().parents[2] / "var" / "diretorio-consultas.log"

TEXTO_CARLA = (
    "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."
)
TEXTO_RODRIGO = "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."
TEXTO_MARCOS = "Desligamento do Marcos Vieira, último dia 30/04."
RESPOSTA_JURIDICO = "É do time Jurídico"
RESPOSTA_DADOS = "É do time de Dados"

RODRIGO_SEM_TIME = {
    "tipo": "admissao",
    "pessoa": "Rodrigo Salles",
    "cargo": "analista-de-produto",
    "nivel": "pleno",
}
LEITURAS = [
    (
        "Carla Mendes",
        {
            "tipo": "admissao",
            "pessoa": "Carla Mendes",
            "time": "risco",
            "cargo": "engenheiro-de-software",
            "nivel": "pleno",
        },
    ),
    ("Rodrigo Salles", RODRIGO_SEM_TIME),
    (RESPOSTA_JURIDICO, {**RODRIGO_SEM_TIME, "time_citado": "Jurídico"}),
    (RESPOSTA_DADOS, {**RODRIGO_SEM_TIME, "time": "dados"}),
    ("Marcos Vieira", {"tipo": "desligamento", "pessoa": "Marcos Vieira"}),
]
PERGUNTA_TIME_RODRIGO = (
    "Qual é o time de Rodrigo Salles? Times do diretório: Pagamentos, Risco, Plataforma, Dados."
)
NADA_NOS_SISTEMAS = {"email": False, "times_github": [], "canais": [], "papeis_nuvem": []}
CRIADOS_CARLA = [
    "email:carla.mendes@nimbus.dev",
    "github:risco",
    "chat:geral",
    "chat:avisos",
    "chat:risco",
    "nuvem:leitura-basica",
    "nuvem:risco-leitura",
    "nuvem:deploy-homolog",
]
CRIADOS_RODRIGO = [
    "email:rodrigo.salles@nimbus.dev",
    "github:dados",
    "chat:geral",
    "chat:avisos",
    "chat:dados",
    "nuvem:leitura-basica",
    "nuvem:dados-leitura",
    "nuvem:deploy-homolog",
]
SEM_PENDENCIA = {"erro": "não existe pendência com esse id nesse pedido"}


def abrir_com_leituras(abrir_api: Callable[..., Any], **ajustes: Any) -> Any:
    return abrir_api(modelo=ModeloFalso(respostas=LEITURAS), **ajustes)


def abrir_pedido(api: Any, texto: str) -> httpx.Response:
    resposta: httpx.Response = api.cliente.post("/pedidos", json={"texto": texto})
    return resposta


def responder(api: Any, pedido_id: str, pendencia_id: str, texto: str) -> httpx.Response:
    resposta: httpx.Response = api.cliente.post(
        f"/pedidos/{pedido_id}/respostas",
        json={"pendencia_id": pendencia_id, "resposta": {"texto": texto}},
    )
    return resposta


def estado_nos_sistemas(nimbus: httpx.Client, email: str) -> Any:
    resposta = nimbus.get("/admin/estado", params={"email": email})
    assert resposta.status_code == 200
    return resposta.json()


def linhas_do_log() -> list[str]:
    return LOG.read_text(encoding="utf-8").splitlines() if LOG.exists() else []


def test_abrir_pedido_completo_responde_201_com_o_pedido_conferido(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir_com_leituras(abrir_api)

    resposta = abrir_pedido(api, TEXTO_CARLA)

    corpo = resposta.json()
    assert (resposta.status_code, corpo) == (
        201,
        {
            "pedido_id": corpo["pedido_id"],
            "situacao": "concluido",
            "pendencia": None,
            "pedido": {
                "tipo": "admissao",
                "pessoa": "Carla Mendes",
                "time": "risco",
                "cargo": "engenheiro-de-software",
                "nivel": "pleno",
            },
            "acessos": {"criados": CRIADOS_CARLA, "revogados": []},
        },
    )
    assert api.cliente.get(f"/pedidos/{corpo['pedido_id']}").json() == corpo


def test_abrir_pedido_sem_time_responde_201_com_pendencia_dado_faltante(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir_com_leituras(abrir_api)

    resposta = abrir_pedido(api, TEXTO_RODRIGO)

    corpo = resposta.json()
    assert (resposta.status_code, corpo) == (
        201,
        {
            "pedido_id": corpo["pedido_id"],
            "situacao": "aguardando_resposta",
            "pendencia": {
                "id": corpo["pendencia"]["id"],
                "tipo": "dado_faltante",
                "mensagem": PERGUNTA_TIME_RODRIGO,
            },
            "pedido": {**RODRIGO_SEM_TIME, "time": None},
            "acessos": {"criados": [], "revogados": []},
        },
    )
    assert corpo["pendencia"]["id"]
    assert estado_nos_sistemas(nimbus, "rodrigo.salles@nimbus.dev") == NADA_NOS_SISTEMAS


def test_responder_com_time_inexistente_abre_nova_pendencia_sem_criar_nada(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir_com_leituras(abrir_api)
    aberto = abrir_pedido(api, TEXTO_RODRIGO).json()

    resposta = responder(api, aberto["pedido_id"], aberto["pendencia"]["id"], RESPOSTA_JURIDICO)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]["tipo"]) == (
        200,
        "aguardando_resposta",
        "dado_faltante",
    )
    assert corpo["pendencia"]["id"] != aberto["pendencia"]["id"]
    assert corpo["pendencia"]["mensagem"].startswith("O time Jurídico não existe no diretório")
    assert corpo["acessos"] == {"criados": [], "revogados": []}
    assert estado_nos_sistemas(nimbus, "rodrigo.salles@nimbus.dev") == NADA_NOS_SISTEMAS


def test_responder_com_time_valido_conclui_o_pedido_com_o_time_dados(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir_com_leituras(abrir_api)
    aberto = abrir_pedido(api, TEXTO_RODRIGO).json()
    juridico = responder(api, aberto["pedido_id"], aberto["pendencia"]["id"], RESPOSTA_JURIDICO)

    resposta = responder(
        api, aberto["pedido_id"], juridico.json()["pendencia"]["id"], RESPOSTA_DADOS
    )

    assert (resposta.status_code, resposta.json()) == (
        200,
        {
            "pedido_id": aberto["pedido_id"],
            "situacao": "concluido",
            "pendencia": None,
            "pedido": {**RODRIGO_SEM_TIME, "time": "dados"},
            "acessos": {"criados": CRIADOS_RODRIGO, "revogados": []},
        },
    )
    assert api.cliente.get(f"/pedidos/{aberto['pedido_id']}").json() == resposta.json()


def test_responder_com_pendencia_de_outro_id_responde_409_e_nada_muda(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir_com_leituras(abrir_api)
    aberto = abrir_pedido(api, TEXTO_RODRIGO).json()

    resposta = responder(api, aberto["pedido_id"], "id-que-nao-e-o-da-pendencia", RESPOSTA_DADOS)

    assert (resposta.status_code, resposta.json()) == (409, SEM_PENDENCIA)
    assert api.cliente.get(f"/pedidos/{aberto['pedido_id']}").json() == aberto


def test_responder_pedido_sem_pendencia_responde_409(abrir_api: Callable[..., Any]) -> None:
    api = abrir_com_leituras(abrir_api)
    concluido = abrir_pedido(api, TEXTO_CARLA).json()

    resposta = responder(api, concluido["pedido_id"], "qualquer-id", RESPOSTA_DADOS)

    assert (resposta.status_code, resposta.json()) == (409, SEM_PENDENCIA)
    assert api.cliente.get(f"/pedidos/{concluido['pedido_id']}").json() == concluido


def test_responder_pendencia_ja_respondida_responde_409(abrir_api: Callable[..., Any]) -> None:
    api = abrir_com_leituras(abrir_api)
    aberto = abrir_pedido(api, TEXTO_RODRIGO).json()
    respondido = responder(api, aberto["pedido_id"], aberto["pendencia"]["id"], RESPOSTA_DADOS)

    resposta = responder(api, aberto["pedido_id"], aberto["pendencia"]["id"], RESPOSTA_DADOS)

    assert (respondido.status_code, resposta.status_code, resposta.json()) == (
        200,
        409,
        SEM_PENDENCIA,
    )


def test_responder_com_texto_vazio_responde_422_e_a_pendencia_continua(
    abrir_api: Callable[..., Any],
) -> None:
    api = abrir_com_leituras(abrir_api)
    aberto = abrir_pedido(api, TEXTO_RODRIGO).json()

    resposta = responder(api, aberto["pedido_id"], aberto["pendencia"]["id"], "   ")

    corpo = resposta.json()
    assert (resposta.status_code, corpo["erro"]) == (422, "requisição inválida")
    assert isinstance(corpo["detalhes"], list) and corpo["detalhes"]
    assert api.cliente.get(f"/pedidos/{aberto['pedido_id']}").json() == aberto


def test_responder_pedido_inexistente_responde_404(abrir_api: Callable[..., Any]) -> None:
    api = abrir_com_leituras(abrir_api)

    resposta = responder(api, "pedido-que-nao-existe", "qualquer-id", RESPOSTA_DADOS)

    assert (resposta.status_code, resposta.json()) == (404, {"erro": "pedido não encontrado"})


def test_abrir_pedido_sem_texto_responde_422(abrir_api: Callable[..., Any]) -> None:
    api = abrir_com_leituras(abrir_api)

    vazio = api.cliente.post("/pedidos", json={"texto": ""})
    ausente = api.cliente.post("/pedidos", json={})

    assert (vazio.status_code, vazio.json()["erro"]) == (422, "requisição inválida")
    assert (ausente.status_code, ausente.json()["erro"]) == (422, "requisição inválida")


def test_diretorio_fora_do_ar_leva_o_pedido_a_falhou_sem_criar_nada(
    abrir_api: Callable[..., Any], nimbus: httpx.Client
) -> None:
    api = abrir_com_leituras(abrir_api, url_diretorio="http://127.0.0.1:9/mcp")

    resposta = abrir_pedido(api, TEXTO_CARLA)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]) == (201, "falhou", None)
    assert corpo["acessos"] == {"criados": [], "revogados": []}
    assert estado_nos_sistemas(nimbus, "carla.mendes@nimbus.dev") == NADA_NOS_SISTEMAS


def test_falha_do_modelo_leva_o_pedido_a_falhou(abrir_api: Callable[..., Any]) -> None:
    api = abrir_api(modelo=ModeloFalso(respostas=[]))

    resposta = abrir_pedido(api, TEXTO_CARLA)

    corpo = resposta.json()
    assert (resposta.status_code, corpo["situacao"], corpo["pendencia"]) == (201, "falhou", None)
    assert api.cliente.get(f"/pedidos/{corpo['pedido_id']}").json()["situacao"] == "falhou"


def test_pendencia_sobrevive_ao_reinicio_e_a_resposta_conclui_o_pedido(
    abrir_api: Callable[..., Any],
) -> None:
    primeira = abrir_com_leituras(abrir_api)
    aberto = abrir_pedido(primeira, TEXTO_RODRIGO).json()
    primeira.fechar()

    segunda = abrir_com_leituras(abrir_api)
    depois = segunda.cliente.get(f"/pedidos/{aberto['pedido_id']}")
    resposta = responder(segunda, aberto["pedido_id"], aberto["pendencia"]["id"], RESPOSTA_DADOS)

    assert (depois.status_code, depois.json()) == (200, aberto)
    assert (resposta.status_code, resposta.json()["situacao"], resposta.json()["pedido"]) == (
        200,
        "concluido",
        {**RODRIGO_SEM_TIME, "time": "dados"},
    )


def test_abrir_desligamento_confere_a_pessoa_no_diretorio(abrir_api: Callable[..., Any]) -> None:
    api = abrir_com_leituras(abrir_api)
    antes = len(linhas_do_log())

    resposta = abrir_pedido(api, TEXTO_MARCOS)

    assert (resposta.status_code, resposta.json()["situacao"], resposta.json()["pedido"]) == (
        201,
        "concluido",
        {
            "tipo": "desligamento",
            "pessoa": "Marcos Vieira",
            "time": None,
            "cargo": None,
            "nivel": None,
        },
    )
    novas = linhas_do_log()[antes:]
    assert any(
        'consultar_colaborador {"nome_ou_email": "Marcos Vieira"}' in linha for linha in novas
    )


def test_leitura_registra_consultas_no_log_do_diretorio(abrir_api: Callable[..., Any]) -> None:
    api = abrir_com_leituras(abrir_api)
    antes = len(linhas_do_log())

    resposta = abrir_pedido(api, TEXTO_CARLA)

    novas = linhas_do_log()[antes:]
    assert resposta.status_code == 201
    assert any("listar_times" in linha for linha in novas)
    assert any('consultar_time {"nome_ou_id": "risco"}' in linha for linha in novas)
