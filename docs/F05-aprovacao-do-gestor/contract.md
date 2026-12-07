# Contrato — F05 Aprovação do gestor

> Contrato operacional desta feature, gerado pelo `spec-writer` a partir do PRD e da spec.
> Consumido pelo `implement-feature` e pelo `evaluator`. Fonte normativa: `docs/ENUNCIADO.md`.

## Environment Contract

- Python 3.12 pelo uv 0.13, `uv sync` concluído na raiz.
- Serviços da Nimbus no ar, a partir da raiz, na configuração padrão: `uv run nimbus-sistemas` (8100)
  e `uv run nimbus-diretorio` (8765, `/mcp`); `nimbus-verificar` instalado pelo `uv sync`.
- `.env` com `GOOGLE_API_KEY` não vazia; porta 8000 livre para a checagem com o processo real.
- **Serviço com cota (Gemini):** os testes usam o modelo falso do harness e nunca chamam o Gemini.
  A avaliação exercita o modelo real **uma vez por passada**, num roteiro, com
  `GEMINI_MODELO=gemini-3.5-flash-lite`. **Orçamento por passada: até 4 chamadas** (Beatriz 1,
  Tiago 1, e 2 de folga). Resposta 429/`RESOURCE_EXHAUSTED` é ambiente (PENDING).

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

required: yes — a feature decide a criação de acessos sensíveis a partir de uma resposta recebida
pela API.

> O `GATES.md` não configura `### Security review`; o passe não roda. O enunciado põe a autenticação
> fora de escopo ("a resposta do gestor chega pela mesma rota"); a garantia é que o sensível só é
> criado depois de uma resposta `{"aprovado": true}` à pendência aberta, uma vez só.

## Coverage Manifest

- Superfície `APR-01` (módulo) → mensagem, payload e formato da resposta
- Superfície `API-05` (HTTP, MCP real, modelo falso, sistemas reais) → aprovação ponta a ponta
- Superfície `LLM-04` (HTTP, modelo real, processo real) → passos 5, 6 e 7

## Surfaces & Behaviors

### Surface: `APR-01` — `esteira/aprovacao.py`, `RespostaAprovacao`
- Estado inicial: nenhum.
- Comportamentos:
  - [ ] mensagem com o gestor, a pessoa e os acessos; payload com tipo, gestor e acessos
  - [ ] resposta só com `aprovado` booleano

### Surface: `API-05` — aprovação pela API
- Estado inicial: aplicação sobre pasta temporária, modelo falso, sistemas resetados.
- Comportamentos:
  - [ ] Beatriz: pendência `aprovacao` com Sofia Arantes; comuns criados, sensíveis não
  - [ ] recusa conclui sem os sensíveis; verificador `--sem-sensiveis` 0
  - [ ] Tiago: pendência sobrevive ao reinício; aprovação cria os sensíveis; verificador 0
  - [ ] resposta repetida → 409 e nada muda; `aprovado` inválido → 422 e pendência mantida
  - [ ] trilha com `aprovacao_solicitada` e `decisao_gestor`
  - [ ] perfil sem sensível não gera pendência

### Surface: `LLM-04` — modelo real
- Estado inicial: API real (`uv run esteira-api`), `GEMINI_MODELO=gemini-3.5-flash-lite`, sistemas
  resetados.
- Comportamentos:
  - [ ] passos 5, 6 e 7, com o encerramento e a nova subida do processo da API

## Observable Criteria

- [ ] `F05-C01` — A admissão da Beatriz Nunes ("Admissão da Beatriz Nunes, engenheira de software sênior
      no time de Plataforma, entra dia 01/04.") responde `201` com `situacao` `aguardando_resposta` e
      pendência do `tipo` `aprovacao`. `[source: Critério "Perfil com acesso sensível fica aguardando o gestor…" (passo 5)]`
- [ ] `F05-C02` — A pendência identifica Sofia Arantes como gestora (`gestor`
      `{"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"}`) e lista os acessos
      sensíveis em questão (`["github:infraestrutura", "nuvem:deploy-producao"]`).
      `[source: Critério "A pendência de aprovação identifica o gestor do time" (passo 5)]`
- [ ] `F05-C03` — Nesse momento os acessos não sensíveis da Beatriz já existem
      (`GET /admin/estado?email=beatriz.nunes@nimbus.dev`), e `infraestrutura` no GitHub e
      `deploy-producao` na nuvem ainda não. `[source: Passo 5]`
- [ ] `F05-C04` — Com `{"aprovado": false}`, o pedido conclui e `uv run nimbus-verificar --pessoa
      beatriz.nunes@nimbus.dev --time plataforma --cargo engenheiro-de-software --nivel senior
      --sem-sensiveis` sai com código 0. `[source: Critério "Recusa conclui o pedido sem os sensíveis…" (passo 6)]`
- [ ] `F05-C05` — Com a pendência do Tiago Prado ("Admissão do Tiago Prado, engenheiro de software sênior
      no time de Plataforma.") aberta, a API é parada com Ctrl+C e sobe de novo com o mesmo comando, e
      `GET /pedidos/{pedido_id}` ainda mostra a pendência. `[source: Critério "A pendência sobrevive ao reinício da API…" (passo 7)]`
- [ ] `F05-C06` — Depois do reinício, `{"aprovado": true}` conclui o pedido e o verificador do Tiago, sem
      a flag, sai com código 0. `[source: Passo 7]`
- [ ] `F05-C07` — A mesma resposta enviada de novo recebe `409` e nada muda (pedido e registro dos
      sistemas iguais). `[source: Critério "Responder de novo a mesma pendência recebe 409…" (passo 7)]`
- [ ] `F05-C08` — A trilha do Tiago traz a decisão do gestor (`decisao_gestor` com `aprovado` `true`),
      precedida de `aprovacao_solicitada`, e as chamadas que criaram os sensíveis. `[source: Passo 11]`
- [ ] `F05-C09` — Uma resposta de aprovação sem `aprovado` booleano recebe `422` e a pendência continua;
      um perfil sem sensível (Carla) não gera pendência. Decisão (PRD F05).
- [ ] `F05-C10` — Com o modelo real (`gemini-3.5-flash-lite`), os passos 5, 6 e 7 passam pelo processo
      real da API, com o encerramento e a nova subida do processo. `[source: Passos 5, 6 e 7]`

## Test-suite hint

| Superfície / comportamento | Suíte |
|---|---|
| `APR-01` | unit |
| `API-05` | integration |
| `LLM-04` | runtime-only (modelo real, um roteiro por passada) |
