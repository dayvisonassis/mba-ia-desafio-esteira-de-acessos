# Spec — F05. Aprovação do gestor

Complexidade: **medium** (um quinto ramo paralelo que pausa, retomada depois de reinício, formato da
resposta, projeção dos acessos enquanto espera).

## 1. Visão técnica

**O quê.** Numa admissão com acessos sensíveis (a política marca `infraestrutura` no GitHub e
`deploy-producao` na nuvem), um **quinto ramo** corre em paralelo aos quatro ramos comuns da F04: o
`aprovar_sensiveis`, que pausa com `RequestInput` e pede a decisão ao gestor do time. Só esse ramo
pausa: os comuns são criados enquanto a decisão não chega, e a chamada `POST /pedidos` devolve
`aguardando_resposta` com a pendência `aprovacao`, que identifica o gestor e os acessos em jogo. A
resposta `{"aprovado": true}` em `POST /pedidos/{pedido_id}/respostas` retoma o ramo, que cria os
sensíveis com as operações idempotentes da F04; `{"aprovado": false}` conclui o pedido sem eles e sem
erro. A espera sobrevive ao reinício da API (sessões do ADK em SQLite, F02).

**Por quê.** Requisito 3 e regra de negócio 2 do enunciado ("nada sensível sem o gestor"); passos 5, 6,
7 e 11 do fluxo do avaliador; dica final: "um nó que espera resposta humana pausa apenas o próprio
ramo, e os ramos irmãos seguem até o fim".

**Escopo.**

Incluído:
- `esteira/aprovacao.py`: a mensagem e o payload da pendência de aprovação;
- no workflow: o ramo `aprovar_sensiveis` na mesma tupla dos quatro ramos, e `concluir` juntando os
  sensíveis criados;
- `RespostaAprovacao` (`aprovado` booleano estrito) e o formato `aprovacao` em `responder`;
- a projeção de `acessos.criados` enquanto o pedido espera (os comuns já criados).

Fora: o desligamento (F06). A trilha já registra `aprovacao_solicitada` e `decisao_gestor` pelo
plugin da F03.

Entrada (Consome, PRD): gestor do time (F02), registro na trilha (F03), acessos sensíveis calculados e
operações idempotentes (F04).

## 2. Impacto na arquitetura

| Componente | Arquivo |
|---|---|
| Mensagem e payload da aprovação | `esteira/aprovacao.py` (novo) |
| Ramo de aprovação e conclusão | `esteira/fluxo.py` (alterado) |
| Formato da resposta | `esteira/modelos.py` (alterado) |
| Formato `aprovacao` e projeção dos criados | `esteira/execucao.py` (alterado) |

```mermaid
graph TD
    CALC["calcular_acessos"] -- admissao --> E["provisionar_email"]
    CALC -- admissao --> G["provisionar_github"]
    CALC -- admissao --> C["provisionar_chat"]
    CALC -- admissao --> N["provisionar_nuvem"]
    CALC -- admissao --> A["aprovar_sensiveis (RequestInput; rerun_on_resume)"]
    E --> J["juncao_sistemas"]
    G --> J
    C --> J
    N --> J
    A -- "decisão do gestor (pela API, mesmo após reinício)" --> J
    J --> FIM["concluir"]
```

## 3. Decisões técnicas

| Decisão | Escolha | Alternativa | Motivo |
|---|---|---|---|
| Onde pausa | um quinto ramo na tupla da F04 | um nó depois da junção | só o ramo pausa e os comuns são criados durante a espera (requisito 3) |
| Id da pausa | gerado por `calcular_acessos` (`aprovacao_id`) e levado no `node_input` | gerado no ramo | o ramo roda de novo na retomada (`rerun_on_resume`); o id precisa ser o mesmo da primeira execução, e a saída de `calcular_acessos` fica gravada na sessão |
| Sem sensíveis | o ramo devolve na hora, sem pausar | não abrir o ramo | o grafo é o mesmo para todo perfil; perfis como `risco`/`pleno` não geram pendência |
| Mensagem | `"<gestor>, aprova os acessos sensíveis de <pessoa>: <acessos>?"` | — | decisão do PRD |
| Payload | `{"tipo": "aprovacao", "gestor": {id, nome, email}, "acessos": [rótulos]}` | — | a projeção da F02 e o plugin da F03 já leem esse formato |
| Aprovado | GitHub e nuvem em paralelo (`asyncio.gather`), com a repetição da F04, cada chamada na trilha | em sequência | decisão do PRD; as operações são as mesmas da F04 |
| Recusado | o ramo devolve sem criar; o pedido conclui | `falhou` | "termina sem eles e sem erro" |
| Formato da resposta | `{"aprovado": <booleano estrito>}`; texto ou ausente → `422`, pendência mantida | aceitar `"true"` | o contrato pede booleano |
| `acessos.criados` durante a espera | cada ramo grava `criados_<sistema>` no estado; a projeção usa `acessos_criados` (fim) ou, antes dele, a união dos `criados_*` na ordem do cálculo | vazio até o fim | os comuns já existem nos sistemas; a resposta deve dizer o que foi criado |
| Ordem final de `acessos.criados` | comuns na ordem do cálculo, depois os sensíveis | — | determinística |
| Falha ao criar um sensível aprovado | o ramo devolve a falha; `concluir` marca `falhou` com os criados | — | mesma regra da F04 |

## 4. Componentes

| Arquivo | Novo/alterado | Responsabilidade | Conteúdo |
|---|---|---|---|
| `esteira/aprovacao.py` | Novo | pendência | `mensagem_de_aprovacao(gestor, pessoa, acessos)`; `payload_de_aprovacao(gestor, acessos)` |
| `esteira/fluxo.py` | Alterado | workflow | `calcular_acessos` acrescenta `pessoa`, `gestor` e `aprovacao_id` à saída quando há sensíveis; `aprovar_sensiveis` com `@node(rerun_on_resume=True)`; os ramos gravam `criados_<sistema>`; `concluir` junta os criados dos cinco ramos |
| `esteira/modelos.py` | Alterado | contrato | `RespostaAprovacao(aprovado: StrictBool)` |
| `esteira/execucao.py` | Alterado | execução | `FORMATOS_DE_RESPOSTA["aprovacao"]`; `projetar` com os criados parciais |

## 5. Contratos de API

`POST /pedidos` (Beatriz) → `201`:

```json
{
  "pedido_id": "…",
  "situacao": "aguardando_resposta",
  "pendencia": {
    "id": "…",
    "tipo": "aprovacao",
    "mensagem": "Sofia Arantes, aprova os acessos sensíveis de Beatriz Nunes: github:infraestrutura, nuvem:deploy-producao?",
    "gestor": {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"},
    "acessos": ["github:infraestrutura", "nuvem:deploy-producao"]
  },
  "pedido": {"tipo": "admissao", "pessoa": "Beatriz Nunes", "time": "plataforma", "cargo": "engenheiro-de-software", "nivel": "senior"},
  "acessos": {"criados": ["email:beatriz.nunes@nimbus.dev", "github:plataforma", "chat:geral", "chat:avisos",
                          "chat:plataforma", "nuvem:leitura-basica", "nuvem:infra-leitura", "nuvem:deploy-homolog"],
              "revogados": []}
}
```

`POST /pedidos/{pedido_id}/respostas` com `{"pendencia_id": "…", "resposta": {"aprovado": false}}` →
`200`, `concluido`, os mesmos criados. Com `true` → `200`, `concluido`, os criados mais
`github:infraestrutura` e `nuvem:deploy-producao`.

| Situação | HTTP | Corpo |
|---|---|---|
| `aprovado` ausente ou não booleano | 422 | `{"erro": "requisição inválida", "detalhes": [...]}`; a pendência continua |
| resposta repetida ou de outra pendência | 409 | `{"erro": "não existe pendência com esse id nesse pedido"}`; nada muda |

## 6. Modelo de dados

Sem tabela nova. Estado da sessão: `criados_email`, `criados_github`, `criados_chat`,
`criados_nuvem`, `criados_sensiveis` (gravados pelos ramos); a saída de `calcular_acessos` passa a ter
`pessoa`, `gestor` e `aprovacao_id` quando há sensíveis.

## 7. Estratégia de testes

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/unit/test_aprovacao.py` | unit | `esteira/aprovacao.py` |
| `tests/unit/test_modelos.py` | unit | `RespostaAprovacao` |
| `tests/integration/test_api_aprovacao.py` | integration | a aprovação pela API (MCP real, modelo falso, sistemas reais) |

| Função | Afirmações |
|---|---|
| `test_mensagem_*`, `test_payload_*` | a mensagem da Beatriz exata; o payload com tipo, gestor e acessos |
| `test_resposta_aprovacao_*` | `true`/`false` aceitos; `"true"`, `1`, ausente recusados |
| `test_aprovacao_*` | Beatriz: 201 `aguardando_resposta`, pendência exata com Sofia Arantes e os dois sensíveis; comuns nos sistemas e nos criados, sensíveis ausentes; recusa → `concluido`, verificador `--sem-sensiveis` 0, trilha com `aprovacao_solicitada` e `decisao_gestor` `false`; Tiago: reinício da aplicação com a pendência aberta, `GET` igual, aprovação → `concluido`, verificador 0, criados com os sensíveis, trilha com `decisao_gestor` `true` e as chamadas dos sensíveis; resposta repetida → 409 e registro igual; `aprovado` não booleano → 422 e pendência mantida; sensível aprovado que falha além do limite → `falhou`; Carla sem pendência |

Checagem com o modelo real (runtime-only, um roteiro por passada): passos 5, 6 e 7 pelo processo real,
com Ctrl+C (encerramento) e nova subida da API com o Tiago pendente.
