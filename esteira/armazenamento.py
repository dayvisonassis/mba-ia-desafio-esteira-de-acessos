"""Armazenamento persistente dos pedidos e das trilhas, em SQLite (`<pasta de dados>/esteira.db`).

O arquivo sobrevive ao reinício da API: uma nova instância sobre a mesma pasta lê o que a anterior
gravou. O acesso é serializado por uma trava, porque a API atende um pedido por vez e o SQLite é
um arquivo local.

A tabela `trilha` guarda a trilha de auditoria de cada pedido, em ordem de gravação (`seq`). Cada
entrada tem uma chave única no pedido: gravar de novo a mesma chave não cria outra entrada, o que
absorve os eventos que o ADK reapresenta quando retoma um pedido.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from esteira.modelos import ETAPAS, EntradaTrilha, Etapa, RegistroPedido, Situacao

_ETAPAS_SQL = ", ".join(f"'{etapa}'" for etapa in ETAPAS)

ESQUEMA = (
    """
CREATE TABLE IF NOT EXISTS pedidos (
    id TEXT PRIMARY KEY,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    texto TEXT NOT NULL,
    situacao TEXT NOT NULL
        CHECK (situacao IN ('aguardando_resposta', 'concluido', 'falhou')),
    pedido TEXT NOT NULL DEFAULT '{}',
    pendencia TEXT,
    criados TEXT NOT NULL DEFAULT '[]',
    revogados TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS trilha (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id TEXT NOT NULL REFERENCES pedidos(id),
    chave TEXT NOT NULL,
    horario TEXT NOT NULL,
    etapa TEXT NOT NULL CHECK (etapa IN ("""
    + _ETAPAS_SQL
    + """)),
    detalhe TEXT NOT NULL,
    UNIQUE (pedido_id, chave)
);
"""
)


class PedidoInexistente(LookupError):
    """O pedido pedido não existe no armazenamento."""


def agora() -> datetime:
    """Horário local com fuso, o padrão do relógio do armazenamento."""
    return datetime.now().astimezone()


def _horario(momento: datetime) -> str:
    return momento.isoformat(timespec="milliseconds")


class Armazenamento:
    """Pedidos guardados num arquivo SQLite."""

    def __init__(self, caminho_banco: Path, relogio: Callable[[], datetime] = agora) -> None:
        caminho_banco.parent.mkdir(parents=True, exist_ok=True)
        self._relogio = relogio
        self._trava = threading.Lock()
        self._conexao = sqlite3.connect(caminho_banco, check_same_thread=False)
        self._conexao.row_factory = sqlite3.Row
        with self._trava:
            self._conexao.execute("PRAGMA journal_mode=WAL")
            self._conexao.executescript(ESQUEMA)
            self._conexao.commit()

    def criar_pedido(
        self,
        texto: str,
        *,
        situacao: Situacao = "aguardando_resposta",
        pedido_id: str | None = None,
    ) -> RegistroPedido:
        """Grava um pedido novo, sem pendência nem acessos, e o devolve."""
        momento = _horario(self._relogio())
        registro = RegistroPedido(
            id=pedido_id or str(uuid.uuid4()),
            criado_em=momento,
            atualizado_em=momento,
            texto=texto,
            situacao=situacao,
        )
        with self._trava:
            self._conexao.execute(
                "INSERT INTO pedidos (id, criado_em, atualizado_em, texto, situacao, pedido,"
                " pendencia, criados, revogados) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                self._linha(registro),
            )
            self._conexao.commit()
        return registro

    def obter_pedido(self, pedido_id: str) -> RegistroPedido | None:
        """Devolve o pedido, ou `None` quando ele não existe."""
        with self._trava:
            linha = self._conexao.execute(
                "SELECT * FROM pedidos WHERE id = ?", (pedido_id,)
            ).fetchone()
        if linha is None:
            return None
        return RegistroPedido(
            id=linha["id"],
            criado_em=linha["criado_em"],
            atualizado_em=linha["atualizado_em"],
            texto=linha["texto"],
            situacao=linha["situacao"],
            pedido=json.loads(linha["pedido"]),
            pendencia=json.loads(linha["pendencia"]) if linha["pendencia"] else None,
            criados=json.loads(linha["criados"]),
            revogados=json.loads(linha["revogados"]),
        )

    def atualizar_pedido(self, registro: RegistroPedido) -> RegistroPedido:
        """Grava situação, pedido, pendência e acessos de um pedido existente e o devolve.

        `atualizado_em` passa a ser o horário do relógio; o texto e `criado_em` não mudam.
        Lança `PedidoInexistente` quando o pedido não existe.
        """
        atualizado = registro.model_copy(update={"atualizado_em": _horario(self._relogio())})
        _, _, atualizado_em, _, situacao, pedido, pendencia, criados, revogados = self._linha(
            atualizado
        )
        with self._trava:
            cursor = self._conexao.execute(
                "UPDATE pedidos SET atualizado_em = ?, situacao = ?, pedido = ?, pendencia = ?,"
                " criados = ?, revogados = ? WHERE id = ?",
                (atualizado_em, situacao, pedido, pendencia, criados, revogados, registro.id),
            )
            self._conexao.commit()
        if cursor.rowcount == 0:
            raise PedidoInexistente(registro.id)
        return atualizado

    def registrar_etapa(
        self, pedido_id: str, etapa: Etapa, detalhe: dict[str, Any], *, chave: str
    ) -> bool:
        """Acrescenta uma entrada à trilha do pedido, no horário do relógio.

        Devolve `False`, sem gravar, quando o pedido já tem uma entrada com essa chave. Lança
        `ValueError` para uma etapa fora da lista fechada.
        """
        if etapa not in ETAPAS:
            raise ValueError(f"etapa desconhecida: {etapa}")
        momento = _horario(self._relogio())
        conteudo = json.dumps(detalhe, ensure_ascii=False)
        with self._trava:
            cursor = self._conexao.execute(
                "INSERT OR IGNORE INTO trilha (pedido_id, chave, horario, etapa, detalhe)"
                " VALUES (?, ?, ?, ?, ?)",
                (pedido_id, chave, momento, etapa, conteudo),
            )
            self._conexao.commit()
        return cursor.rowcount == 1

    def listar_trilha(self, pedido_id: str) -> list[EntradaTrilha]:
        """A trilha do pedido em ordem de gravação (vazia quando não há entradas)."""
        with self._trava:
            linhas = self._conexao.execute(
                "SELECT horario, etapa, detalhe FROM trilha WHERE pedido_id = ? ORDER BY seq",
                (pedido_id,),
            ).fetchall()
        return [
            EntradaTrilha(
                horario=linha["horario"], etapa=linha["etapa"], detalhe=json.loads(linha["detalhe"])
            )
            for linha in linhas
        ]

    def fechar(self) -> None:
        """Fecha a conexão com o banco."""
        with self._trava:
            self._conexao.close()

    @staticmethod
    def _linha(
        registro: RegistroPedido,
    ) -> tuple[str, str, str, str, str, str, str | None, str, str]:
        return (
            registro.id,
            registro.criado_em,
            registro.atualizado_em,
            registro.texto,
            registro.situacao,
            registro.pedido.model_dump_json(),
            registro.pendencia.model_dump_json() if registro.pendencia else None,
            json.dumps(registro.criados, ensure_ascii=False),
            json.dumps(registro.revogados, ensure_ascii=False),
        )
