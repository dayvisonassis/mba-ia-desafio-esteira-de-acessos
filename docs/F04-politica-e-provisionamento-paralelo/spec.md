# Spec — F04. Política e provisionamento paralelo

Complexidade: **complex** (política em código, cliente idempotente de quatro sistemas com repetição,
ramos paralelos e junção no workflow do ADK, falhas simuladas, trilha de cada chamada).

## 1. Visão técnica

**O quê.** Quando o pedido de admissão fica completo, um nó de código calcula os acessos a partir de
`dados/politica.json` (time e nível conferidos no diretório) e o workflow abre **quatro ramos em
paralelo**, um por sistema (e-mail, GitHub, chat, nuvem), unidos por um `JoinNode` do ADK. Cada ramo
cria os acessos comuns do seu sistema com operações **idempotentes** e **repetição** diante das falhas
simuladas, registra cada chamada HTTP na trilha (`chamada_sistema`) e devolve o que criou. O pedido
conclui quando os quatro ramos terminam, com `acessos.criados` listando sistema e recurso.

**Por quê.** Requisitos 2, 4 e 5 e as regras de negócio 1 e 6 do enunciado: a lista de acessos sai da
política aplicada em código (o modelo não escolhe), cada acesso acontece uma vez só mesmo com sistemas
indisponíveis ou gravando antes de responder erro (nenhuma chamada com efeito `duplicado`), e os quatro
sistemas são atendidos ao mesmo tempo (intervalos sobrepostos no registro). A dica final: "quando um
acesso duplicar, `GET /admin/registro` mostra cada tentativa com o efeito real".

**Escopo.**

Incluído:
- `esteira/politica.py`: leitura de `dados/politica.json` e cálculo dos acessos (comuns e sensíveis);
- `esteira/sistemas.py`: cliente HTTP dos quatro sistemas com as operações de criação idempotentes, a
  repetição com espera exponencial e o relato de cada chamada;
- no workflow: `calcular_acessos`, os quatro ramos `provisionar_*`, a junção e o novo `concluir`;
- o ponto de troca `sistemas` em `criar_app`, para os testes ajustarem a espera da repetição.

Fora:
- os acessos **sensíveis** são calculados e guardados (`acessos_calculados`), mas não criados: a F05
  acrescenta o ramo de aprovação. Até lá, uma admissão com sensíveis (Beatriz, Tiago) conclui só com os
  comuns;
- a revogação do desligamento (F06), que usa a mesma repetição. Nesta feature o desligamento conferido
  segue direto para `concluir`, como na F02.

Entrada (Consome, PRD): pedido conferido de F02 (tipo, e-mail, time, nível) e o registro de etapas de
F03. Saída (Fornece, PRD): acessos calculados, separados em comuns e sensíveis, para F05; operações
idempotentes com repetição e registro na trilha, para F05 e F06.

## 2. Impacto na arquitetura

| Componente | Arquivo |
|---|---|
| Política: leitura e cálculo | `esteira/politica.py` (novo; o único módulo que cita o arquivo da política) |
| Cliente dos sistemas | `esteira/sistemas.py` (novo) |
| Ramos paralelos e junção | `esteira/fluxo.py` (alterado) |
| Situação `falhou` vinda do fluxo | `esteira/execucao.py` (alterado) |
| Política e cliente no ciclo de vida | `esteira/api.py` (alterado) |

```mermaid
graph TD
    CONF["conferir_pedido"] -- completo --> CALC["calcular_acessos (politica.py)"]
    CALC -- admissao --> E["provisionar_email"]
    CALC -- admissao --> G["provisionar_github"]
    CALC -- admissao --> C["provisionar_chat"]
    CALC -- admissao --> N["provisionar_nuvem"]
    CALC -- desligamento --> FIM["concluir"]
    E --> J["juncao_sistemas (JoinNode)"]
    G --> J
    C --> J
    N --> J
    J --> FIM
    E & G & C & N -.-> CS["ClienteSistemas (sistemas.py) → Nimbus :8100"]
    CS -.-> TR["Trilha: chamada_sistema"]
```

## 3. Decisões técnicas

| Decisão | Escolha | Alternativa | Motivo |
|---|---|---|---|
| Onde a política é lida | `esteira/politica.py`, caminho absoluto a partir do pacote (`<raiz>/dados/politica.json`), lida no ciclo de vida da API | ler a cada pedido; caminho relativo ao diretório atual | funciona de qualquer diretório; um arquivo inválido impede a subida, com a mensagem; o gate `fronteiras` (F4) exige um único módulo citando o arquivo, sem ADK |
| Paralelismo | um nó por sistema, aberto por `{"admissao": (e, g, c, n)}` e unido por `JoinNode` | `asyncio.gather` dentro de um nó | o enunciado pede o grafo com ramos paralelos e junção; a pausa da F05 entra como um quinto ramo |
| Repetição | dentro do cliente, por operação: até 8 tentativas, espera 0,5 s dobrando até 4 s, tempo limite de 10 s por chamada | `RetryConfig` no nó | repetir o nó inteiro refaria as operações já concluídas; a repetição por operação lê antes de reescrever |
| Repete diante de | `503`, `504`, `5xx`, tempo esgotado, conexão recusada | — | `422` e outros `4xx` não se repetem: o pedido vai a `falhou` com o detalhe |
| E-mail | `POST /email/contas`; `201` → criado; `409` → já existia (ou criado por uma tentativa anterior que respondeu `504`) | ler antes | o próprio sistema recusa duplicado: repetir o `POST` é seguro |
| GitHub | `PUT /github/times/{time}/membros/{email}`; `200` com `ja_era_membro` | ler antes | idempotente por natureza |
| Chat | a cada tentativa: `GET /chat/canais/{canal}/membros`; presente → fim; ausente → `POST` com `Idempotency-Key: esteira:<email>:<canal>` | só a chave | o chat registra `duplicado` se a pessoa já está no canal, mesmo com chave nova; a chave cobre o `POST` repetido depois de um `504` |
| Nuvem | a cada tentativa: `GET /nuvem/papeis?email=...`; papel presente → fim; ausente → `POST /nuvem/papeis` | — | sem chave de idempotência; no `grava_e_falha` a atribuição já existe quando vem o `504` |
| Dentro de um ramo | operações em sequência (os canais e os papéis de um sistema um depois do outro) | paralelas | o paralelismo pedido é entre sistemas; em sequência, as falhas de um sistema são consumidas em ordem previsível |
| "Criado" × "já existia" | criado quando a primeira leitura mostrou ausente e uma escrita desta operação aplicou (`201`, `200` sem `ja_era_membro`, ou presença depois de um `504`/tempo esgotado); já existia quando o acesso estava lá antes | contar tudo como criado | `acessos.criados` diz o que o pedido criou |
| Falha definitiva de um sistema | o ramo devolve o que criou e o motivo, sem lançar; os outros ramos terminam; `concluir` marca `situacao` `falhou` e registra `pedido_falhou` | lançar exceção no ramo | uma exceção cancelaria os irmãos no meio e perderia o que já foi criado; o PRD pede `acessos.criados` com o que chegou a ser criado |
| Rótulo do acesso | `"email:<email>"`, `"github:<time>"`, `"chat:<canal>"`, `"nuvem:<papel>"` | — | decisão do PRD; identifica sistema e recurso |
| Ordem de `acessos.criados` | a ordem do cálculo (e-mail, GitHub, chat, nuvem; em cada um, a ordem da política) | ordem de término | determinística, apesar do paralelismo |

- Decisão: o detalhe de `acessos_calculados` é `{"email", "comuns": [rótulos], "sensiveis": [rótulos]}`.
- Decisão: o detalhe de `chamada_sistema` é `{"sistema", "operacao", "metodo", "alvo", "acesso",
  "tentativa", "status", "resultado", "duracao_ms"}`; `operacao` e `alvo` seguem os nomes do registro da
  Nimbus (`criar_conta`, `adicionar_membro`, `listar_membros`, `atribuir_papel`, `listar_atribuicoes`;
  alvo `email`, `time:email`, `canal`/`canal:email`, `email:papel`); `status` é `null` quando não houve
  resposta; `resultado` ∈ {`criado`, `ja_existia`, `consultado`, `falha`} (a F06 acrescenta `removido` e
  `nao_encontrado`).
- Decisão: um time ou nível ausente da política faz o pedido ir a `falhou` (`PoliticaIncompleta`); com o
  diretório e a política da Nimbus isso não acontece.
- Decisão: um acesso repetido entre blocos conta uma vez (ordem da primeira aparição); `email` vale se
  for verdadeiro em qualquer bloco.

## 4. Componentes

| Arquivo | Novo/alterado | Responsabilidade | Conteúdo |
|---|---|---|---|
| `esteira/politica.py` | Novo | política | `CAMINHO_POLITICA`; `BlocoPolitica`, `Politica`; `carregar_politica(caminho)`; `Acesso(sistema, recurso)` com `rotulo`; `AcessosCalculados(email, comuns, sensiveis)`; `calcular_acessos(politica, *, email, time, nivel)`; `PoliticaIncompleta` |
| `esteira/sistemas.py` | Novo | cliente | `ChamadaSistema` (o detalhe da trilha); `Provisionamento(acesso, efeito)`; `FalhaDeSistema`; `ClienteSistemas(url, *, tentativas=8, espera_inicial=0.5, espera_maxima=4.0, tempo_limite=10.0, transporte=None, dormir=asyncio.sleep)` com `garantir_email`, `garantir_github`, `garantir_chat`, `garantir_nuvem` (cada uma recebe `ao_chamar`) e `garantir(acesso, email, ao_chamar)` |
| `esteira/fluxo.py` | Alterado | workflow | `criar_fluxo(diretorio, modelo, trilha, politica, sistemas)`; nós `calcular_acessos`, `provisionar_email`, `provisionar_github`, `provisionar_chat`, `provisionar_nuvem`, `juncao_sistemas` e `concluir` |
| `esteira/execucao.py` | Alterado | projeção | `pedido_falhou` da execução só quando o fluxo não o registrou (estado `situacao` diferente de `falhou`) |
| `esteira/api.py` | Alterado | ciclo de vida | `criar_app(configuracao, *, modelo=None, diretorio=None, sistemas=None)`; lê a política na subida e monta o `ClienteSistemas` com `url_sistemas` |

## 5. Contratos de API

Sem rota nova. `POST /pedidos` e `POST /pedidos/{pedido_id}/respostas` passam a devolver, numa admissão
concluída, os acessos criados:

```json
{
  "pedido_id": "3f1c…",
  "situacao": "concluido",
  "pendencia": null,
  "pedido": {"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco", "cargo": "engenheiro-de-software", "nivel": "pleno"},
  "acessos": {
    "criados": ["email:carla.mendes@nimbus.dev", "github:risco", "chat:geral", "chat:avisos", "chat:risco",
                "nuvem:leitura-basica", "nuvem:risco-leitura", "nuvem:deploy-homolog"],
    "revogados": []
  }
}
```

Falha definitiva de um sistema (limite de tentativas ou `4xx`): `201`/`200` com `situacao` `falhou`,
`pendencia` `null` e `acessos.criados` com o que chegou a ser criado.

Trilha (F03) de uma admissão: `pedido_recebido`, `diretorio_consultado` (catálogo e conferência),
`pedido_estruturado`, `acessos_calculados`, as `chamada_sistema` dos quatro ramos entremeadas, e
`pedido_concluido` (ou `pedido_falhou`).

## 6. Modelo de dados

Sem tabela nova. Estado da sessão acrescentado: `acessos` (os acessos calculados) e `acessos_criados`
(os rótulos, na ordem do cálculo), que a projeção da F02 já lê para `acessos.criados`.

## 7. Estratégia de testes

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/unit/test_politica.py` | unit | `esteira/politica.py` (política em memória; o arquivo real lido uma vez) |
| `tests/unit/test_sistemas.py` | unit | `esteira/sistemas.py` com `httpx.MockTransport` e `dormir` falso |
| `tests/integration/test_sistemas.py` | integration | `ClienteSistemas` contra os sistemas reais, com as falhas de `/admin/falhas` |
| `tests/integration/test_api_provisionamento.py` | integration | a admissão pela API (MCP real, modelo falso, sistemas reais) |

| Função | Afirmações |
|---|---|
| `test_calcular_acessos_*` | Carla (`risco`, `pleno`): 8 comuns na ordem, nenhum sensível; Beatriz (`plataforma`, `senior`): `github:infraestrutura` e `nuvem:deploy-producao` sensíveis, fora dos comuns; Renata (`pagamentos`, `junior`): 7 comuns; repetidos entre blocos contam uma vez; time ou nível fora da política → `PoliticaIncompleta`; o arquivo real é lido |
| `test_garantir_*` | e-mail `201` → criado, `409` → já existia, `504` + `409` → criado; GitHub `ja_era_membro`; chat presente na leitura → já existia sem `POST`; chat `503` ×3 e depois `201`, com esperas 0,5, 1, 2; chat `504` → nova leitura mostra presente → criado, sem segundo `POST`; nuvem idem; `Idempotency-Key` determinística; `422` → `FalhaDeSistema` sem repetir; limite de tentativas → `FalhaDeSistema`; tempo esgotado tratado como resultado desconhecido; cada chamada relatada com tentativa, status, resultado e duração |
| `test_cliente_*` (integração) | contra os sistemas reais: chat indisponível 3 vezes e nuvem `grava_e_falha` 1 vez — cada acesso uma vez, nenhum `duplicado` no registro |
| `test_admissao_*` | Carla: `concluido`, 8 criados, verificador código 0, intervalos sobrepostos entre sistemas diferentes no registro, trilha com `acessos_calculados` e as `chamada_sistema`; Rodrigo depois de "Dados": verificador com `dados` código 0; Renata com as falhas do passo 8: conclui, verificador 0, um registro por canal e uma atribuição por papel, nenhum `duplicado`; sistema indisponível além do limite → `falhou` com os criados parciais; Beatriz: comuns criados, sensíveis não |

Checagem com o modelo real (runtime-only, um roteiro por passada): Carla, Rodrigo com "Dados" e Renata
com as falhas do passo 8, pelo processo real da API.
