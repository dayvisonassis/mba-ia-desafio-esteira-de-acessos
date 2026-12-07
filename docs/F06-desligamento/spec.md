# Spec — F06. Desligamento

Complexidade: **medium** (quatro operações de revogação idempotentes, quatro ramos paralelos com
junção, repetição longa, sem tocar em outras pessoas).

## 1. Visão técnica

**O quê.** O pedido de desligamento conferido (F02: pessoa encontrada no diretório, com o e-mail de
lá) segue, no workflow, para **quatro ramos paralelos de revogação**, um por sistema, unidos por um
segundo `JoinNode`. Cada ramo remove todos os acessos da pessoa no seu sistema, operando só sobre o
e-mail dela, com as mesmas regras de idempotência e repetição da F04 (até 15 tentativas por operação,
para "insistir até concluir"). O pedido conclui com `acessos.revogados` listando sistema e recurso de
cada acesso removido.

**Por quê.** Requisito 6 e regra de negócio 4 do enunciado: "a pessoa fica sem nenhum acesso nos
quatro sistemas, e ninguém mais é afetado", "inclusive os sensíveis, considerando os times e os
canais que aparecem na política. Se um sistema estiver fora do ar, o fluxo insiste até concluir";
passos 9 e 10 do fluxo do avaliador.

**Escopo.**

Incluído:
- `alvos_de_revogacao(politica)` em `esteira/politica.py`: todos os times do GitHub e canais do chat
  que aparecem em qualquer bloco da política, inclusive `sensiveis`;
- operações de revogação no `ClienteSistemas`: `revogar_email`, `revogar_github`, `revogar_chat`,
  `revogar_nuvem`;
- no workflow: `calcular_acessos` roteia o desligamento para `revogar_email`, `revogar_github`,
  `revogar_chat`, `revogar_nuvem` → `juncao_revogacao` → `concluir`;
- a projeção de `acessos.revogados`.

Fora: readmitir alguém desligado, desligar quem não está ativo (fora de escopo no enunciado).

Entrada (Consome, PRD): pedido de desligamento conferido (F02), registro na trilha (F03), operações e
repetição (F04).

## 2. Impacto na arquitetura

| Componente | Arquivo |
|---|---|
| Alvos da revogação | `esteira/politica.py` (alterado) |
| Operações de revogação | `esteira/sistemas.py` (alterado) |
| Ramos de revogação e conclusão | `esteira/fluxo.py` (alterado) |
| Projeção de `acessos.revogados` | `esteira/execucao.py` (alterado) |

```mermaid
graph TD
    CALC["calcular_acessos"] -- admissao --> ADM["ramos da F04/F05 → juncao_sistemas"]
    CALC -- desligamento --> E["revogar_email"]
    CALC -- desligamento --> G["revogar_github"]
    CALC -- desligamento --> C["revogar_chat"]
    CALC -- desligamento --> N["revogar_nuvem"]
    E --> J["juncao_revogacao"]
    G --> J
    C --> J
    N --> J
    ADM --> FIM["concluir"]
    J --> FIM
```

## 3. Decisões técnicas

| Decisão | Escolha | Alternativa | Motivo |
|---|---|---|---|
| E-mail | `DELETE /email/contas/{email}`; `204` → removido, `404` → não existia (ou removido por uma tentativa anterior que respondeu `504`) | ler antes | repetir o `DELETE` é seguro |
| GitHub | para cada time da política: a cada tentativa, `GET /github/times/{time}/membros`; membro → `DELETE /github/times/{time}/membros/{email}` | `DELETE` direto em todos | a leitura diz o que foi de fato removido (`acessos.revogados`) e evita escritas inúteis |
| Chat | para cada canal da política: a cada tentativa, `GET /chat/canais/{canal}/membros`; com registro da pessoa → `DELETE /chat/canais/{canal}/membros/{email}` (remove todos os registros dela no canal) | — | idem; o `DELETE` do chat leva todos os registros da pessoa no canal |
| Nuvem | `GET /nuvem/papeis?email=...`; para cada atribuição, `DELETE /nuvem/papeis/{id}` repetido até `204` ou `404` | — | a nuvem lista por e-mail; cada atribuição tem id |
| Quem é afetado | só o e-mail conferido no diretório; GitHub e chat apagam por `{email}` na rota; a nuvem apaga só ids que a leitura por e-mail devolveu | — | "ninguém mais é afetado" |
| Repetição | as regras da F04 (5xx, tempo esgotado, conexão recusada), com até 15 tentativas por operação de revogação (~47 s de espera) | 8 | "insistir até concluir" |
| Paralelismo | quatro ramos, `{"desligamento": (e, g, c, n)}` e `JoinNode` | — | mesmo desenho da F04 |
| Falha definitiva | o ramo devolve o que revogou e o motivo; `concluir` marca `falhou` | — | mesma regra da F04 |
| Rótulos | `"email:<email>"`, `"github:<time>"`, `"chat:<canal>"`, `"nuvem:<papel>"`; um papel com duas atribuições aparece uma vez | — | os mesmos formatos de `criados` |
| Ordem de `acessos.revogados` | e-mail, GitHub (ordem da política), chat (ordem da política), nuvem (ordem da leitura) | ordem de término | determinística |

- Decisão: o detalhe de `acessos_calculados` no desligamento é `{"email", "revogar_em": {"github":
  [times], "chat": [canais]}}` (e-mail e nuvem são lidos pelo e-mail).
- Decisão: o resultado `removido` ou `nao_encontrado` entra na trilha (`chamada_sistema`), como a F04
  previu.

## 4. Componentes

| Arquivo | Novo/alterado | Responsabilidade | Conteúdo |
|---|---|---|---|
| `esteira/politica.py` | Alterado | política | `AlvosDeRevogacao(times_github, canais)`; `alvos_de_revogacao(politica)` |
| `esteira/sistemas.py` | Alterado | cliente | `Revogacao(acesso, efeito: "removido" \| "nao_existia")`; `tentativas_revogacao=15`; `revogar_email`, `revogar_github`, `revogar_chat`, `revogar_nuvem` (esta devolve uma lista) |
| `esteira/fluxo.py` | Alterado | workflow | `calcular_acessos` com a rota `desligamento` para os quatro ramos; `revogar_*`; `juncao_revogacao`; `concluir` junta os revogados |
| `esteira/execucao.py` | Alterado | projeção | `acessos.revogados` do estado (`acessos_revogados`) |

## 5. Contratos de API

`POST /pedidos` com "Desligamento do Marcos Vieira, último dia 30/04." → `201`:

```json
{
  "pedido_id": "…",
  "situacao": "concluido",
  "pendencia": null,
  "pedido": {"tipo": "desligamento", "pessoa": "Marcos Vieira", "time": null, "cargo": null, "nivel": null},
  "acessos": {
    "criados": [],
    "revogados": ["email:marcos.vieira@nimbus.dev", "github:pagamentos", "chat:geral", "chat:avisos",
                  "chat:pagamentos", "nuvem:leitura-basica", "nuvem:pagamentos-leitura",
                  "nuvem:deploy-homolog", "nuvem:deploy-producao"]
  }
}
```

(A ordem da nuvem é a da leitura; os acessos do Marcos são os que o estado inicial da Nimbus lhe dá.)

## 6. Modelo de dados

Sem tabela nova. Estado da sessão: `revogados_<sistema>` (gravados pelos ramos) e `acessos_revogados`
(gravado por `concluir`).

## 7. Estratégia de testes

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/unit/test_politica.py` | unit | `alvos_de_revogacao` |
| `tests/unit/test_sistemas.py` | unit | as operações de revogação com `httpx.MockTransport` |
| `tests/integration/test_sistemas.py` | integration | revogação contra os sistemas reais, com falhas |
| `tests/integration/test_api_desligamento.py` | integration | o desligamento pela API |

| Função | Afirmações |
|---|---|
| `test_alvos_de_revogacao_*` | os 5 times (inclusive `infraestrutura`) e os 6 canais da política, sem repetição |
| `test_revogar_*` | e-mail `204` → removido, `404` → não existia, `504` + `404` → removido; GitHub/chat: fora → nada escrito; membro → `DELETE` e removido; `503` repetido com leitura antes; nuvem: apaga cada atribuição da pessoa, `404` conta; 15 tentativas por padrão; cada chamada relatada |
| `test_cliente_revoga_*` (integração) | Marcos sem nenhum acesso; Priscila intacta; e-mail indisponível 2 vezes |
| `test_desligamento_*` | Marcos: `concluido`, `revogados` exatos, verificador `--desligado` 0, Priscila igual antes e depois; Priscila com o e-mail indisponível 2 vezes: `concluido`, verificador 0; trilha com as chamadas `removido`; sistema indisponível além do limite → `falhou` com os revogados parciais; pessoa fora do diretório → pendência (F02) e nada removido |

Checagem com o modelo real (runtime-only, um roteiro por passada): passos 9 e 10 pelo processo real.
