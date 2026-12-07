"""Contrato da API da esteira: o objeto de cinco campos que as três rotas de pedido devolvem.

`PedidoResposta` é o JSON do contrato (`pedido_id`, `situacao`, `pendencia`, `pedido`,
`acessos`). `RegistroPedido` é a forma guardada no banco, com o texto original e os horários.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StrictBool, StringConstraints

Situacao = Literal["aguardando_resposta", "concluido", "falhou"]
TipoPedido = Literal["admissao", "desligamento"]


class PedidoEstruturado(BaseModel):
    """O pedido como a esteira o entendeu. Chave desconhecida ou que não se aplica vem `null`."""

    tipo: TipoPedido | None = None
    pessoa: str | None = None
    time: str | None = None
    cargo: str | None = None
    nivel: str | None = None


class Gestor(BaseModel):
    """O gestor de um time, como o diretório o descreve."""

    id: str
    nome: str
    email: str


class PendenciaDadoFaltante(BaseModel):
    """Pergunta ao RH sobre um dado que falta ou não existe no diretório."""

    id: str
    tipo: Literal["dado_faltante"] = "dado_faltante"
    mensagem: str


class PendenciaAprovacao(BaseModel):
    """Pedido de decisão ao gestor sobre os acessos sensíveis."""

    id: str
    tipo: Literal["aprovacao"] = "aprovacao"
    mensagem: str
    gestor: Gestor
    acessos: list[str]


Pendencia = Annotated[PendenciaDadoFaltante | PendenciaAprovacao, Field(discriminator="tipo")]


class Acessos(BaseModel):
    """Acessos criados e revogados pelo pedido, como `"<sistema>:<recurso>"`."""

    criados: list[str] = Field(default_factory=list)
    revogados: list[str] = Field(default_factory=list)


class PedidoResposta(BaseModel):
    """O objeto que as três rotas de pedido devolvem (abrir, responder e consultar)."""

    pedido_id: str
    situacao: Situacao
    pendencia: Pendencia | None
    pedido: PedidoEstruturado
    acessos: Acessos


class RegistroPedido(BaseModel):
    """Um pedido como fica guardado no banco."""

    id: str
    criado_em: str
    atualizado_em: str
    texto: str
    situacao: Situacao
    pedido: PedidoEstruturado = Field(default_factory=PedidoEstruturado)
    pendencia: Pendencia | None = None
    criados: list[str] = Field(default_factory=list)
    revogados: list[str] = Field(default_factory=list)

    def para_resposta(self) -> PedidoResposta:
        """Monta o objeto de cinco campos do contrato da API."""
        return PedidoResposta(
            pedido_id=self.id,
            situacao=self.situacao,
            pendencia=self.pendencia,
            pedido=self.pedido,
            acessos=Acessos(criados=list(self.criados), revogados=list(self.revogados)),
        )


TextoNaoVazio = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class NovoPedido(BaseModel):
    """Corpo de `POST /pedidos`."""

    texto: TextoNaoVazio


class RespostaPendencia(BaseModel):
    """Corpo de `POST /pedidos/{pedido_id}/respostas`."""

    pendencia_id: str
    resposta: dict[str, Any]


class RespostaDadoFaltante(BaseModel):
    """A `resposta` a uma pendência `dado_faltante`."""

    texto: TextoNaoVazio


class RespostaAprovacao(BaseModel):
    """A `resposta` a uma pendência `aprovacao`: `{"aprovado": true}` ou `{"aprovado": false}`."""

    aprovado: StrictBool


Etapa = Literal[
    "pedido_recebido",
    "diretorio_consultado",
    "pedido_estruturado",
    "pergunta_rh",
    "resposta_rh",
    "acessos_calculados",
    "aprovacao_solicitada",
    "decisao_gestor",
    "chamada_sistema",
    "pedido_concluido",
    "pedido_falhou",
]
ETAPAS: tuple[str, ...] = Etapa.__args__  # type: ignore[attr-defined]


class EntradaTrilha(BaseModel):
    """Um item da trilha de auditoria, como `GET /pedidos/{pedido_id}/trilha` devolve."""

    horario: str
    etapa: Etapa
    detalhe: dict[str, Any]
