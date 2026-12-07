"""Testes de unidade de esteira/sistemas.py (F04, SIS-01; F06, REV-01).

Os sistemas da Nimbus são a fronteira (HTTP): entram por `httpx.MockTransport`, com um roteiro de
respostas por rota, consumido na ordem. A espera da repetição entra pelo ponto de troca `dormir`,
que só anota quanto esperaria.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from esteira.politica import Acesso
from esteira.sistemas import ChamadaSistema, ClienteSistemas, FalhaDeSistema

EMAIL = "renata.duarte@nimbus.dev"
URL = "http://sistemas.teste"
Resposta = httpx.Response | Exception


class Nimbus:
    """Responde cada rota com o roteiro dado, em ordem; a última resposta se repete."""

    def __init__(self, roteiros: dict[tuple[str, str], list[Resposta]]) -> None:
        self.roteiros = roteiros
        self.pedidos: list[httpx.Request] = []

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(pedido)
        roteiro = self.roteiros[(pedido.method, pedido.url.path)]
        resposta = roteiro.pop(0) if len(roteiro) > 1 else roteiro[0]
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    def feitos(self, metodo: str, caminho: str) -> list[httpx.Request]:
        return [p for p in self.pedidos if (p.method, p.url.path) == (metodo, caminho)]


def r(status: int, corpo: Any = None) -> httpx.Response:
    return httpx.Response(status, json=corpo if corpo is not None else {})


def cliente(nimbus: Nimbus, **ajustes: Any) -> tuple[ClienteSistemas, list[float]]:
    esperas: list[float] = []

    async def dormir(segundos: float) -> None:
        esperas.append(segundos)

    sistemas = ClienteSistemas(
        URL, transporte=httpx.MockTransport(nimbus), dormir=dormir, **ajustes
    )
    return sistemas, esperas


def anotar() -> tuple[list[ChamadaSistema], Callable[[ChamadaSistema], None]]:
    chamadas: list[ChamadaSistema] = []
    return chamadas, chamadas.append


def resumo(chamadas: list[ChamadaSistema]) -> list[tuple[str, int, int | None, str]]:
    return [(c.operacao, c.tentativa, c.status, c.resultado) for c in chamadas]


CHAT_GERAL = ("GET", "/chat/canais/geral/membros")
POST_CHAT_GERAL = ("POST", "/chat/canais/geral/membros")
PAPEIS = ("GET", "/nuvem/papeis")
POST_PAPEIS = ("POST", "/nuvem/papeis")
CONTAS = ("POST", "/email/contas")
GITHUB = ("PUT", f"/github/times/pagamentos/membros/{EMAIL}")
VAZIO_CHAT = r(200, {"canal": "geral", "registros": []})
COM_RENATA_CHAT = r(200, {"canal": "geral", "registros": [{"id": "c1", "email": EMAIL}]})
VAZIO_NUVEM = r(200, {"atribuicoes": []})
COM_PAPEL = r(200, {"atribuicoes": [{"id": "n1", "email": EMAIL, "papel": "leitura-basica"}]})


async def test_garantir_email_201_cria_e_relata_a_chamada() -> None:
    nimbus = Nimbus({CONTAS: [r(201, {"email": EMAIL})]})
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_email(EMAIL, ao_chamar)

    assert (feito.acesso, feito.efeito, esperas) == (f"email:{EMAIL}", "criado", [])
    assert [c.model_dump(exclude={"duracao_ms"}) for c in chamadas] == [
        {
            "sistema": "email",
            "operacao": "criar_conta",
            "metodo": "POST",
            "alvo": EMAIL,
            "acesso": f"email:{EMAIL}",
            "tentativa": 1,
            "status": 201,
            "resultado": "criado",
        }
    ]
    assert chamadas[0].duracao_ms >= 0
    assert nimbus.pedidos[0].read() == b'{"email":"renata.duarte@nimbus.dev"}'


async def test_garantir_email_409_na_primeira_tentativa_ja_existia() -> None:
    sistemas, _ = cliente(Nimbus({CONTAS: [r(409, {"erro": "conta já existe"})]}))
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_email(EMAIL, ao_chamar)

    assert (feito.efeito, resumo(chamadas)) == (
        "ja_existia",
        [("criar_conta", 1, 409, "ja_existia")],
    )


async def test_garantir_email_504_e_depois_409_conta_como_criado_por_este_pedido() -> None:
    nimbus = Nimbus({CONTAS: [r(504, {"erro": "tempo"}), r(409, {"erro": "conta já existe"})]})
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_email(EMAIL, ao_chamar)

    assert (feito.efeito, esperas, resumo(chamadas)) == (
        "criado",
        [0.5],
        [("criar_conta", 1, 504, "falha"), ("criar_conta", 2, 409, "ja_existia")],
    )


async def test_garantir_email_503_e_depois_409_ja_existia() -> None:
    sistemas, _ = cliente(Nimbus({CONTAS: [r(503), r(409)]}))

    feito = await sistemas.garantir_email(EMAIL, lambda _c: None)

    assert feito.efeito == "ja_existia"


async def test_garantir_email_tempo_esgotado_e_tratado_como_resultado_desconhecido() -> None:
    nimbus = Nimbus({CONTAS: [httpx.ReadTimeout("tempo"), r(409)]})
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_email(EMAIL, ao_chamar)

    assert (feito.efeito, esperas, resumo(chamadas)) == (
        "criado",
        [0.5],
        [("criar_conta", 1, None, "falha"), ("criar_conta", 2, 409, "ja_existia")],
    )


async def test_garantir_github_distingue_membro_novo_de_quem_ja_era_membro() -> None:
    novo, _ = cliente(Nimbus({GITHUB: [r(200, {"ja_era_membro": False})]}))
    antigo, _ = cliente(Nimbus({GITHUB: [r(200, {"ja_era_membro": True})]}))
    chamadas, ao_chamar = anotar()

    criado = await novo.garantir_github("pagamentos", EMAIL, ao_chamar)
    existente = await antigo.garantir_github("pagamentos", EMAIL, ao_chamar)

    assert (criado.acesso, criado.efeito, existente.efeito) == (
        "github:pagamentos",
        "criado",
        "ja_existia",
    )
    assert [(c.alvo, c.resultado) for c in chamadas] == [
        (f"pagamentos:{EMAIL}", "criado"),
        (f"pagamentos:{EMAIL}", "ja_existia"),
    ]


async def test_garantir_github_504_e_depois_ja_era_membro_conta_como_criado() -> None:
    nimbus = Nimbus({GITHUB: [r(504), r(200, {"ja_era_membro": True})]})
    sistemas, _ = cliente(nimbus)

    feito = await sistemas.garantir_github("pagamentos", EMAIL, lambda _c: None)

    assert (feito.efeito, len(nimbus.pedidos)) == ("criado", 2)


async def test_garantir_chat_com_a_pessoa_no_canal_nao_escreve() -> None:
    nimbus = Nimbus({CHAT_GERAL: [COM_RENATA_CHAT]})
    sistemas, _ = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_chat("geral", EMAIL, ao_chamar)

    assert (feito.efeito, nimbus.feitos(*POST_CHAT_GERAL)) == ("ja_existia", [])
    assert [(c.operacao, c.alvo, c.status, c.resultado) for c in chamadas] == [
        ("listar_membros", "geral", 200, "consultado")
    ]


async def test_garantir_chat_indisponivel_tres_vezes_le_antes_de_cada_escrita() -> None:
    nimbus = Nimbus({CHAT_GERAL: [VAZIO_CHAT], POST_CHAT_GERAL: [r(503), r(503), r(503), r(201)]})
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_chat("geral", EMAIL, ao_chamar)

    assert (feito.acesso, feito.efeito, esperas) == ("chat:geral", "criado", [0.5, 1.0, 2.0])
    assert [(c.operacao, c.tentativa, c.status) for c in chamadas] == [
        ("listar_membros", 1, 200),
        ("adicionar_membro", 1, 503),
        ("listar_membros", 2, 200),
        ("adicionar_membro", 2, 503),
        ("listar_membros", 3, 200),
        ("adicionar_membro", 3, 503),
        ("listar_membros", 4, 200),
        ("adicionar_membro", 4, 201),
    ]
    chaves = {p.headers["Idempotency-Key"] for p in nimbus.feitos(*POST_CHAT_GERAL)}
    assert chaves == {f"esteira:{EMAIL}:geral"}


async def test_garantir_chat_depois_de_504_ve_o_registro_e_nao_escreve_de_novo() -> None:
    nimbus = Nimbus({CHAT_GERAL: [VAZIO_CHAT, COM_RENATA_CHAT], POST_CHAT_GERAL: [r(504)]})
    sistemas, esperas = cliente(nimbus)

    feito = await sistemas.garantir_chat("geral", EMAIL, lambda _c: None)

    assert (feito.efeito, len(nimbus.feitos(*POST_CHAT_GERAL)), esperas) == ("criado", 1, [0.5])


async def test_garantir_chat_200_pela_chave_de_idempotencia_ja_existia() -> None:
    nimbus = Nimbus({CHAT_GERAL: [VAZIO_CHAT], POST_CHAT_GERAL: [r(200, {"id": "c1"})]})
    sistemas, _ = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_chat("geral", EMAIL, ao_chamar)

    assert (feito.efeito, chamadas[-1].resultado) == ("ja_existia", "ja_existia")


async def test_garantir_nuvem_depois_de_504_ve_a_atribuicao_e_nao_escreve_de_novo() -> None:
    nimbus = Nimbus({PAPEIS: [VAZIO_NUVEM, COM_PAPEL], POST_PAPEIS: [r(504)]})
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_nuvem("leitura-basica", EMAIL, ao_chamar)

    assert (feito.acesso, feito.efeito, esperas) == ("nuvem:leitura-basica", "criado", [0.5])
    assert [(c.operacao, c.alvo, c.status, c.resultado) for c in chamadas] == [
        ("listar_atribuicoes", EMAIL, 200, "consultado"),
        ("atribuir_papel", f"{EMAIL}:leitura-basica", 504, "falha"),
        ("listar_atribuicoes", EMAIL, 200, "consultado"),
    ]
    assert [p.url.params["email"] for p in nimbus.feitos(*PAPEIS)] == [EMAIL, EMAIL]
    assert nimbus.feitos(*POST_PAPEIS)[0].read() == (
        b'{"email":"renata.duarte@nimbus.dev","papel":"leitura-basica"}'
    )


async def test_garantir_nuvem_ignora_o_mesmo_papel_de_outra_pessoa() -> None:
    outra = r(200, {"atribuicoes": [{"email": "x.y@nimbus.dev", "papel": "leitura-basica"}]})
    nimbus = Nimbus({PAPEIS: [outra], POST_PAPEIS: [r(201)]})
    sistemas, _ = cliente(nimbus)

    feito = await sistemas.garantir_nuvem("leitura-basica", EMAIL, lambda _c: None)

    assert (feito.efeito, len(nimbus.feitos(*POST_PAPEIS))) == ("criado", 1)


async def test_resposta_422_e_definitiva_sem_repetir() -> None:
    nimbus = Nimbus({CONTAS: [r(422, {"erro": "requisição inválida"})]})
    sistemas, esperas = cliente(nimbus)

    with pytest.raises(FalhaDeSistema, match="resposta 422") as erro:
        await sistemas.garantir_email(EMAIL, lambda _c: None)

    assert (erro.value.acesso, len(nimbus.pedidos), esperas) == (f"email:{EMAIL}", 1, [])


async def test_limite_de_tentativas_esgotado_lanca_falha_de_sistema() -> None:
    nimbus = Nimbus({GITHUB: [r(503)]})
    sistemas, esperas = cliente(nimbus, tentativas=3)

    with pytest.raises(FalhaDeSistema, match="sem sucesso depois de 3 tentativas"):
        await sistemas.garantir_github("pagamentos", EMAIL, lambda _c: None)

    assert (len(nimbus.pedidos), esperas) == (3, [0.5, 1.0])


async def test_conexao_recusada_e_repetida_ate_o_sistema_voltar() -> None:
    nimbus = Nimbus({PAPEIS: [httpx.ConnectError("recusada"), VAZIO_NUVEM], POST_PAPEIS: [r(201)]})
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.garantir_nuvem("leitura-basica", EMAIL, ao_chamar)

    assert (feito.efeito, esperas) == ("criado", [0.5])
    assert resumo(chamadas)[0] == ("listar_atribuicoes", 1, None, "falha")


def test_espera_dobra_a_partir_de_meio_segundo_ate_quatro() -> None:
    sistemas = ClienteSistemas(URL)

    assert [sistemas.espera(t) for t in range(1, 8)] == [0.5, 1.0, 2.0, 4.0, 4.0, 4.0, 4.0]
    assert (sistemas.tentativas, sistemas.tempo_limite) == (8, 10.0)


async def test_garantir_escolhe_a_operacao_pelo_sistema_do_acesso() -> None:
    nimbus = Nimbus(
        {
            CONTAS: [r(201)],
            GITHUB: [r(200, {"ja_era_membro": False})],
            CHAT_GERAL: [VAZIO_CHAT],
            POST_CHAT_GERAL: [r(201)],
            PAPEIS: [VAZIO_NUVEM],
            POST_PAPEIS: [r(201)],
        }
    )
    sistemas, _ = cliente(nimbus)
    acessos = [
        Acesso(sistema="email", recurso=EMAIL),
        Acesso(sistema="github", recurso="pagamentos"),
        Acesso(sistema="chat", recurso="geral"),
        Acesso(sistema="nuvem", recurso="leitura-basica"),
    ]

    feitos = [await sistemas.garantir(acesso, EMAIL, lambda _c: None) for acesso in acessos]

    assert [(f.acesso, f.efeito) for f in feitos] == [
        (f"email:{EMAIL}", "criado"),
        ("github:pagamentos", "criado"),
        ("chat:geral", "criado"),
        ("nuvem:leitura-basica", "criado"),
    ]


MARCOS = "marcos.vieira@nimbus.dev"
DELETE_CONTA = ("DELETE", f"/email/contas/{MARCOS}")
MEMBROS_PAGAMENTOS = ("GET", "/github/times/pagamentos/membros")
DELETE_PAGAMENTOS = ("DELETE", f"/github/times/pagamentos/membros/{MARCOS}")
DELETE_CHAT_GERAL = ("DELETE", f"/chat/canais/geral/membros/{MARCOS}")


async def test_revogar_email_204_remove_e_404_ja_nao_existia() -> None:
    removido, _ = cliente(Nimbus({DELETE_CONTA: [r(204)]}))
    ausente, _ = cliente(Nimbus({DELETE_CONTA: [r(404, {"erro": "conta não encontrada"})]}))
    chamadas, ao_chamar = anotar()

    um = await removido.revogar_email(MARCOS, ao_chamar)
    outro = await ausente.revogar_email(MARCOS, ao_chamar)

    assert (um.acesso, um.efeito, outro.efeito) == (f"email:{MARCOS}", "removido", "nao_existia")
    assert resumo(chamadas) == [
        ("remover_conta", 1, 204, "removido"),
        ("remover_conta", 1, 404, "nao_encontrado"),
    ]


async def test_revogar_email_indisponivel_duas_vezes_repete_ate_remover() -> None:
    nimbus = Nimbus({DELETE_CONTA: [r(503), r(503), r(204)]})
    sistemas, esperas = cliente(nimbus)

    feito = await sistemas.revogar_email(MARCOS, lambda _c: None)

    assert (feito.efeito, esperas, len(nimbus.pedidos)) == ("removido", [0.5, 1.0], 3)


async def test_revogar_email_504_e_depois_404_conta_como_removido() -> None:
    sistemas, _ = cliente(Nimbus({DELETE_CONTA: [r(504), r(404)]}))

    feito = await sistemas.revogar_email(MARCOS, lambda _c: None)

    assert feito.efeito == "removido"


async def test_revogar_github_de_quem_nao_e_membro_nao_escreve() -> None:
    nimbus = Nimbus({MEMBROS_PAGAMENTOS: [r(200, {"time": "pagamentos", "membros": [EMAIL]})]})
    sistemas, _ = cliente(nimbus)

    feito = await sistemas.revogar_github("pagamentos", MARCOS, lambda _c: None)

    assert (feito.acesso, feito.efeito, nimbus.feitos(*DELETE_PAGAMENTOS)) == (
        "github:pagamentos",
        "nao_existia",
        [],
    )


async def test_revogar_github_de_membro_le_antes_e_remove_so_a_pessoa() -> None:
    membros = r(200, {"time": "pagamentos", "membros": [EMAIL, MARCOS]})
    nimbus = Nimbus({MEMBROS_PAGAMENTOS: [membros], DELETE_PAGAMENTOS: [r(503), r(204)]})
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feito = await sistemas.revogar_github("pagamentos", MARCOS, ao_chamar)

    assert (feito.efeito, esperas) == ("removido", [0.5])
    assert [(c.operacao, c.alvo, c.status, c.resultado) for c in chamadas] == [
        ("listar_membros", "pagamentos", 200, "consultado"),
        ("remover_membro", f"pagamentos:{MARCOS}", 503, "falha"),
        ("listar_membros", "pagamentos", 200, "consultado"),
        ("remover_membro", f"pagamentos:{MARCOS}", 204, "removido"),
    ]


async def test_revogar_chat_depois_de_504_ve_o_canal_sem_a_pessoa_e_para() -> None:
    com = r(200, {"canal": "geral", "registros": [{"id": "c1", "email": MARCOS}]})
    sem = r(200, {"canal": "geral", "registros": [{"id": "c2", "email": EMAIL}]})
    nimbus = Nimbus({CHAT_GERAL: [com, sem], DELETE_CHAT_GERAL: [r(504)]})
    sistemas, _ = cliente(nimbus)

    feito = await sistemas.revogar_chat("geral", MARCOS, lambda _c: None)

    assert (feito.acesso, feito.efeito, len(nimbus.feitos(*DELETE_CHAT_GERAL))) == (
        "chat:geral",
        "removido",
        1,
    )


async def test_revogar_chat_sem_registro_da_pessoa_nao_escreve() -> None:
    nimbus = Nimbus({CHAT_GERAL: [COM_RENATA_CHAT]})
    sistemas, _ = cliente(nimbus)

    feito = await sistemas.revogar_chat("geral", MARCOS, lambda _c: None)

    assert (feito.efeito, nimbus.feitos(*DELETE_CHAT_GERAL)) == ("nao_existia", [])


async def test_revogar_nuvem_remove_cada_atribuicao_da_pessoa_pelo_id() -> None:
    atribuicoes = r(
        200,
        {
            "atribuicoes": [
                {"id": "atr-1", "email": MARCOS, "papel": "leitura-basica"},
                {"id": "atr-2", "email": MARCOS, "papel": "deploy-producao"},
                {"id": "atr-9", "email": EMAIL, "papel": "leitura-basica"},
            ]
        },
    )
    nimbus = Nimbus(
        {
            PAPEIS: [atribuicoes],
            ("DELETE", "/nuvem/papeis/atr-1"): [r(504), r(404)],
            ("DELETE", "/nuvem/papeis/atr-2"): [r(204)],
        }
    )
    sistemas, esperas = cliente(nimbus)
    chamadas, ao_chamar = anotar()

    feitos = await sistemas.revogar_nuvem(MARCOS, ao_chamar)

    assert [(f.acesso, f.efeito) for f in feitos] == [
        ("nuvem:leitura-basica", "removido"),
        ("nuvem:deploy-producao", "removido"),
    ]
    assert [p.url.path for p in nimbus.pedidos if p.method == "DELETE"] == [
        "/nuvem/papeis/atr-1",
        "/nuvem/papeis/atr-1",
        "/nuvem/papeis/atr-2",
    ]
    assert esperas == [0.5]
    assert [(c.operacao, c.alvo, c.resultado) for c in chamadas][-1] == (
        "remover_atribuicao",
        "atr-2",
        "removido",
    )


async def test_revogar_nuvem_tenta_todas_e_leva_as_removidas_na_falha() -> None:
    atribuicoes = r(
        200,
        {
            "atribuicoes": [
                {"id": "atr-1", "email": MARCOS, "papel": "leitura-basica"},
                {"id": "atr-2", "email": MARCOS, "papel": "deploy-producao"},
            ]
        },
    )
    nimbus = Nimbus(
        {
            PAPEIS: [atribuicoes],
            ("DELETE", "/nuvem/papeis/atr-1"): [r(503)],
            ("DELETE", "/nuvem/papeis/atr-2"): [r(204)],
        }
    )
    sistemas, _ = cliente(nimbus, tentativas_revogacao=2)

    with pytest.raises(FalhaDeSistema, match="nuvem:leitura-basica") as falha:
        await sistemas.revogar_nuvem(MARCOS, lambda _c: None)

    assert [(p.acesso, p.efeito) for p in falha.value.parciais] == [
        ("nuvem:deploy-producao", "removido")
    ]
    assert len(nimbus.feitos("DELETE", "/nuvem/papeis/atr-2")) == 1


async def test_revogar_nuvem_de_quem_nao_tem_atribuicao_nao_escreve() -> None:
    nimbus = Nimbus({PAPEIS: [VAZIO_NUVEM]})
    sistemas, _ = cliente(nimbus)

    feitos = await sistemas.revogar_nuvem(MARCOS, lambda _c: None)

    assert (feitos, [p.method for p in nimbus.pedidos]) == ([], ["GET"])


async def test_revogacao_insiste_quinze_vezes_por_padrao() -> None:
    nimbus = Nimbus({DELETE_CONTA: [r(503)]})
    sistemas, esperas = cliente(nimbus)

    with pytest.raises(FalhaDeSistema, match="sem sucesso depois de 15 tentativas"):
        await sistemas.revogar_email(MARCOS, lambda _c: None)

    assert (len(nimbus.pedidos), sum(esperas)) == (15, 0.5 + 1 + 2 + 4 * 11)
