# Contrato — F06 Desligamento

> Contrato operacional desta feature, gerado pelo `spec-writer` a partir do PRD e da spec.
> Consumido pelo `implement-feature` e pelo `evaluator`. Fonte normativa: `docs/ENUNCIADO.md`.

## Environment Contract

- Python 3.12 pelo uv 0.13, `uv sync` concluído na raiz.
- Serviços da Nimbus no ar, a partir da raiz, na configuração padrão: `uv run nimbus-sistemas` (8100)
  e `uv run nimbus-diretorio` (8765, `/mcp`); `nimbus-verificar` instalado pelo `uv sync`.
- `.env` com `GOOGLE_API_KEY` não vazia; porta 8000 livre para a checagem com o processo real.
- **Serviço com cota (Gemini):** os testes usam o modelo falso do harness e nunca chamam o Gemini.
  A avaliação exercita o modelo real **uma vez por passada**, num roteiro, com
  `GEMINI_MODELO=gemini-3.5-flash-lite`. **Orçamento por passada: até 4 chamadas** (Marcos 1,
  Priscila 1, e 2 de folga). Resposta 429/`RESOURCE_EXHAUSTED` é ambiente (PENDING).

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

required: yes — a feature remove acessos em sistemas externos a partir de um pedido em texto livre;
a garantia é que só a pessoa conferida no diretório é afetada.

> O `GATES.md` não configura `### Security review`; o passe não roda.

## Coverage Manifest

- Superfície `REV-01` (módulo) → alvos da revogação e operações de revogação com transporte falso
- Superfície `REV-02` (sistemas reais) → revogação diante das falhas reais, sem tocar outras pessoas
- Superfície `API-06` (HTTP, MCP real, modelo falso, sistemas reais) → desligamento ponta a ponta
- Superfície `LLM-05` (HTTP, modelo real) → passos 9 e 10

## Surfaces & Behaviors

### Surface: `REV-01` — `alvos_de_revogacao`, operações `revogar_*`
- Estado inicial: política em memória; `httpx.MockTransport`; `dormir` falso.
- Comportamentos:
  - [ ] times e canais de todos os blocos da política, inclusive sensíveis, sem repetição
  - [ ] cada operação remove só o da pessoa, lê antes quando o sistema permite, e conta `404` como sucesso
  - [ ] repete diante de 503/504/tempo esgotado, até 15 tentativas por padrão

### Surface: `REV-02` — `ClienteSistemas` contra a Nimbus
- Estado inicial: sistemas resetados (estado inicial com Marcos e Priscila).
- Comportamentos:
  - [ ] Marcos sem nenhum acesso; Priscila intacta; e-mail indisponível repetido até remover

### Surface: `API-06` — desligamento pela API
- Estado inicial: aplicação sobre pasta temporária, modelo falso, sistemas resetados.
- Comportamentos:
  - [ ] Marcos conclui, verificador `--desligado` 0, Priscila intacta, `revogados` exatos
  - [ ] Priscila com o e-mail indisponível 2 vezes conclui, verificador 0
  - [ ] cada chamada na trilha; limite esgotado → `falhou` com os revogados parciais

### Surface: `LLM-05` — modelo real
- Estado inicial: API real (`uv run esteira-api`), `GEMINI_MODELO=gemini-3.5-flash-lite`, sistemas
  resetados.
- Comportamentos:
  - [ ] passos 9 e 10 do fluxo do avaliador

## Observable Criteria

- [ ] `F06-C01` — Com as falhas desligadas (`{"chat": {"modo": "nenhum"}, "nuvem": {"modo": "nenhum"}}`),
      o desligamento do Marcos Vieira ("Desligamento do Marcos Vieira, último dia 30/04.") conclui e
      `uv run nimbus-verificar --pessoa marcos.vieira@nimbus.dev --desligado` sai com código 0.
      `[source: Critério "O desligamento deixa a pessoa sem nenhum acesso…" (passo 9)]`
- [ ] `F06-C02` — Depois do desligamento do Marcos, os acessos da Priscila Alencar continuam intactos
      (`GET /admin/estado?email=priscila.alencar@nimbus.dev` igual antes e depois).
      `[source: Critério "Os acessos de outras pessoas continuam intactos" (passo 9)]`
- [ ] `F06-C03` — Com `{"email": {"modo": "indisponivel", "vezes": 2}}`, o desligamento da Priscila
      Alencar ("Desligamento da Priscila Alencar.") conclui e o verificador dela, com `--desligado`, sai
      com código 0. `[source: Critério "Com um sistema fora do ar, o desligamento ainda conclui sem sobra" (passo 10)]`
- [ ] `F06-C04` — `acessos.revogados` identifica sistema e recurso de cada acesso removido
      (`"email:marcos.vieira@nimbus.dev"`, `"github:pagamentos"`, `"chat:geral"`, …), e `criados` fica
      `[]`. `[source: Contrato da API]`
- [ ] `F06-C05` — Cada chamada da revogação aparece na trilha como `chamada_sistema` com o resultado
      (`removido`, `nao_encontrado`, `consultado`, `falha`); um sistema indisponível além do limite leva
      o pedido a `falhou` com `acessos.revogados` mostrando o que foi removido. `[source: Requisito 7]`; Decisão (PRD F06).
- [ ] `F06-C06` — Com o modelo real (`gemini-3.5-flash-lite`), os passos 9 e 10 passam pelo processo real
      da API. `[source: Passos 9 e 10]`

## Test-suite hint

| Superfície / comportamento | Suíte |
|---|---|
| `REV-01` | unit |
| `REV-02` | integration |
| `API-06` | integration |
| `LLM-05` | runtime-only (modelo real, um roteiro por passada) |
