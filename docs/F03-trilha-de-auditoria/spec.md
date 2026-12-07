# Spec — F03. Trilha de auditoria

Complexidade: **medium** (uma tabela nova, um plugin do ADK, registros nos nós de código, uma rota
nova, deduplicação na retomada).

## 1. Visão técnica

**O quê.** Cada pedido ganha uma trilha de auditoria: uma lista em ordem de entradas
`{"horario", "etapa", "detalhe"}` gravada no mesmo banco dos pedidos (`var/esteira.db`) e
consultada por `GET /pedidos/{pedido_id}/trilha`. A trilha é alimentada por dois caminhos:

- um **plugin do ADK** (`BasePlugin`) registra o que passa pelo `Runner`: o texto recebido, cada
  pausa (`adk_request_input`: pergunta ao RH ou pedido de aprovação) e cada resposta humana
  (resposta do RH ou decisão do gestor);
- os **nós de código** do workflow registram o que só eles sabem: o catálogo e a conferência no
  diretório, o pedido estruturado já conferido e o fim do pedido. A F04 usa o mesmo registro para
  os acessos calculados e cada chamada aos sistemas.

**Por quê.** Requisito 7 do enunciado: "Toda mudança de acesso precisa se explicar depois. Cada
pedido tem uma trilha consultável pela API com o pedido estruturado que o agente extraiu, as
perguntas feitas ao RH e as respostas recebidas, a decisão do gestor quando houve, e cada chamada
aos sistemas com o resultado. A trilha continua disponível depois de reiniciar a API." A dica final
avisa que "a saída de um agente não chega ao plugin como saída de nó": por isso o pedido
estruturado entra pela saída do nó de código que o confere, não pelo evento do agente.

**Escopo.**

Incluído:
- tabela `trilha` em `var/esteira.db`, com chave estável por entrada e inserção que ignora repetição;
- `Trilha` (registro com máscara de segredos) e `PluginTrilha` (plugin do ADK) em `esteira/trilha.py`;
- registros dos nós de código existentes (`consultar_diretorio`, `conferir_pedido`, `concluir`) e o
  registro de `pedido_falhou` pela execução;
- o mapeamento do plugin para as pausas de aprovação (`aprovacao_solicitada`) e as decisões do gestor
  (`decisao_gestor`), pelo `tipo` do `payload` da pausa — usado quando a F05 criar essa pausa;
- a rota `GET /pedidos/{pedido_id}/trilha`.

Fora: os registros `acessos_calculados` e `chamada_sistema` são escritos pela F04 (e usados pela F05
e pela F06) com o registro que esta feature fornece.

Entrada (Consome, PRD): armazenamento persistente (F01); pedido estruturado e conferido, perguntas e
respostas (F02). Saída (Fornece, PRD): o registro de etapas (`Trilha.registrar`), usado pela F04, F05
e F06, e a consulta da trilha pela API, usada pela F07 (passo 11).

## 2. Impacto na arquitetura

| Componente | Arquivo |
|---|---|
| Modelo da entrada e lista fechada de etapas | `esteira/modelos.py` (alterado) |
| Tabela `trilha`, gravação e leitura | `esteira/armazenamento.py` (alterado) |
| Registro com máscara de segredos e plugin do ADK | `esteira/trilha.py` (novo) |
| Registros dos nós de código | `esteira/fluxo.py` (alterado) |
| Registro de `pedido_falhou` | `esteira/execucao.py` (alterado) |
| Plugin no `App`, rota da trilha | `esteira/api.py` (alterado) |

```mermaid
graph TD
    RH["RH: POST /pedidos, POST .../respostas"] --> API["esteira/api.py"]
    SEG["Segurança: GET /pedidos/{id}/trilha"] --> API
    API --> EX["Esteira (execucao.py)"]
    EX --> RUN["Runner + App(plugins=[PluginTrilha])"]
    RUN --> PL["PluginTrilha: pedido_recebido, pergunta_rh, resposta_rh, aprovacao_solicitada, decisao_gestor"]
    RUN --> WF["Workflow: nós de código"]
    WF --> TR["Trilha.registrar: diretorio_consultado, pedido_estruturado, pedido_concluido (F04: acessos_calculados, chamada_sistema)"]
    PL --> TR
    EX --> TR2["Trilha.registrar: pedido_falhou"]
    TR --> DB["var/esteira.db (tabela trilha)"]
    TR2 --> DB
    API --> DB
```

## 3. Decisões técnicas

| Decisão | Escolha | Alternativa | Motivo |
|---|---|---|---|
| Onde fica a trilha | tabela `trilha` em `var/esteira.db`, ao lado de `pedidos` | ler os eventos da sessão do ADK | o PRD (cross-feature) põe a trilha no armazenamento de F01; a ordem e o formato ficam sob controle da esteira, e o reinício não depende do formato interno do ADK |
| Quem alimenta | plugin para mensagens e pausas; nós de código para o que eles decidem | só o plugin | dica do enunciado: a saída do agente não chega ao plugin como saída de nó |
| Repetição na retomada | cada entrada tem uma `chave`; `UNIQUE (pedido_id, chave)` e `INSERT OR IGNORE` | filtrar em memória | o ADK reapresenta eventos já ocorridos ao plugin quando retoma; a chave estável os ignora mesmo depois de um reinício |
| Chaves do plugin | `recebido` (texto inicial), `pausa:<id da pendência>`, `resposta:<id da pendência>` | número de sequência | o id da pendência é o mesmo no evento original e no reapresentado |
| Chaves dos nós de código | uma chave nova por registro (uuid) | caminho do nó | nós concluídos não reexecutam na retomada (comprovado no protótipo); um nó que roda de novo por repetição faz de novo o que registra, e a trilha deve mostrar cada tentativa |
| Pausa de aprovação × pergunta | pelo `tipo` do `payload` da pausa (`aprovacao` → `aprovacao_solicitada`; resposta a ela → `decisao_gestor`); o tipo da resposta é lido da pausa correspondente nos eventos da sessão | pelo formato da resposta | o `payload` já carrega o tipo (F02); a resposta não basta (um texto poderia ter a chave `aprovado`) |
| Segredos | `Trilha.registrar` troca por `***` o valor de cada segredo configurado (a chave da API) e qualquer trecho no formato de chave do Google (`AIza…`, `AQ.…`) em todo texto do detalhe | confiar que nada sensível chega | o detalhe pode carregar mensagens de erro de bibliotecas; a garantia vale em um ponto só |
| Falha ao gravar uma entrada | o erro vai para o log e o pedido segue | falhar o pedido | o PRD decide assim; o banco é o mesmo dos pedidos, então uma falha de disco também impede a projeção e o pedido vai a `falhou` |
| Horário | o relógio do `Armazenamento` (ISO 8601 com fuso, milissegundos) | horário do evento do ADK | o mesmo formato de `criado_em`; ordem pela sequência de gravação, não pelo horário |
| Corpo da rota | lista JSON (array) de entradas | objeto com uma chave `trilha` | o enunciado: "200 lista em ordem, cada item com horário, etapa e detalhe" |

- Decisão: `diretorio_consultado` aparece duas vezes num pedido completo: `{"consulta":
  "catalogo", "times": [...], "cargos": [...], "niveis": [...]}` quando o catálogo é lido, e
  `{"consulta": "conferencia", "tipo", "pessoa", "email", "time", "cargo", "nivel", "gestor"}` (sem as
  chaves nulas) quando a conferência termina.
- Decisão: `pedido_estruturado` tem como detalhe exatamente os cinco campos do pedido conferido
  (`tipo`, `pessoa`, `time`, `cargo`, `nivel`), como no objeto da API. É registrado uma vez, quando o
  pedido fica completo; as rodadas incompletas aparecem como `pergunta_rh`.
- Decisão: `pergunta_rh` tem `{"pendencia_id", "mensagem"}`; `resposta_rh` tem `{"pendencia_id",
  "resposta": {"texto"}}`; `aprovacao_solicitada` tem `{"pendencia_id", "mensagem", "gestor",
  "acessos"}`; `decisao_gestor` tem `{"pendencia_id", "aprovado"}`.
- Decisão: `pedido_recebido` tem `{"texto"}`; `pedido_concluido` tem `{"situacao": "concluido"}`;
  `pedido_falhou` tem `{"erro": "<classe da exceção>", "mensagem": "<texto, mascarado>"}`.
- Decisão: a lista fechada de etapas é a do PRD (11), validada no modelo e no `CHECK` da tabela.

## 4. Componentes

| Arquivo | Novo/alterado | Responsabilidade | Conteúdo |
|---|---|---|---|
| `esteira/modelos.py` | Alterado | contrato | `Etapa` (Literal com as 11 etapas) e `EntradaTrilha(horario, etapa, detalhe)` |
| `esteira/armazenamento.py` | Alterado | persistência | tabela `trilha`; `registrar_etapa(pedido_id, etapa, detalhe, *, chave) -> bool` (falso quando a chave já existia); `listar_trilha(pedido_id) -> list[EntradaTrilha]` em ordem de gravação |
| `esteira/trilha.py` | Novo | registro e plugin | `mascarar(valor, segredos)`; `Trilha(armazenamento, segredos)` com `registrar(pedido_id, etapa, detalhe, *, chave=None)` (máscara, chave nova quando ausente, erro só no log); `PluginTrilha(trilha)` com `on_user_message_callback` e `on_event_callback` |
| `esteira/fluxo.py` | Alterado | workflow | `criar_fluxo(diretorio, modelo, trilha)`; `consultar_diretorio`, `conferir_pedido` e `concluir` registram suas etapas com o id da sessão (`ctx.session.id`, que é o id do pedido) |
| `esteira/execucao.py` | Alterado | execução | registra `pedido_falhou` quando a execução lança exceção ou termina sem concluir nem pausar |
| `esteira/api.py` | Alterado | rotas | `Trilha` e `PluginTrilha` montados no ciclo de vida, com a chave da API como segredo; `App(..., plugins=[plugin])`; `GET /pedidos/{pedido_id}/trilha` |

## 5. Contratos de API

### `GET /pedidos/{pedido_id}/trilha`

**200** — a lista em ordem de gravação. Exemplo (Rodrigo, depois de "Jurídico" e "Dados"):

```json
[
  {"horario": "2026-12-07T09:00:00.120-03:00", "etapa": "pedido_recebido",
   "detalhe": {"texto": "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."}},
  {"horario": "…", "etapa": "diretorio_consultado",
   "detalhe": {"consulta": "catalogo", "times": ["pagamentos", "risco", "plataforma", "dados"],
               "cargos": ["engenheiro-de-software", "engenheiro-de-dados", "analista-de-produto"], "niveis": ["junior", "pleno", "senior"]}},
  {"horario": "…", "etapa": "pergunta_rh",
   "detalhe": {"pendencia_id": "8e2a…", "mensagem": "Qual é o time de Rodrigo Salles? Times do diretório: Pagamentos, Risco, Plataforma, Dados."}},
  {"horario": "…", "etapa": "resposta_rh", "detalhe": {"pendencia_id": "8e2a…", "resposta": {"texto": "É do time Jurídico"}}},
  {"horario": "…", "etapa": "pergunta_rh", "detalhe": {"pendencia_id": "77b0…", "mensagem": "O time Jurídico não existe no diretório. …"}},
  {"horario": "…", "etapa": "resposta_rh", "detalhe": {"pendencia_id": "77b0…", "resposta": {"texto": "É do time de Dados"}}},
  {"horario": "…", "etapa": "diretorio_consultado",
   "detalhe": {"consulta": "conferencia", "tipo": "admissao", "pessoa": "Rodrigo Salles", "email": "rodrigo.salles@nimbus.dev",
               "time": "dados", "cargo": "analista-de-produto", "nivel": "pleno",
               "gestor": {"id": "g4", "nome": "Caio Ferraz", "email": "caio.ferraz@nimbus.dev"}}},
  {"horario": "…", "etapa": "pedido_estruturado",
   "detalhe": {"tipo": "admissao", "pessoa": "Rodrigo Salles", "time": "dados", "cargo": "analista-de-produto", "nivel": "pleno"}},
  {"horario": "…", "etapa": "pedido_concluido", "detalhe": {"situacao": "concluido"}}
]
```

| Situação | HTTP | Corpo |
|---|---|---|
| pedido inexistente | 404 | `{"erro": "pedido não encontrado"}` |
| pedido sem nenhuma entrada (gravado fora do fluxo) | 200 | `[]` |

## 6. Modelo de dados

```sql
CREATE TABLE IF NOT EXISTS trilha (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id TEXT NOT NULL REFERENCES pedidos(id),
    chave TEXT NOT NULL,
    horario TEXT NOT NULL,
    etapa TEXT NOT NULL CHECK (etapa IN ('pedido_recebido', 'diretorio_consultado',
        'pedido_estruturado', 'pergunta_rh', 'resposta_rh', 'acessos_calculados',
        'aprovacao_solicitada', 'decisao_gestor', 'chamada_sistema', 'pedido_concluido',
        'pedido_falhou')),
    detalhe TEXT NOT NULL,
    UNIQUE (pedido_id, chave)
);
```

A ordem da trilha é `seq`. A tabela é criada pelo mesmo `ESQUEMA` da F01 (`CREATE TABLE IF NOT
EXISTS`), então um banco antigo ganha a tabela ao abrir.

## 7. Estratégia de testes

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/unit/test_trilha.py` | unit | `esteira/trilha.py` (armazenamento falso no ponto de troca) |
| `tests/integration/test_armazenamento.py` | integration | `registrar_etapa` e `listar_trilha` sobre SQLite real |
| `tests/integration/test_api_trilha.py` | integration | `GET /pedidos/{pedido_id}/trilha` pelo fluxo real (MCP real, modelo falso) |

| Função | Afirmações |
|---|---|
| `test_mascarar_*` | o valor da chave configurada vira `***` em textos aninhados (dicionário, lista); trechos `AIza…` e `AQ.…` viram `***`; o resto não muda |
| `test_registrar_*` | chave nova quando ausente; detalhe mascarado antes de gravar; falha do armazenamento só no log |
| `test_plugin_*` | texto inicial → `pedido_recebido` com chave `recebido`; pausa `dado_faltante` → `pergunta_rh` com chave `pausa:<id>`; pausa `aprovacao` → `aprovacao_solicitada` com gestor e acessos; resposta a `dado_faltante` → `resposta_rh`; resposta a `aprovacao` → `decisao_gestor`; outros eventos não registram; evento reapresentado usa a mesma chave |
| `test_registrar_etapa_*` / `test_listar_trilha_*` | ordem de gravação; chave repetida ignorada (devolve falso); etapa fora da lista recusada; sobrevive à reabertura |
| `test_trilha_*` | 404 para pedido inexistente; Carla: etapas em ordem e `pedido_estruturado` exato; Rodrigo com "Jurídico" e "Dados": perguntas e respostas em ordem; reinício no meio: a mesma lista, sem repetição, e a retomada acrescenta só o que é novo; diretório fora do ar → `pedido_falhou`; nenhuma entrada contém a chave configurada; horários ISO 8601 com fuso |

Checagem com o modelo real (runtime-only, um roteiro por passada): pedido do Rodrigo com "Dados"
respondido depois de um reinício real da API; a trilha mostra as etapas e nenhuma entrada repetida.
