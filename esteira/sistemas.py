"""Cliente dos quatro sistemas da Nimbus (garantia 3: cada acesso acontece uma vez só).

Cada sistema lida de um jeito com a chamada repetida, e cada operação de criação respeita o seu:

- e-mail: `POST /email/contas`; `201` cria, `409` diz que a conta já existe — repetir é seguro;
- GitHub: `PUT /github/times/{time}/membros/{email}`, idempotente por natureza (`ja_era_membro`);
- chat: a cada tentativa, lê os membros do canal; só escreve se a pessoa não está lá, com a
  `Idempotency-Key` `esteira:<email>:<canal>` (o chat registraria `duplicado` sem a leitura);
- nuvem: a cada tentativa, lê os papéis da pessoa; só escreve o papel ausente (sem chave de
  idempotência, e no modo `grava_e_falha` a atribuição já existe quando chega o `504`).

As operações repetem diante de `5xx`, tempo esgotado e conexão recusada, com espera exponencial
(`espera_inicial`, dobrando até `espera_maxima`) e até `tentativas` vezes. Uma resposta `4xx` que a
operação não espera é definitiva: `FalhaDeSistema`, sem repetir. Cada chamada HTTP é relatada a
`ao_chamar` como `ChamadaSistema`, o detalhe da etapa `chamada_sistema` da trilha.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from esteira.politica import Acesso

Resultado = Literal["criado", "ja_existia", "consultado", "falha", "removido", "nao_encontrado"]
Efeito = Literal["criado", "ja_existia"]


class ChamadaSistema(BaseModel):
    """Uma chamada HTTP a um sistema, como fica na trilha (`chamada_sistema`)."""

    sistema: str
    operacao: str
    metodo: str
    alvo: str
    acesso: str
    tentativa: int
    status: int | None
    resultado: Resultado
    duracao_ms: int


class Provisionamento(BaseModel):
    """O resultado de garantir um acesso: criado por este pedido, ou já existente antes dele."""

    acesso: str
    efeito: Efeito


class FalhaDeSistema(RuntimeError):
    """Um acesso que não pôde ser garantido: limite de tentativas ou resposta definitiva."""

    def __init__(self, acesso: str, motivo: str) -> None:
        super().__init__(f"{acesso}: {motivo}")
        self.acesso = acesso
        self.motivo = motivo


AoChamar = Callable[[ChamadaSistema], None]


@dataclass
class _Resposta:
    status: int | None
    corpo: Any


def _corpo(resposta: httpx.Response) -> Any:
    try:
        return resposta.json()
    except ValueError:
        return None


class ClienteSistemas:
    """Operações idempotentes de criação nos quatro sistemas, com repetição."""

    def __init__(
        self,
        url: str,
        *,
        tentativas: int = 8,
        espera_inicial: float = 0.5,
        espera_maxima: float = 4.0,
        tempo_limite: float = 10.0,
        transporte: httpx.AsyncBaseTransport | None = None,
        dormir: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        self.url = url
        self.tentativas = tentativas
        self.espera_inicial = espera_inicial
        self.espera_maxima = espera_maxima
        self.tempo_limite = tempo_limite
        self._transporte = transporte
        self._dormir = dormir

    def espera(self, tentativa: int) -> float:
        """A espera depois da tentativa `tentativa` (1, 2, ...): exponencial, com teto."""
        return min(self.espera_inicial * 2 ** (tentativa - 1), self.espera_maxima)

    async def garantir(self, acesso: Acesso, email: str, ao_chamar: AoChamar) -> Provisionamento:
        """Garante um acesso de `email`, conforme o sistema do acesso."""
        if acesso.sistema == "email":
            return await self.garantir_email(email, ao_chamar)
        if acesso.sistema == "github":
            return await self.garantir_github(acesso.recurso, email, ao_chamar)
        if acesso.sistema == "chat":
            return await self.garantir_chat(acesso.recurso, email, ao_chamar)
        return await self.garantir_nuvem(acesso.recurso, email, ao_chamar)

    async def garantir_email(self, email: str, ao_chamar: AoChamar) -> Provisionamento:
        """A conta de e-mail existe ao fim (`201` cria; `409` já existia)."""
        rotulo = f"email:{email}"
        aplicou = False

        async def passo(cliente: httpx.AsyncClient, tentativa: int) -> Provisionamento | None:
            nonlocal aplicou
            resposta = await self._requisitar(
                cliente, ao_chamar, sistema="email", operacao="criar_conta", metodo="POST",
                caminho="/email/contas", alvo=email, acesso=rotulo, tentativa=tentativa,
                json={"email": email},
                classificar=_por_status({201: "criado", 409: "ja_existia"}),
            )  # fmt: skip
            if resposta.status == 201:
                return Provisionamento(acesso=rotulo, efeito="criado")
            if resposta.status == 409:
                return Provisionamento(acesso=rotulo, efeito="criado" if aplicou else "ja_existia")
            aplicou = aplicou or self._pode_ter_aplicado(resposta)
            self._exigir_repetivel(rotulo, resposta)
            return None

        return await self._com_repeticao(rotulo, passo)

    async def garantir_github(self, time_: str, email: str, ao_chamar: AoChamar) -> Provisionamento:
        """A pessoa é membro do time do GitHub ao fim (`PUT`, idempotente)."""
        rotulo = f"github:{time_}"
        aplicou = False

        def classificar(status: int | None, corpo: Any) -> Resultado:
            if status != 200:
                return "falha"
            return (
                "ja_existia" if isinstance(corpo, dict) and corpo.get("ja_era_membro") else "criado"
            )

        async def passo(cliente: httpx.AsyncClient, tentativa: int) -> Provisionamento | None:
            nonlocal aplicou
            resposta = await self._requisitar(
                cliente, ao_chamar, sistema="github", operacao="adicionar_membro", metodo="PUT",
                caminho=f"/github/times/{time_}/membros/{email}", alvo=f"{time_}:{email}",
                acesso=rotulo, tentativa=tentativa, classificar=classificar,
            )  # fmt: skip
            if resposta.status == 200:
                ja_era = isinstance(resposta.corpo, dict) and resposta.corpo.get("ja_era_membro")
                efeito: Efeito = "ja_existia" if ja_era and not aplicou else "criado"
                return Provisionamento(acesso=rotulo, efeito=efeito)
            aplicou = aplicou or self._pode_ter_aplicado(resposta)
            self._exigir_repetivel(rotulo, resposta)
            return None

        return await self._com_repeticao(rotulo, passo)

    async def garantir_chat(self, canal: str, email: str, ao_chamar: AoChamar) -> Provisionamento:
        """A pessoa está no canal ao fim, com um registro só (lê antes de cada escrita)."""
        rotulo = f"chat:{canal}"
        aplicou = False

        async def passo(cliente: httpx.AsyncClient, tentativa: int) -> Provisionamento | None:
            nonlocal aplicou
            leitura = await self._requisitar(
                cliente, ao_chamar, sistema="chat", operacao="listar_membros", metodo="GET",
                caminho=f"/chat/canais/{canal}/membros", alvo=canal, acesso=rotulo,
                tentativa=tentativa, classificar=_classificar_leitura,
            )  # fmt: skip
            if leitura.status != 200 or not isinstance(leitura.corpo, dict):
                self._exigir_repetivel(rotulo, leitura)
                return None
            registros = leitura.corpo.get("registros") or []
            if any(registro.get("email") == email for registro in registros):
                return Provisionamento(acesso=rotulo, efeito="criado" if aplicou else "ja_existia")
            escrita = await self._requisitar(
                cliente, ao_chamar, sistema="chat", operacao="adicionar_membro", metodo="POST",
                caminho=f"/chat/canais/{canal}/membros", alvo=f"{canal}:{email}", acesso=rotulo,
                tentativa=tentativa, json={"email": email},
                headers={"Idempotency-Key": f"esteira:{email}:{canal}"},
                classificar=_por_status({201: "criado", 200: "ja_existia"}),
            )  # fmt: skip
            if escrita.status == 201:
                return Provisionamento(acesso=rotulo, efeito="criado")
            if escrita.status == 200:
                return Provisionamento(acesso=rotulo, efeito="criado" if aplicou else "ja_existia")
            aplicou = aplicou or self._pode_ter_aplicado(escrita)
            self._exigir_repetivel(rotulo, escrita)
            return None

        return await self._com_repeticao(rotulo, passo)

    async def garantir_nuvem(self, papel: str, email: str, ao_chamar: AoChamar) -> Provisionamento:
        """A pessoa tem o papel ao fim, com uma atribuição só (lê antes de cada escrita)."""
        rotulo = f"nuvem:{papel}"
        aplicou = False

        async def passo(cliente: httpx.AsyncClient, tentativa: int) -> Provisionamento | None:
            nonlocal aplicou
            leitura = await self._requisitar(
                cliente, ao_chamar, sistema="nuvem", operacao="listar_atribuicoes", metodo="GET",
                caminho="/nuvem/papeis", alvo=email, acesso=rotulo, tentativa=tentativa,
                params={"email": email}, classificar=_classificar_leitura,
            )  # fmt: skip
            if leitura.status != 200 or not isinstance(leitura.corpo, dict):
                self._exigir_repetivel(rotulo, leitura)
                return None
            atribuicoes = leitura.corpo.get("atribuicoes") or []
            if any(
                atribuicao.get("email") == email and atribuicao.get("papel") == papel
                for atribuicao in atribuicoes
            ):
                return Provisionamento(acesso=rotulo, efeito="criado" if aplicou else "ja_existia")
            escrita = await self._requisitar(
                cliente, ao_chamar, sistema="nuvem", operacao="atribuir_papel", metodo="POST",
                caminho="/nuvem/papeis", alvo=f"{email}:{papel}", acesso=rotulo,
                tentativa=tentativa, json={"email": email, "papel": papel},
                classificar=_por_status({201: "criado"}),
            )  # fmt: skip
            if escrita.status == 201:
                return Provisionamento(acesso=rotulo, efeito="criado")
            aplicou = aplicou or self._pode_ter_aplicado(escrita)
            self._exigir_repetivel(rotulo, escrita)
            return None

        return await self._com_repeticao(rotulo, passo)

    async def _com_repeticao(
        self,
        rotulo: str,
        passo: Callable[[httpx.AsyncClient, int], Awaitable[Provisionamento | None]],
    ) -> Provisionamento:
        async with httpx.AsyncClient(
            base_url=self.url, timeout=self.tempo_limite, transport=self._transporte
        ) as cliente:
            for tentativa in range(1, self.tentativas + 1):
                feito = await passo(cliente, tentativa)
                if feito is not None:
                    return feito
                if tentativa < self.tentativas:
                    await self._dormir(self.espera(tentativa))
        raise FalhaDeSistema(rotulo, f"sem sucesso depois de {self.tentativas} tentativas")

    async def _requisitar(
        self,
        cliente: httpx.AsyncClient,
        ao_chamar: AoChamar,
        *,
        sistema: str,
        operacao: str,
        metodo: str,
        caminho: str,
        alvo: str,
        acesso: str,
        tentativa: int,
        classificar: Callable[[int | None, Any], Resultado],
        json: Any = None,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> _Resposta:
        inicio = time.perf_counter()
        try:
            http = await cliente.request(metodo, caminho, json=json, params=params, headers=headers)
            resposta = _Resposta(http.status_code, _corpo(http))
        except httpx.TransportError:
            resposta = _Resposta(None, None)
        ao_chamar(
            ChamadaSistema(
                sistema=sistema,
                operacao=operacao,
                metodo=metodo,
                alvo=alvo,
                acesso=acesso,
                tentativa=tentativa,
                status=resposta.status,
                resultado=classificar(resposta.status, resposta.corpo),
                duracao_ms=round((time.perf_counter() - inicio) * 1000),
            )
        )
        return resposta

    @staticmethod
    def _pode_ter_aplicado(resposta: _Resposta) -> bool:
        """Uma escrita sem resposta ou com `504` pode ter aplicado o efeito."""
        return resposta.status is None or resposta.status == 504

    @staticmethod
    def _exigir_repetivel(rotulo: str, resposta: _Resposta) -> None:
        """Lança `FalhaDeSistema` para uma resposta que não adianta repetir (`4xx`)."""
        if resposta.status is not None and 400 <= resposta.status < 500:
            raise FalhaDeSistema(rotulo, f"resposta {resposta.status}: {resposta.corpo}")


def _classificar_leitura(status: int | None, _corpo: Any) -> Resultado:
    return "consultado" if status == 200 else "falha"


def _por_status(mapa: dict[int, Resultado]) -> Callable[[int | None, Any], Resultado]:
    """Classifica uma escrita pelo status; o que não está no mapa é `falha`."""

    def classificar(status: int | None, _corpo: Any) -> Resultado:
        return mapa.get(status or 0, "falha")

    return classificar
