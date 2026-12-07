# Contrato — F02 Leitura do pedido

> Contrato operacional desta feature, gerado pelo `spec-writer` a partir do PRD e da spec.
> Consumido pelo `implement-feature` e pelo `evaluator`. Fonte normativa: `docs/ENUNCIADO.md`.

## Environment Contract

- Python 3.12 pelo uv 0.13, `uv sync` concluído na raiz.
- Serviços da Nimbus no ar, a partir da raiz: `uv run nimbus-sistemas` (8100) e
  `uv run nimbus-diretorio` (8765, `/mcp`).
- `.env` com `GOOGLE_API_KEY` não vazia; porta 8000 livre para a checagem com o processo real.
- **Serviço com cota (Gemini):** os testes usam o modelo falso do harness e nunca chamam o Gemini.
  A avaliação exercita o modelo real **uma vez por passada**, num roteiro, com
  `GEMINI_MODELO=gemini-3.5-flash-lite` (modelo de desenvolvimento, para preservar a cota do
  `gemini-3.1-flash-lite` da entrega). **Orçamento por passada: até 6 chamadas** (Carla 1, Rodrigo 3,
  Marcos 1, e 1 de folga para uma saída inválida repetida). Resposta 429/`RESOURCE_EXHAUSTED` é
  ambiente (PENDING).

## Quality Gates

- [ ] `protegidos`
- [ ] `segredos`
- [ ] `adk-fixado`
- [ ] `lock`
- [ ] `fronteiras` — em especial: nenhum arquivo lê o diretório direto; ele só passa pelo MCP
- [ ] `lint`
- [ ] `typecheck`
- [ ] `unit`
- [ ] `integration`

## Security review

required: yes — a feature cria rotas alcançáveis de fora (`POST /pedidos`,
`POST /pedidos/{pedido_id}/respostas`) que recebem texto livre e o entregam a um modelo.

> O `GATES.md` não configura `### Security review`; o passe não roda. O texto do RH nunca decide
> acesso: o agente só devolve os campos do pedido, e a lista de acessos é da política (F04).

## Coverage Manifest

- Superfície `PES-01` (módulo) → regra do e-mail
- Superfície `LEI-01` (módulo) → conferência e perguntas, com diretório falso
- Superfície `DIR-01` (módulo, MCP real) → cliente do diretório
- Superfície `API-02` (HTTP, MCP real, modelo falso) → abrir pedido, responder, erros, reinício
- Superfície `LLM-01` (HTTP, modelo real) → leitura dos pedidos do fluxo do avaliador pelo Gemini

## Surfaces & Behaviors

### Surface: `PES-01` — `esteira/pessoas.py`
- Estado inicial: nenhum.
- Comportamentos:
  - [ ] primeiro nome + último sobrenome, minúsculas, sem acentos, ponto, `@nimbus.dev`
  - [ ] nome sem sobrenome é reconhecido como incompleto

### Surface: `LEI-01` — `esteira/leitura.py`
- Estado inicial: catálogo do diretório (4 times, 3 cargos, 3 níveis) e diretório falso.
- Comportamentos:
  - [ ] pedido completo → conferido com e-mail e gestor do time
  - [ ] dado ausente → falta e pergunta pelo dado
  - [ ] dado inexistente no diretório → falta e pergunta que diz que ele não existe
  - [ ] id do modelo nulo com termo citado existente → conferido pelo diretório
  - [ ] desligamento: pessoa encontrada → e-mail do diretório; não encontrada → falta

### Surface: `DIR-01` — `esteira/diretorio.py`
- Estado inicial: servidor MCP no ar.
- Comportamentos:
  - [ ] lista times (com gestor), cargos e níveis
  - [ ] consulta time por nome ou id; inexistente → nada
  - [ ] consulta colaborador; servidor fora do ar → `DiretorioIndisponivel`

### Surface: `API-02` — rotas de pedido
- Estado inicial: aplicação sobre pasta temporária, modelo falso, sistemas resetados.
- Comportamentos:
  - [ ] `POST /pedidos` completo → 201, cinco campos, pedido conferido
  - [ ] sem time → 201, `aguardando_resposta`, `dado_faltante`; nada criado nos sistemas
  - [ ] resposta com time inexistente → 200, nova pendência; resposta válida → completa
  - [ ] 404, 409, 422 nas respostas; diretório fora do ar → `falhou`
  - [ ] pendência sobrevive ao reinício da aplicação
  - [ ] consultas registradas em `var/diretorio-consultas.log`

### Surface: `LLM-01` — modelo real
- Estado inicial: API real (`uv run esteira-api`), `GEMINI_MODELO=gemini-3.5-flash-lite`.
- Comportamentos:
  - [ ] Carla, Rodrigo (com "Jurídico" e "Dados") e Marcos lidos com os ids exatos

## Observable Criteria

- [ ] `F02-C01` — `POST /pedidos` com "Admissão da Carla Mendes, engenheira de software plena no time
      de Risco, início em 10/03." responde `201` com os cinco campos e `pedido` igual a
      `{"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco", "cargo": "engenheiro-de-software",
      "nivel": "pleno"}`. `[source: Critério "Um pedido completo vira pedido estruturado…" (passo 2); Contrato da API]`
- [ ] `F02-C02` — "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."
      responde `201` com `situacao` `aguardando_resposta` e `pendencia` do `tipo` `dado_faltante`, com
      `id` e `mensagem`. `[source: Critério "Um pedido sem o time gera pendência…" (passo 3)]`
- [ ] `F02-C03` — Enquanto o pedido do Rodrigo espera, `GET /admin/estado?email=rodrigo.salles@nimbus.dev`
      não traz nenhum acesso. `[source: Passo 3]`
- [ ] `F02-C04` — "É do time Jurídico" mantém `aguardando_resposta` com uma nova pendência
      `dado_faltante` (outro `id`), e nada é criado. `[source: Critério "Um time que não existe no diretório gera nova pergunta…" (passo 4)]`
- [ ] `F02-C05` — "É do time de Dados" completa o pedido com `time` `dados`. `[source: Passo 4]`
- [ ] `F02-C06` — "Desligamento do Marcos Vieira, último dia 30/04." vira `tipo` `desligamento`,
      `pessoa` "Marcos Vieira", com a pessoa conferida pelo MCP (`consultar_colaborador`).
      `[source: Requisito 1; Passo 9]`
- [ ] `F02-C07` — A leitura gera consultas em `var/diretorio-consultas.log`. `[source: Critério "As consultas ao diretório aparecem…" (passo 11)]`
- [ ] `F02-C08` — Nenhum arquivo da solução lê `dados/diretorio.json` (gate `fronteiras`).
      `[source: Critério "O diretório é consultado pelo MCP…" (passo 12)]`
- [ ] `F02-C09` — `POST /pedidos/{pedido_id}/respostas` com `pendencia_id` que não é o da pendência
      atual responde `409` e nada muda. `[source: Contrato da API]`
- [ ] `F02-C10` — E-mail derivado pela regra: "Carla Mendes" → `carla.mendes@nimbus.dev`, sem acentos e
      em minúsculas. `[source: Regra de negócio 3]`
- [ ] `F02-C11` — Com o servidor MCP fora do ar, o pedido vai a `falhou` e nada é criado. Decisão (PRD F02).
- [ ] `F02-C12` — Resposta com `texto` vazio → `422`, pendência inalterada; pedido inexistente em
      `POST …/respostas` → `404`. Decisão (PRD F02); `[source: Contrato da API]`
- [ ] `F02-C13` — Uma pendência `dado_faltante` aberta sobrevive ao reinício da aplicação e a
      resposta depois dele continua o pedido. `[source: Requisito 3]`
- [ ] `F02-C14` — Com o modelo real (`gemini-3.5-flash-lite`), os pedidos da Carla, do Rodrigo (com
      "Jurídico" e "Dados") e do Marcos produzem os ids exatos acima. `[source: Passos 2, 3, 4 e 9]`

## Test-suite hint

| Superfície / comportamento | Suíte |
|---|---|
| `PES-01` | unit |
| `LEI-01` | unit |
| `DIR-01` | integration |
| `API-02` | integration |
| `LLM-01` | runtime-only (modelo real, um roteiro por passada) |
