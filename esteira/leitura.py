"""Leitura do pedido do RH: o agente interpreta o texto, o código confere tudo no diretório.

O agente (um `LlmAgent` com `output_schema`) só devolve os campos do pedido, escolhendo entre os ids
que o diretório informou; ele não decide nenhum acesso. A conferência por código consulta o
diretório pelo MCP e devolve o pedido conferido ou as faltas, com a pergunta ao RH.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from google.adk import Agent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import RetryConfig
from pydantic import BaseModel, Field

from esteira.diretorio import Catalogo, ClienteDiretorio, TimeDiretorio
from esteira.modelos import Gestor, PedidoEstruturado, TipoPedido
from esteira.pessoas import derivar_email, tem_sobrenome

Campo = Literal["tipo", "pessoa", "time", "cargo", "nivel"]


class PedidoLido(BaseModel):
    """O que o agente leitor devolve: só os campos do pedido, nunca acessos."""

    tipo: TipoPedido | None = Field(
        default=None, description="admissao ou desligamento; null se o texto não disser."
    )
    pessoa: str | None = Field(
        default=None, description="Nome completo da pessoa, como escrito; null se não houver."
    )
    time: str | None = Field(default=None, description="Id de um time válido, ou null.")
    time_citado: str | None = Field(
        default=None, description="O time como o RH escreveu, mesmo que não exista."
    )
    cargo: str | None = Field(default=None, description="Id de um cargo válido, ou null.")
    cargo_citado: str | None = Field(default=None, description="O cargo como o RH escreveu.")
    nivel: str | None = Field(default=None, description="Id de um nível válido, ou null.")
    nivel_citado: str | None = Field(default=None, description="O nível como o RH escreveu.")


class PedidoConferido(BaseModel):
    """Pedido completo e conferido no diretório."""

    tipo: TipoPedido
    pessoa: str
    email: str
    time: str | None = None
    cargo: str | None = None
    nivel: str | None = None
    gestor: Gestor | None = None

    def estruturado(self) -> PedidoEstruturado:
        return PedidoEstruturado(
            tipo=self.tipo, pessoa=self.pessoa, time=self.time, cargo=self.cargo, nivel=self.nivel
        )


class Falta(BaseModel):
    """Um dado que falta (`citado` nulo) ou que não existe no diretório (`citado` preenchido)."""

    campo: Campo
    citado: str | None = None


class Conferencia(BaseModel):
    """Resultado da conferência: o pedido como está e, se completo, o pedido conferido."""

    pedido: PedidoEstruturado
    conferido: PedidoConferido | None = None
    faltas: list[Falta] = Field(default_factory=list)
    pergunta: str | None = None


def instrucao_para(catalogo: Catalogo) -> str:
    """A instrução do agente, com os ids válidos que o diretório informou."""
    times = "\n".join(f"- {t.id} ({t.nome})" for t in catalogo.times)
    cargos = "\n".join(f"- {c.id} ({c.nome})" for c in catalogo.cargos)
    niveis = ", ".join(catalogo.niveis)
    return f"""Você lê pedidos do RH da Nimbus e extrai os dados do pedido. Você não decide acessos.
O texto pode trazer o pedido original seguido de perguntas do sistema e respostas do RH; as
respostas mais recentes completam ou corrigem o pedido.

Ids válidos, vindos do diretório da empresa:
Times:
{times}
Cargos:
{cargos}
Níveis: {niveis}

Regras:
- tipo: "admissao" ou "desligamento".
- pessoa: o nome completo da pessoa, como escrito.
- time, cargo e nivel: o id válido que corresponde ao texto, ignorando gênero, acentos e
  maiúsculas ("engenheira" corresponde a "engenheiro", "plena" a "pleno", "sênior" a "senior").
- Se o texto não cita o dado, ou cita algo que não corresponde a nenhum id válido, use null no id.
  Nunca invente nem chute um id.
- Nos campos *_citado, copie o termo como o RH escreveu por último (por exemplo
  "Jurídico"), ou null.
- Em desligamento, time, cargo e nivel ficam null."""


async def instrucao_do_leitor(contexto: ReadonlyContext) -> str:
    """Monta a instrução a partir do catálogo que o nó `consultar_diretorio` guardou na sessão."""
    return instrucao_para(Catalogo.model_validate(contexto.state["catalogo"]))


def criar_leitor(modelo: str | BaseLlm) -> Agent:
    """O agente leitor; saída fora do esquema e erro 5xx do Gemini são repetidos (429 não)."""
    return Agent(
        name="leitor_pedido",
        model=modelo,
        instruction=instrucao_do_leitor,
        output_schema=PedidoLido,
        retry_config=RetryConfig(
            max_attempts=3, initial_delay=1.0, exceptions=["ValidationError", "ServerError"]
        ),
    )


def _normalizar(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", texto.strip().casefold())
    return "".join(c for c in sem_acentos if not unicodedata.combining(c))


def _contem_palavra(texto: str, termo: str) -> bool:
    """O `termo` aparece em `texto` como palavra inteira (ambos já normalizados)."""
    return re.search(rf"\b{re.escape(termo)}\b", texto) is not None


def _coerente(citado: str, time: TimeDiretorio) -> bool:
    """O termo citado pelo RH contém, como palavra inteira, o id ou o nome do time."""
    texto = _normalizar(citado)
    return any(_contem_palavra(texto, _normalizar(forma)) for forma in (time.id, time.nome))


async def _conferir_time(lido: PedidoLido, diretorio: ClienteDiretorio) -> TimeDiretorio | Falta:
    """O termo citado pelo RH manda; um id do modelo que não bate com ele é chute."""
    citado = (lido.time_citado or "").strip()
    if citado:
        achado = await diretorio.consultar_time(citado)
        if achado is not None:
            return achado
    if lido.time and lido.time.strip():
        achado = await diretorio.consultar_time(lido.time)
        if achado is not None and (not citado or _coerente(citado, achado)):
            return achado
    return Falta(campo="time", citado=citado or lido.time)


def _conferir_cargo(lido: PedidoLido, catalogo: Catalogo) -> str | Falta:
    for candidato in (lido.cargo, lido.cargo_citado):
        if not candidato:
            continue
        for cargo in catalogo.cargos:
            if _normalizar(candidato) in (_normalizar(cargo.id), _normalizar(cargo.nome)):
                return cargo.id
    return Falta(campo="cargo", citado=lido.cargo_citado or lido.cargo)


ABREVIACOES_DE_NIVEL = {"junior": ["jr"], "pleno": ["pl"], "senior": ["sr"]}


def _formas_do_nivel(nivel: str) -> list[str]:
    """As formas que reconhecem o nível num termo: o id, o feminino e as abreviações."""
    id_ = _normalizar(nivel)
    formas = [id_]
    if id_.endswith("o"):
        formas.append(id_[:-1] + "a")
    return formas + ABREVIACOES_DE_NIVEL.get(id_, [])


def _conferir_nivel(lido: PedidoLido, catalogo: Catalogo) -> str | Falta:
    """O termo citado pelo RH manda; um id do modelo que não bate com ele é chute."""
    if lido.nivel_citado and lido.nivel_citado.strip():
        texto = _normalizar(lido.nivel_citado)
        for nivel in catalogo.niveis:
            if any(_contem_palavra(texto, forma) for forma in _formas_do_nivel(nivel)):
                return nivel
        return Falta(campo="nivel", citado=lido.nivel_citado)
    if lido.nivel:
        for nivel in catalogo.niveis:
            if _normalizar(lido.nivel) == _normalizar(nivel):
                return nivel
    return Falta(campo="nivel", citado=lido.nivel)


async def conferir(
    lido: PedidoLido, catalogo: Catalogo, diretorio: ClienteDiretorio
) -> Conferencia:
    """Confere o pedido lido no diretório e devolve o conferido ou as faltas e a pergunta."""
    pessoa = (lido.pessoa or "").strip() or None
    pedido = PedidoEstruturado(tipo=lido.tipo, pessoa=pessoa)
    faltas: list[Falta] = []

    if lido.tipo is None:
        faltas.append(Falta(campo="tipo"))
        if pessoa is None:
            faltas.append(Falta(campo="pessoa"))
        return _com_pergunta(Conferencia(pedido=pedido, faltas=faltas), catalogo)

    if lido.tipo == "desligamento":
        if pessoa is None:
            faltas.append(Falta(campo="pessoa"))
            return _com_pergunta(Conferencia(pedido=pedido, faltas=faltas), catalogo)
        colaborador = await diretorio.consultar_colaborador(pessoa)
        if colaborador is None:
            faltas.append(Falta(campo="pessoa", citado=pessoa))
            return _com_pergunta(Conferencia(pedido=pedido, faltas=faltas), catalogo)
        conferido = PedidoConferido(
            tipo="desligamento", pessoa=colaborador.nome, email=colaborador.email
        )
        return Conferencia(pedido=conferido.estruturado(), conferido=conferido)

    if pessoa is None:
        faltas.append(Falta(campo="pessoa"))
    elif not tem_sobrenome(pessoa):
        faltas.append(Falta(campo="pessoa", citado=pessoa))
    time = await _conferir_time(lido, diretorio)
    cargo = _conferir_cargo(lido, catalogo)
    nivel = _conferir_nivel(lido, catalogo)
    pedido = PedidoEstruturado(
        tipo="admissao",
        pessoa=pessoa,
        time=time.id if isinstance(time, TimeDiretorio) else None,
        cargo=cargo if isinstance(cargo, str) else None,
        nivel=nivel if isinstance(nivel, str) else None,
    )
    faltas += [item for item in (time, cargo, nivel) if isinstance(item, Falta)]
    if faltas or pessoa is None or not isinstance(time, TimeDiretorio):
        return _com_pergunta(Conferencia(pedido=pedido, faltas=faltas), catalogo)
    conferido = PedidoConferido(
        tipo="admissao",
        pessoa=pessoa,
        email=derivar_email(pessoa),
        time=time.id,
        cargo=pedido.cargo,
        nivel=pedido.nivel,
        gestor=time.gestor,
    )
    return Conferencia(pedido=pedido, conferido=conferido)


def _com_pergunta(conferencia: Conferencia, catalogo: Catalogo) -> Conferencia:
    pergunta = montar_pergunta(conferencia.faltas, conferencia.pedido.pessoa, catalogo)
    return conferencia.model_copy(update={"pergunta": pergunta})


NOMES = {"time": "o time", "cargo": "o cargo", "nivel": "o nível"}
NOMES_INEXISTENTE = {"time": "O time", "cargo": "O cargo", "nivel": "O nível"}


def montar_pergunta(faltas: list[Falta], pessoa: str | None, catalogo: Catalogo) -> str:
    """A pergunta ao RH sobre todos os dados que faltam ou não existem no diretório."""
    campos = {falta.campo: falta for falta in faltas}
    if "tipo" in campos:
        complemento = " e qual é o nome completo da pessoa" if "pessoa" in campos else ""
        return f"O pedido é uma admissão ou um desligamento{complemento}?"
    partes: list[str] = []
    if "pessoa" in campos:
        citado = campos["pessoa"].citado
        if citado is None:
            partes.append("Qual é o nome completo da pessoa?")
        elif pessoa is not None and not tem_sobrenome(citado):
            partes.append(f"Qual é o nome completo de {citado}, com sobrenome?")
        else:
            partes.append(
                f"Não encontrei {citado} no diretório."
                " Qual é o nome completo ou o e-mail da pessoa?"
            )
    faltantes = [c for c in ("time", "cargo", "nivel") if c in campos]
    for campo in faltantes:
        citado = campos[campo].citado
        if citado:
            partes.append(f"{NOMES_INEXISTENTE[campo]} {citado} não existe no diretório.")
    if faltantes:
        lista = [NOMES[c] for c in faltantes]
        itens = lista[0] if len(lista) == 1 else ", ".join(lista[:-1]) + " e " + lista[-1]
        quem = pessoa or "a pessoa"
        partes.append(f"Qual é {itens} de {quem}?")
        opcoes = {
            "time": "Times do diretório: " + ", ".join(t.nome for t in catalogo.times) + ".",
            "cargo": "Cargos do diretório: " + ", ".join(c.nome for c in catalogo.cargos) + ".",
            "nivel": "Níveis do diretório: " + ", ".join(catalogo.niveis) + ".",
        }
        partes += [opcoes[c] for c in faltantes]
    return " ".join(partes)
