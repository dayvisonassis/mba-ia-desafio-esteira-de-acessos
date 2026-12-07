# Spec — F02. Leitura do pedido

Complexidade: **medium** (vários componentes, 2 rotas novas, integração com o servidor MCP e com o
Gemini, workflow do ADK com pausa e retomada).

## 1. Visão técnica

**O quê.** A primeira parte do workflow da esteira: recebe o texto do RH, lê pelo servidor MCP os
times, cargos e níveis válidos, deixa um agente Gemini (`LlmAgent` com `output_schema`) interpretar
o texto, confere o resultado no diretório por código e, quando falta um dado ou ele não existe,
pausa com `RequestInput` e pergunta ao RH. A resposta do RH volta ao agente junto com o texto
original e as perguntas anteriores, até o pedido ficar completo. As rotas `POST /pedidos` e
`POST /pedidos/{pedido_id}/respostas` dirigem o workflow pelo `Runner` do ADK, com as sessões em
SQLite, e devolvem o objeto de cinco campos.

**Por quê.** O enunciado exige que o modelo só leia o pedido, que tudo seja conferido no diretório
pelo MCP, que nada seja criado antes de o pedido estar completo e que as perguntas sejam respondidas
pela API (inclusive depois de um reinício). Esta feature monta esse esqueleto, no qual a F04 encaixa
a política e o provisionamento, a F05 a aprovação e a F06 o desligamento.

**Escopo.**

Incluído:
- cliente do diretório por MCP (`listar_times`, `listar_cargos`, `consultar_time`,
  `consultar_colaborador`);
- derivação do e-mail pela regra de negócio 3;
- agente leitor e a conferência por código, com as perguntas ao RH;
- o workflow (`Workflow` do ADK) da leitura, terminando, nesta feature, num nó `concluir` que dá o
  pedido como `concluido` sem acessos — a F04 troca esse fim pela política e pelo provisionamento;
- a execução pelo `Runner` com `SqliteSessionService` e `ResumabilityConfig`, e as rotas
  `POST /pedidos` e `POST /pedidos/{pedido_id}/respostas` (pendências `dado_faltante`);
- os pontos de troca do modelo e do diretório em `criar_app`, para os testes.

Fora (features seguintes): trilha (F03), política e sistemas (F04), aprovação (F05), revogação
(F06). Admitir quem já está ativo e readmitir quem foi desligado ficam fora de escopo (enunciado).

Entrada (Consome, PRD): configuração, aplicação HTTP e armazenamento de F01. Saída (Fornece, PRD):
pedido estruturado e conferido (tipo, pessoa, e-mail, time, cargo, nível, gestor) e as perguntas e
respostas, no estado da sessão do ADK, para F03 a F06.

## 2. Impacto na arquitetura

| Componente | Arquivo |
|---|---|
| Cliente do diretório (MCP) | `esteira/diretorio.py` |
| Regra do e-mail | `esteira/pessoas.py` |
| Agente leitor e conferência | `esteira/leitura.py` |
| Workflow | `esteira/fluxo.py` |
| Execução pelo Runner e projeção no armazenamento | `esteira/execucao.py` |
| Rotas | `esteira/api.py` (alterado) |
| Contrato de entrada | `esteira/modelos.py` (alterado) |

```mermaid
graph TD
    RH["RH: POST /pedidos, POST /pedidos/{id}/respostas"] --> API["esteira/api.py"]
    API --> EX["esteira/execucao.py Esteira"]
    EX --> RUN["Runner do ADK (App esteira, sessões em var/adk-sessoes.db)"]
    EX --> ARM["esteira/armazenamento.py (var/esteira.db)"]
    RUN --> WF["esteira/fluxo.py Workflow"]
    WF --> N1["receber"]
    N1 --> N2["consultar_diretorio"]
    N2 --> N3["leitor_pedido (LlmAgent, output_schema)"]
    N3 --> N4["conferir_pedido"]
    N4 -->|faltando| N5["perguntar_rh (RequestInput)"]
    N5 --> N3
    N4 -->|completo| N6["concluir"]
    N2 --> MCP["servidor MCP do diretório :8765/mcp"]
    N4 --> MCP
    N3 --> GEM["Gemini (GEMINI_MODELO)"]
```

## 3. Decisões técnicas

| Decisão | Escolha | Alternativa considerada | Custo aceito |
|---|---|---|---|
| Quem consulta o diretório | código, pelo cliente MCP, antes e depois do agente | o agente com o `McpToolset` | o agente não "navega" no diretório; em troca, nada depende de o modelo chamar ferramenta (dica do enunciado sobre modelos pequenos) |
| O que o agente devolve | `PedidoLido`: `tipo`, `pessoa`, `time`, `time_citado`, `cargo`, `cargo_citado`, `nivel`, `nivel_citado`, todos opcionais com `None` | só ids | os campos `*_citado` servem só para redigir a pergunta ("O time Jurídico não existe…") |
| Instrução do agente | função (`InstructionProvider`) que monta o texto com os ids lidos do MCP no estado da sessão | texto fixo | a instrução muda se o diretório mudar, sem código |
| Conferência | `consultar_time` para o time (com o id e, se não achar, com o termo citado); `listar_cargos` para cargo e nível; `consultar_colaborador` para a pessoa do desligamento | confiar no id do modelo | uma ou duas consultas a mais por pedido |
| Pergunta ao RH | uma pendência por vez, com todos os dados que faltam; o dado inexistente é dito na mensagem, com as opções válidas | uma pergunta por dado | — |
| Laço | `conferir_pedido` emite a rota `faltando` → `perguntar_rh` (`@node(rerun_on_resume=True)`) → volta ao `leitor_pedido` com o texto original e as perguntas e respostas | um agente de conversa | cada resposta custa uma chamada ao modelo |
| Id da pendência | o `interrupt_id` do `RequestInput` (UUID4) | id próprio | — |
| Estado entre as chamadas | sessão do ADK em `SqliteSessionService(var/adk-sessoes.db)`, com `ResumabilityConfig(is_resumable=True)`; id da sessão = id do pedido | memória | — (comprovado no protótipo: retoma num processo novo) |
| Projeção para a API | depois de cada execução, `Esteira` lê o estado da sessão e as pausas pendentes e grava o `RegistroPedido` | os nós gravarem no banco | os nós ficam sem depender do armazenamento da API |
| Pausa pendente | chamadas `adk_request_input` da sessão sem `FunctionResponse` correspondente | o último evento da execução | lê a sessão inteira; é a fonte da verdade |
| Erros | exceção na execução (modelo, cota, diretório fora do ar, saída inválida) → `situacao` `falhou`, sem pendência, nada criado | 500 | o motivo vai para o log (e para a trilha na F03) |
| Saída inválida do modelo | `retry_config=RetryConfig(max_attempts=2)` no nó do agente, só para erro de validação | sem repetição | uma chamada a mais quando o modelo erra o esquema |
| Pontos de troca | `criar_app(configuracao, *, modelo=None, diretorio=None)`; o padrão é `configuracao.modelo` e `DiretorioMcp(configuracao.url_diretorio)` | variáveis globais | — |

**Decisões registradas (autorização do usuário para seguir a recomendação):**
- Decisão: a mensagem trata a pessoa por "de" ("Qual é o time de Rodrigo Salles?"), sem inferir
  gênero; o enunciado põe o tom das mensagens fora de escopo.
- Decisão: nesta feature o fim do workflow é o nó `concluir`, que dá o pedido completo como
  `concluido` com `acessos` vazios. É um estado de desenvolvimento: a F04 liga o pedido conferido à
  política e o `concluir` passa a vir depois dos sistemas.
- Decisão: `POST /pedidos/{pedido_id}/respostas` valida nesta ordem: pedido inexistente → 404;
  `pendencia_id` diferente da pendência atual (ou nenhuma) → 409; `resposta` fora do formato do tipo
  da pendência → 422.

## 4. Componentes

| Arquivo | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `esteira/diretorio.py` | Novo | diretório por MCP | modelos `TimeDiretorio`, `Colaborador`, `Catalogo` (times, cargos, níveis); protocolo `ClienteDiretorio`; `DiretorioMcp(url)` com `listar_times`, `listar_cargos`, `consultar_time`, `consultar_colaborador` (assíncronos, uma sessão MCP por chamada); `DiretorioIndisponivel` |
| `esteira/pessoas.py` | Novo | regra do e-mail | `derivar_email(nome)`; `tem_sobrenome(nome)` |
| `esteira/leitura.py` | Novo | leitura e conferência | `PedidoLido`; `instrucao_do_leitor(contexto)`; `criar_leitor(modelo)`; `PedidoConferido`; `Falta`; `conferir(pedido_lido, catalogo, diretorio)`; `montar_pergunta(faltas, pessoa, catalogo)` |
| `esteira/fluxo.py` | Novo | workflow | `criar_fluxo(diretorio, modelo)` com os nós `receber`, `consultar_diretorio`, `leitor_pedido`, `conferir_pedido`, `perguntar_rh`, `concluir`; chaves de estado (`texto_original`, `conversa`, `catalogo`, `pedido`, `pedido_conferido`, `situacao`) |
| `esteira/execucao.py` | Novo | execução | `Esteira(armazenamento, runner, sessoes)`: `abrir_pedido(texto)`, `responder(pedido_id, pendencia_id, resposta)`; projeção da sessão no `RegistroPedido`; `PendenciaInexistente` |
| `esteira/modelos.py` | Alterado | contrato | `NovoPedido` (`texto` não vazio), `RespostaPendencia` (`pendencia_id`, `resposta`), `RespostaDadoFaltante` (`texto` não vazio) |
| `esteira/api.py` | Alterado | rotas | ciclo de vida monta diretório, fluxo, `App`, `SqliteSessionService`, `Runner` e `Esteira`; `POST /pedidos` (201); `POST /pedidos/{pedido_id}/respostas` (200, 404, 409, 422); `criar_app(configuracao, *, modelo=None, diretorio=None)` |
| `tests/integration/conftest.py` | Alterado | harness | `ModeloFalso` (`BaseLlm` que devolve o JSON combinado por trecho do texto) e a fixture `modelo_falso`; `abrir_api(modelo=..., diretorio=...)` |

## 5. Contratos de API

### `POST /pedidos`

| Campo | Tipo | Obrigatório | Validação | Descrição |
|---|---|---|---|---|
| `texto` | texto | sim | não vazio depois de tirar espaços | o pedido do RH em texto livre |

```json
{"texto": "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem"}
```

**201** — o objeto de cinco campos (F01):

```json
{
  "pedido_id": "3f1c…",
  "situacao": "aguardando_resposta",
  "pendencia": {"id": "8e2a…", "tipo": "dado_faltante", "mensagem": "Qual é o time de Rodrigo Salles? Times do diretório: Pagamentos, Risco, Plataforma, Dados."},
  "pedido": {"tipo": "admissao", "pessoa": "Rodrigo Salles", "time": null, "cargo": "analista-de-produto", "nivel": "pleno"},
  "acessos": {"criados": [], "revogados": []}
}
```

| Situação | HTTP | Corpo |
|---|---|---|
| texto ausente ou vazio | 422 | `{"erro": "requisição inválida", "detalhes": [...]}` |
| falha do modelo, da cota ou do diretório | 201 | o objeto com `situacao` `falhou` e `pendencia` `null` |

### `POST /pedidos/{pedido_id}/respostas`

| Campo | Tipo | Obrigatório | Validação | Descrição |
|---|---|---|---|---|
| `pendencia_id` | texto | sim | — | o `id` da pendência atual |
| `resposta` | objeto | sim | em `dado_faltante`: `{"texto": "<não vazio>"}` | a resposta do RH |

```json
{"pendencia_id": "8e2a…", "resposta": {"texto": "É do time de Dados"}}
```

**200** — o objeto de cinco campos, depois de a execução concluir ou pausar de novo.

| Situação | HTTP | Corpo |
|---|---|---|
| pedido inexistente | 404 | `{"erro": "pedido não encontrado"}` |
| sem pendência, ou `pendencia_id` diferente | 409 | `{"erro": "não existe pendência com esse id nesse pedido"}` |
| `resposta` fora do formato do tipo da pendência | 422 | `{"erro": "requisição inválida", "detalhes": [...]}` |

## 6. Modelo de dados

Sem tabela nova em `var/esteira.db` (o `RegistroPedido` da F01 guarda a projeção). A sessão do ADK
vive em `var/adk-sessoes.db`, com o esquema do `SqliteSessionService`. Estado da sessão:

| Chave | Conteúdo |
|---|---|
| `texto_original` | o texto do `POST /pedidos` |
| `conversa` | lista de `{"pergunta", "resposta"}` |
| `catalogo` | `{"times": [{"id", "nome", "gestor"}], "cargos": [{"id", "nome"}], "niveis": [...]}` lido pelo MCP |
| `pedido` | `PedidoEstruturado` atual (chaves nulas enquanto desconhecidas) |
| `pedido_conferido` | `{"tipo", "pessoa", "email", "time", "cargo", "nivel", "gestor"}` quando completo |
| `situacao` | `concluido` quando o workflow termina |

## 7. Estratégia de testes

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/unit/test_pessoas.py` | unit | `esteira/pessoas.py` |
| `tests/unit/test_leitura.py` | unit | `esteira/leitura.py` (diretório falso) |
| `tests/integration/test_diretorio.py` | integration | `esteira/diretorio.py` contra o servidor MCP real |
| `tests/integration/test_api_leitura.py` | integration | `POST /pedidos`, `POST /pedidos/{id}/respostas` (MCP real, modelo falso) |

| Função | Afirmações |
|---|---|
| `test_derivar_email_*` | "Carla Mendes" → `carla.mendes@nimbus.dev`; acentos ("Otávio Lins" → `otavio.lins@nimbus.dev`); nomes do meio ("Maria da Silva Souza" → `maria.souza@nimbus.dev`); espaços extras; apóstrofo ("Ana D'Ávila" → `ana.davila@nimbus.dev`) |
| `test_conferir_*` | completo (Carla) → conferido com e-mail e gestor; sem time → falta e "Qual é o time de Rodrigo Salles?"; time citado inexistente → "O time Jurídico não existe no diretório…"; id nulo mas citado existente ("Dados") → conferido; cargo e nível inválidos; tipo ausente; nome sem sobrenome; desligamento encontrado → e-mail do diretório; desligamento não encontrado → falta |
| `test_instrucao_do_leitor_*` | contém os ids de times, cargos e níveis do catálogo |
| `test_diretorio_*` | lista os 4 times com gestor; lista cargos e níveis; `consultar_time("Dados")` → `dados`; "Jurídico" → `None`; `consultar_colaborador("Marcos Vieira")` → e-mail; endereço fechado → `DiretorioIndisponivel` |
| `test_abrir_pedido_*` | Carla → 201, pedido exato, `concluido`; Rodrigo → 201, `aguardando_resposta`, `dado_faltante`; estado do Rodrigo sem acessos nos sistemas; Marcos → desligamento conferido |
| `test_responder_*` | "Jurídico" → 200, nova pendência com outro id, nada criado; "Dados" → `time` `dados`; id errado → 409 e nada muda; texto vazio → 422; pedido inexistente → 404; diretório fora do ar → `falhou` |
| `test_pendencia_sobrevive_ao_reinicio` | pausado, aplicação reaberta, `GET` mostra a pendência e a resposta conclui |
| `test_leitura_registra_consultas_no_log_do_diretorio` | `var/diretorio-consultas.log` ganha linhas |

Checagem com o modelo real (runtime-only, um roteiro por passada): Carla, Rodrigo com "Jurídico" e
"Dados", Marcos.
