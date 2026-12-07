"""Workflow da esteira (Google ADK 2.x).

Grafo:

    START → receber → consultar_diretorio → leitor_pedido → conferir_pedido
    conferir_pedido --faltando--> perguntar_rh → leitor_pedido   (até o pedido ficar completo)
    conferir_pedido --completo--> calcular_acessos
    calcular_acessos --admissao--> (provisionar_email, provisionar_github, provisionar_chat,
                                    provisionar_nuvem, aprovar_sensiveis) → juncao_sistemas
                                    → concluir
    calcular_acessos --desligamento--> (revogar_email, revogar_github, revogar_chat, revogar_nuvem)
                                       → juncao_revogacao → concluir

Política e provisionamento (F04): `calcular_acessos` aplica a política em código
(`esteira/politica.py`); os quatro ramos `provisionar_*` rodam em paralelo, cada um garantindo os
acessos comuns do seu sistema pelo `ClienteSistemas`, e o `JoinNode` espera os quatro. Um ramo que
não consegue garantir um acesso devolve o que criou e o motivo, sem derrubar os irmãos; `concluir`
junta os criados e marca o pedido como concluído ou falho.

Desligamento (F06): `calcular_acessos` lê na política onde procurar a pessoa (os times e canais
de todos os blocos) e abre quatro ramos de revogação em paralelo, unidos por outro `JoinNode`. Cada
ramo remove os acessos da pessoa no seu sistema, só pelo e-mail dela, insistindo enquanto o sistema
estiver fora do ar.

Aprovação do gestor (F05): `aprovar_sensiveis` é um quinto ramo da mesma tupla. Sem acessos
sensíveis, devolve na hora; com eles, pausa com `RequestInput` (só esse ramo pausa: os comuns são
criados durante a espera) e, retomado com a decisão do gestor, cria os sensíveis em paralelo ou
conclui sem eles. O id da pausa vem da saída de `calcular_acessos`, gravada na sessão, para ser o
mesmo quando o ramo roda de novo na retomada — inclusive depois de um reinício da API.

O agente (`leitor_pedido`) só interpreta o texto. Os nós de código consultam o diretório pelo MCP,
conferem o que o agente leu e decidem o caminho; a pausa para o RH é um `RequestInput`, retomado
quando a API devolve a resposta à mesma sessão.

Trilha (F03): os nós de código registram o que só eles sabem — o catálogo lido e a conferência no
diretório (`diretorio_consultado`), o pedido estruturado já conferido (`pedido_estruturado`) e o fim
(`pedido_concluido` ou `pedido_falhou`), os acessos calculados (`acessos_calculados`) e cada chamada
aos sistemas (`chamada_sistema`). O texto recebido, as perguntas e as respostas entram pelo
`PluginTrilha`. O id da sessão é o id do pedido.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.events.event_actions import EventActions
from google.adk.events.request_input import RequestInput
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode, node
from google.genai import types

from esteira.aprovacao import mensagem_de_aprovacao, payload_de_aprovacao
from esteira.diretorio import Catalogo, ClienteDiretorio
from esteira.leitura import PedidoLido, conferir, criar_leitor
from esteira.modelos import Gestor
from esteira.politica import Acesso, AcessosCalculados, Politica, Sistema, alvos_de_revogacao
from esteira.politica import calcular_acessos as aplicar_politica
from esteira.sistemas import (
    AoChamar,
    ChamadaSistema,
    ClienteSistemas,
    FalhaDeSistema,
    Provisionamento,
    Revogacao,
)
from esteira.trilha import Trilha

NOME_FLUXO = "esteira"
RAMOS_DOS_SISTEMAS = (
    "provisionar_email",
    "provisionar_github",
    "provisionar_chat",
    "provisionar_nuvem",
    "aprovar_sensiveis",
)
RAMOS_DE_REVOGACAO = ("revogar_email", "revogar_github", "revogar_chat", "revogar_nuvem")
PassoDeRevogacao = Callable[[AoChamar], Awaitable[list[Revogacao]]]


def texto_da_mensagem(entrada: Any) -> str:
    """O texto de uma mensagem do usuário (o `node_input` do primeiro nó)."""
    if isinstance(entrada, types.Content):
        return "".join(parte.text or "" for parte in entrada.parts or [])
    return str(entrada)


def montar_texto(original: str, conversa: list[dict[str, str]]) -> str:
    """O pedido original seguido das perguntas do sistema e das respostas do RH."""
    linhas = [original]
    for troca in conversa:
        linhas.append(f"Pergunta do sistema: {troca['pergunta']}")
        linhas.append(f"Resposta do RH: {troca['resposta']}")
    return "\n".join(linhas)


def criar_fluxo(
    diretorio: ClienteDiretorio,
    modelo: str | BaseLlm,
    trilha: Trilha,
    politica: Politica,
    sistemas: ClienteSistemas,
) -> Workflow:
    """Monta o workflow sobre o diretório, o modelo, a trilha, a política e os sistemas dados."""

    async def receber(ctx: Context, node_input: Any) -> str:
        texto = texto_da_mensagem(node_input).strip()
        ctx.state["texto_original"] = texto
        ctx.state["conversa"] = []
        return texto

    async def consultar_diretorio(ctx: Context, node_input: str) -> str:
        catalogo = await diretorio.catalogo()
        ctx.state["catalogo"] = catalogo.model_dump(mode="json")
        detalhe = {
            "consulta": "catalogo",
            "times": [time.id for time in catalogo.times],
            "cargos": [cargo.id for cargo in catalogo.cargos],
            "niveis": list(catalogo.niveis),
        }
        trilha.registrar(ctx.session.id, "diretorio_consultado", detalhe)
        return node_input

    async def conferir_pedido(ctx: Context, node_input: PedidoLido) -> AsyncIterator[Event]:
        catalogo = Catalogo.model_validate(ctx.state["catalogo"])
        conferencia = await conferir(node_input, catalogo, diretorio)
        ctx.state["pedido"] = conferencia.pedido.model_dump(mode="json")
        if conferencia.conferido is None:
            lido = node_input.model_dump(mode="json", exclude_none=True)
            faltas = [falta.model_dump(mode="json") for falta in conferencia.faltas]
            trilha.registrar(
                ctx.session.id,
                "diretorio_consultado",
                {"consulta": "conferencia", "lido": lido, "faltas": faltas},
            )
            saida = {"pergunta": conferencia.pergunta, "interrupcao": str(uuid.uuid4())}
            yield Event(output=saida, actions=EventActions(route="faltando"))
            return
        conferido = conferencia.conferido.model_dump(mode="json")
        ctx.state["pedido_conferido"] = conferido
        confirmado = {chave: valor for chave, valor in conferido.items() if valor is not None}
        trilha.registrar(
            ctx.session.id, "diretorio_consultado", {"consulta": "conferencia", **confirmado}
        )
        trilha.registrar(ctx.session.id, "pedido_estruturado", ctx.state["pedido"])
        yield Event(output=conferido, actions=EventActions(route="completo"))

    @node(rerun_on_resume=True)
    async def perguntar_rh(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Any]:
        interrupcao = str(node_input["interrupcao"])
        resposta = ctx.resume_inputs.get(interrupcao)
        if resposta is None:
            yield RequestInput(
                interrupt_id=interrupcao,
                message=node_input["pergunta"],
                payload={"tipo": "dado_faltante"},
                response_schema=None,
            )
            return
        texto = str(resposta.get("texto", "") if isinstance(resposta, dict) else resposta).strip()
        conversa = [
            *ctx.state.get("conversa", []),
            {"pergunta": node_input["pergunta"], "resposta": texto},
        ]
        ctx.state["conversa"] = conversa
        yield montar_texto(ctx.state["texto_original"], conversa)

    async def calcular_acessos(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Event]:
        if node_input.get("tipo") != "admissao":
            alvos = alvos_de_revogacao(politica)
            revogacao = {"email": str(node_input["email"]), **alvos.model_dump()}
            ctx.state["revogacao"] = revogacao
            detalhe = {
                "email": revogacao["email"],
                "revogar_em": {"github": alvos.times_github, "chat": alvos.canais},
            }
            trilha.registrar(ctx.session.id, "acessos_calculados", detalhe)
            yield Event(output=revogacao, actions=EventActions(route="desligamento"))
            return
        calculo = aplicar_politica(
            politica,
            email=str(node_input["email"]),
            time=str(node_input["time"]),
            nivel=str(node_input["nivel"]),
        )
        calculado = calculo.model_dump(mode="json")
        if calculo.sensiveis:
            calculado |= {
                "pessoa": node_input["pessoa"],
                "gestor": node_input["gestor"],
                "aprovacao_id": str(uuid.uuid4()),
            }
        ctx.state["acessos"] = calculado
        trilha.registrar(ctx.session.id, "acessos_calculados", calculo.resumo())
        yield Event(output=calculado, actions=EventActions(route="admissao"))

    async def provisionar(ctx: Context, node_input: Any, sistema: Sistema) -> dict[str, Any]:
        calculo = AcessosCalculados.model_validate(node_input)
        pedido_id = ctx.session.id

        def ao_chamar(chamada: ChamadaSistema) -> None:
            trilha.registrar(pedido_id, "chamada_sistema", chamada.model_dump(mode="json"))

        criados: list[str] = []
        existentes: list[str] = []
        falhas: list[str] = []
        for acesso in calculo.comuns_de(sistema):
            try:
                feito = await sistemas.garantir(acesso, calculo.email, ao_chamar)
            except FalhaDeSistema as erro:
                falhas.append(str(erro))
                continue
            (criados if feito.efeito == "criado" else existentes).append(feito.acesso)
        ctx.state[f"criados_{sistema}"] = criados
        return {
            "sistema": sistema,
            "criados": criados,
            "existentes": existentes,
            "falha": "; ".join(falhas) or None,
        }

    async def provisionar_email(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        return await provisionar(ctx, node_input, "email")

    async def provisionar_github(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        return await provisionar(ctx, node_input, "github")

    async def provisionar_chat(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        return await provisionar(ctx, node_input, "chat")

    async def provisionar_nuvem(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        return await provisionar(ctx, node_input, "nuvem")

    @node(rerun_on_resume=True)
    async def aprovar_sensiveis(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Any]:
        calculo = AcessosCalculados.model_validate(node_input)
        if not calculo.sensiveis:
            yield {"sistema": "sensiveis", "criados": [], "existentes": [], "falha": None}
            return
        pausa = str(node_input["aprovacao_id"])
        resposta = ctx.resume_inputs.get(pausa)
        rotulos = [acesso.rotulo for acesso in calculo.sensiveis]
        if resposta is None:
            gestor = Gestor.model_validate(node_input["gestor"])
            yield RequestInput(
                interrupt_id=pausa,
                message=mensagem_de_aprovacao(gestor, str(node_input["pessoa"]), rotulos),
                payload=payload_de_aprovacao(gestor, rotulos),
                response_schema=None,
            )
            return
        aprovado = isinstance(resposta, dict) and resposta.get("aprovado") is True
        if not aprovado:
            ctx.state["criados_sensiveis"] = []
            yield {"sistema": "sensiveis", "criados": [], "existentes": [], "falha": None}
            return
        pedido_id = ctx.session.id

        def ao_chamar(chamada: ChamadaSistema) -> None:
            trilha.registrar(pedido_id, "chamada_sistema", chamada.model_dump(mode="json"))

        async def garantir(acesso: Acesso) -> Provisionamento | FalhaDeSistema:
            try:
                return await sistemas.garantir(acesso, calculo.email, ao_chamar)
            except FalhaDeSistema as erro:
                return erro

        resultados = await asyncio.gather(*(garantir(acesso) for acesso in calculo.sensiveis))
        feitos = [r for r in resultados if isinstance(r, Provisionamento)]
        falhas = [str(r) for r in resultados if isinstance(r, FalhaDeSistema)]
        criados = [feito.acesso for feito in feitos if feito.efeito == "criado"]
        ctx.state["criados_sensiveis"] = criados
        yield {
            "sistema": "sensiveis",
            "criados": criados,
            "existentes": [feito.acesso for feito in feitos if feito.efeito == "ja_existia"],
            "falha": "; ".join(falhas) or None,
        }

    async def revogar(
        ctx: Context, sistema: Sistema, passos: list[PassoDeRevogacao]
    ) -> dict[str, Any]:
        pedido_id = ctx.session.id

        def ao_chamar(chamada: ChamadaSistema) -> None:
            trilha.registrar(pedido_id, "chamada_sistema", chamada.model_dump(mode="json"))

        revogados: list[str] = []
        falhas: list[str] = []
        for passo in passos:
            try:
                feitas = await passo(ao_chamar)
            except FalhaDeSistema as erro:
                falhas.append(str(erro))
                feitas = erro.parciais
            for feita in feitas:
                if feita.efeito == "removido" and feita.acesso not in revogados:
                    revogados.append(feita.acesso)
        ctx.state[f"revogados_{sistema}"] = revogados
        return {"sistema": sistema, "revogados": revogados, "falha": "; ".join(falhas) or None}

    def uma(operacao: Callable[[AoChamar], Awaitable[Revogacao]]) -> PassoDeRevogacao:
        async def passo(ao_chamar: AoChamar) -> list[Revogacao]:
            return [await operacao(ao_chamar)]

        return passo

    async def revogar_email(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        email = str(node_input["email"])
        return await revogar(ctx, "email", [uma(lambda ao: sistemas.revogar_email(email, ao))])

    def do_time(time_: str, email: str) -> Callable[[AoChamar], Awaitable[Revogacao]]:
        return lambda ao: sistemas.revogar_github(time_, email, ao)

    def do_canal(canal: str, email: str) -> Callable[[AoChamar], Awaitable[Revogacao]]:
        return lambda ao: sistemas.revogar_chat(canal, email, ao)

    async def revogar_github(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        email = str(node_input["email"])
        passos = [uma(do_time(str(time_), email)) for time_ in node_input["times_github"]]
        return await revogar(ctx, "github", passos)

    async def revogar_chat(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        email = str(node_input["email"])
        passos = [uma(do_canal(str(canal), email)) for canal in node_input["canais"]]
        return await revogar(ctx, "chat", passos)

    async def revogar_nuvem(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        email = str(node_input["email"])
        return await revogar(ctx, "nuvem", [lambda ao: sistemas.revogar_nuvem(email, ao)])

    async def concluir(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        pedido_id = ctx.session.id
        revogacoes = [node_input[nome] for nome in RAMOS_DE_REVOGACAO if nome in node_input]
        if revogacoes:
            ctx.state["acessos_revogados"] = [
                rotulo for ramo in revogacoes for rotulo in ramo["revogados"]
            ]
            falhas = [str(ramo["falha"]) for ramo in revogacoes if ramo["falha"]]
            if falhas:
                ctx.state["situacao"] = "falhou"
                detalhe = {"erro": FalhaDeSistema.__name__, "mensagem": "; ".join(falhas)}
                trilha.registrar(pedido_id, "pedido_falhou", detalhe)
                return {"situacao": "falhou"}
        ramos = [node_input[nome] for nome in RAMOS_DOS_SISTEMAS if nome in node_input]
        if ramos:
            calculo = AcessosCalculados.model_validate(ctx.state["acessos"])
            feitos = {rotulo for ramo in ramos for rotulo in ramo["criados"]}
            ctx.state["acessos_criados"] = [
                acesso.rotulo
                for acesso in [*calculo.comuns, *calculo.sensiveis]
                if acesso.rotulo in feitos
            ]
            falhas = [str(ramo["falha"]) for ramo in ramos if ramo["falha"]]
            if falhas:
                ctx.state["situacao"] = "falhou"
                detalhe = {"erro": FalhaDeSistema.__name__, "mensagem": "; ".join(falhas)}
                trilha.registrar(pedido_id, "pedido_falhou", detalhe)
                return {"situacao": "falhou"}
        ctx.state["situacao"] = "concluido"
        trilha.registrar(pedido_id, "pedido_concluido", {"situacao": "concluido"})
        return {"situacao": "concluido"}

    leitor = criar_leitor(modelo)
    ramos = (
        provisionar_email,
        provisionar_github,
        provisionar_chat,
        provisionar_nuvem,
        aprovar_sensiveis,
    )
    juncao = JoinNode(name="juncao_sistemas")
    revogacao = (revogar_email, revogar_github, revogar_chat, revogar_nuvem)
    juncao_revogacao = JoinNode(name="juncao_revogacao")
    return Workflow(
        name=NOME_FLUXO,
        edges=[
            ("START", receber, consultar_diretorio, leitor, conferir_pedido),
            (conferir_pedido, {"faltando": perguntar_rh, "completo": calcular_acessos}),
            (perguntar_rh, leitor),
            (calcular_acessos, {"admissao": ramos, "desligamento": revogacao}),
            (ramos, juncao, concluir),
            (revogacao, juncao_revogacao, concluir),
        ],
    )
