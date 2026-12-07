# Contrato — F03 Trilha de auditoria

> Contrato operacional desta feature, gerado pelo `spec-writer` a partir do PRD e da spec.
> Consumido pelo `implement-feature` e pelo `evaluator`. Fonte normativa: `docs/ENUNCIADO.md`.

## Environment Contract

- Python 3.12 pelo uv 0.13, `uv sync` concluído na raiz.
- Serviços da Nimbus no ar, a partir da raiz: `uv run nimbus-sistemas` (8100) e
  `uv run nimbus-diretorio` (8765, `/mcp`).
- `.env` com `GOOGLE_API_KEY` não vazia; porta 8000 livre para a checagem com o processo real.
- **Serviço com cota (Gemini):** os testes usam o modelo falso do harness e nunca chamam o Gemini.
  A avaliação exercita o modelo real **uma vez por passada**, num roteiro, com
  `GEMINI_MODELO=gemini-3.5-flash-lite`. **Orçamento por passada: até 4 chamadas** (Rodrigo 2:
  a leitura inicial e a leitura depois de "Dados"; Carla 1; 1 de folga). Resposta
  429/`RESOURCE_EXHAUSTED` é ambiente (PENDING).

## Quality Gates

- [ ] `protegidos`
- [ ] `segredos`
- [ ] `adk-fixado`
- [ ] `lock`
- [ ] `fronteiras`
- [ ] `lint`
- [ ] `typecheck`
- [ ] `unit`
- [ ] `integration`

## Security review

required: yes — a feature cria uma rota alcançável de fora (`GET /pedidos/{pedido_id}/trilha`) que
devolve dados gravados a partir de texto livre e de mensagens de erro de bibliotecas.

> O `GATES.md` não configura `### Security review`; o passe não roda. A garantia de não expor a
> chave da API é coberta pelo critério F03-C06 e pela máscara em `esteira/trilha.py`.

## Coverage Manifest

- Superfície `TRI-01` (módulo) → máscara de segredos, registro e plugin, com armazenamento falso
- Superfície `TRI-02` (SQLite real) → tabela da trilha: ordem, chave repetida, etapa válida, reabertura
- Superfície `API-03` (HTTP, MCP real, modelo falso) → consulta da trilha pelo fluxo real, reinício
- Superfície `LLM-02` (HTTP, modelo real) → trilha do Rodrigo com reinício real da API

## Surfaces & Behaviors

### Surface: `TRI-01` — `esteira/trilha.py`
- Estado inicial: armazenamento falso que guarda o que recebe; nenhum segredo além do configurado.
- Comportamentos:
  - [ ] a chave configurada e trechos no formato de chave do Google viram `***` no detalhe
  - [ ] o registro sem chave recebe uma chave nova; falha ao gravar vai para o log e não propaga
  - [ ] o plugin registra texto recebido, pausas (`pergunta_rh`, `aprovacao_solicitada`) e respostas
        (`resposta_rh`, `decisao_gestor`) com chaves estáveis; outros eventos não registram

### Surface: `TRI-02` — tabela `trilha` em `esteira/armazenamento.py`
- Estado inicial: banco do teste numa pasta temporária, com um pedido gravado.
- Comportamentos:
  - [ ] entradas devolvidas na ordem de gravação, com horário ISO 8601 com fuso
  - [ ] chave repetida no mesmo pedido é ignorada
  - [ ] etapa fora da lista fechada é recusada
  - [ ] a trilha sobrevive à reabertura do banco

### Surface: `API-03` — `GET /pedidos/{pedido_id}/trilha`
- Estado inicial: aplicação sobre pasta temporária, modelo falso, sistemas resetados.
- Comportamentos:
  - [ ] pedido inexistente → `404`
  - [ ] pedido completo → etapas em ordem com o pedido estruturado exato
  - [ ] perguntas e respostas do RH em ordem
  - [ ] reinício no meio: a trilha volta igual, e a retomada não repete entradas
  - [ ] falha do pedido → `pedido_falhou`
  - [ ] nenhuma entrada contém a chave da API

### Surface: `LLM-02` — modelo real
- Estado inicial: API real (`uv run esteira-api`), `GEMINI_MODELO=gemini-3.5-flash-lite`.
- Comportamentos:
  - [ ] o pedido do Rodrigo, com "Dados" respondido depois de um reinício real, tem trilha completa e
        sem entradas repetidas

## Observable Criteria

- [ ] `F03-C01` — `GET /pedidos/{pedido_id}/trilha` responde `200` com uma lista JSON em ordem, cada item
      com `horario` (ISO 8601 com fuso), `etapa` e `detalhe`; para um pedido inexistente, `404` com
      `{"erro": "pedido não encontrado"}`. `[source: Contrato da API]`
- [ ] `F03-C02` — A trilha da Carla ("Admissão da Carla Mendes, engenheira de software plena no time de
      Risco, início em 10/03.") traz `pedido_estruturado` com detalhe
      `{"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco", "cargo": "engenheiro-de-software",
      "nivel": "pleno"}`, depois de `pedido_recebido` e `diretorio_consultado`, e termina em
      `pedido_concluido`. `[source: Critério "A trilha traz o pedido estruturado…" (passo 11)]`
- [ ] `F03-C03` — A trilha do Rodrigo, com "É do time Jurídico" e "É do time de Dados", traz duas
      `pergunta_rh` (com a `mensagem` de cada pendência) e duas `resposta_rh` (com o texto de cada
      resposta), em ordem e com os ids das pendências. `[source: Requisito 7]`
- [ ] `F03-C04` — Depois de reiniciar a API com o pedido do Rodrigo pendente, a trilha é devolvida
      igual; depois da resposta, ela contém a anterior como prefixo, e nenhuma chave aparece duas vezes
      (nenhuma `pergunta_rh` ou `resposta_rh` com o mesmo `pendencia_id` repetida). `[source: Critério
      "A trilha continua disponível depois do reinício…" (passos 7 e 11)]`
- [ ] `F03-C05` — A pausa de aprovação e a resposta a ela viram `aprovacao_solicitada` (com gestor e
      acessos) e `decisao_gestor` (com `aprovado`). Decisão (PRD F03); coberto no módulo até a F05 criar a
      pausa. `[source: Requisito 7]`
- [ ] `F03-C06` — Nenhuma entrada da trilha contém a chave da API: o valor configurado e trechos no
      formato de chave do Google viram `***`. Decisão (PRD F03).
- [ ] `F03-C07` — Com o servidor MCP fora do ar, a trilha do pedido termina em `pedido_falhou`, com a
      classe do erro. Decisão (PRD F03).
- [ ] `F03-C08` — A trilha fica em `var/esteira.db` (tabela `trilha`): uma chave repetida no mesmo pedido
      não cria outra entrada, e a lista sobrevive à reabertura do banco. Cross-feature (PRD).
- [ ] `F03-C09` — Com o modelo real (`gemini-3.5-flash-lite`) e um reinício real da API com o Rodrigo
      pendente, a trilha do Rodrigo traz `pedido_recebido`, `pergunta_rh`, `resposta_rh`,
      `pedido_estruturado` com `time` `dados` e `pedido_concluido`, sem entrada repetida.
      `[source: Passos 7 e 11]`

## Test-suite hint

| Superfície / comportamento | Suíte |
|---|---|
| `TRI-01` | unit |
| `TRI-02` | integration |
| `API-03` | integration |
| `LLM-02` | runtime-only (modelo real, um roteiro por passada) |
