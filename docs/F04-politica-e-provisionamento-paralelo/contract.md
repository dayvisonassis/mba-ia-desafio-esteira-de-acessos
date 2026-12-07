# Contrato — F04 Política e provisionamento paralelo

> Contrato operacional desta feature, gerado pelo `spec-writer` a partir do PRD e da spec.
> Consumido pelo `implement-feature` e pelo `evaluator`. Fonte normativa: `docs/ENUNCIADO.md`.

## Environment Contract

- Python 3.12 pelo uv 0.13, `uv sync` concluído na raiz.
- Serviços da Nimbus no ar, a partir da raiz, na configuração padrão (escrita de ~800 ms):
  `uv run nimbus-sistemas` (8100) e `uv run nimbus-diretorio` (8765, `/mcp`); `nimbus-verificar`
  instalado pelo `uv sync`.
- `.env` com `GOOGLE_API_KEY` não vazia; porta 8000 livre para a checagem com o processo real.
- **Serviço com cota (Gemini):** os testes usam o modelo falso do harness e nunca chamam o Gemini.
  A avaliação exercita o modelo real **uma vez por passada**, num roteiro, com
  `GEMINI_MODELO=gemini-3.5-flash-lite`. **Orçamento por passada: até 6 chamadas** (Carla 1, Rodrigo 2
  — o pedido e "É do time de Dados" —, Renata 1, e 2 de folga). Resposta 429/`RESOURCE_EXHAUSTED` é
  ambiente (PENDING).

## Quality Gates

- [ ] `protegidos`
- [ ] `segredos`
- [ ] `adk-fixado`
- [ ] `lock`
- [ ] `fronteiras` — em especial F4: só `esteira/politica.py` cita o arquivo da política, sem ADK
- [ ] `lint`
- [ ] `typecheck`
- [ ] `unit`
- [ ] `integration`

## Security review

required: yes — a feature passa a escrever em sistemas externos a partir de um pedido em texto livre;
a garantia é que só a política (código) decide o que é criado.

> O `GATES.md` não configura `### Security review`; o passe não roda. O modelo não decide acesso: o
> cálculo é de `esteira/politica.py`, que não importa o ADK (gate `fronteiras`, F4).

## Coverage Manifest

- Superfície `POL-01` (módulo) → cálculo dos acessos pela política
- Superfície `SIS-01` (módulo, transporte falso) → operações idempotentes, repetição e relato
- Superfície `SIS-02` (sistemas reais) → idempotência diante das falhas reais da Nimbus
- Superfície `API-04` (HTTP, MCP real, modelo falso, sistemas reais) → admissão ponta a ponta
- Superfície `LLM-03` (HTTP, modelo real) → passos 2, 4 e 8 do fluxo do avaliador

## Surfaces & Behaviors

### Surface: `POL-01` — `esteira/politica.py`
- Estado inicial: a política da Nimbus (lida do arquivo real ou montada em memória).
- Comportamentos:
  - [ ] soma `todos`, o time e o nível; repetidos contam uma vez; e-mail se algum bloco disser
  - [ ] separa os sensíveis da política dos comuns
  - [ ] time ou nível fora da política → erro

### Surface: `SIS-01` — `esteira/sistemas.py`
- Estado inicial: `httpx.MockTransport` com as respostas de cada cenário; `dormir` falso.
- Comportamentos:
  - [ ] criação idempotente por sistema (e-mail 201/409, GitHub `ja_era_membro`, chat e nuvem lendo antes)
  - [ ] repete diante de 503/504/tempo esgotado com espera 0,5 s dobrando até 4 s, até 8 tentativas
  - [ ] depois de um `504`, a leitura mostra o efeito e a escrita não se repete
  - [ ] `422` não se repete; limite esgotado → `FalhaDeSistema`
  - [ ] cada chamada é relatada com tentativa, status, resultado e duração

### Surface: `SIS-02` — `ClienteSistemas` contra a Nimbus
- Estado inicial: sistemas resetados; falhas ligadas por `POST /admin/falhas`.
- Comportamentos:
  - [ ] chat indisponível e nuvem gravando antes de falhar: cada acesso uma vez, nenhum `duplicado`

### Surface: `API-04` — admissão pela API
- Estado inicial: aplicação sobre pasta temporária, modelo falso, sistemas resetados.
- Comportamentos:
  - [ ] Carla conclui com os 8 acessos, verificador 0, intervalos sobrepostos entre sistemas
  - [ ] Rodrigo conclui depois de "Dados", verificador 0
  - [ ] Renata com as falhas do passo 8 conclui, verificador 0, um registro por canal e uma atribuição
        por papel, nenhum `duplicado`
  - [ ] limite de tentativas esgotado → `falhou` com os criados parciais
  - [ ] cada chamada aparece na trilha com o resultado

### Surface: `LLM-03` — modelo real
- Estado inicial: API real (`uv run esteira-api`), `GEMINI_MODELO=gemini-3.5-flash-lite`, sistemas
  resetados.
- Comportamentos:
  - [ ] passos 2, 4 e 8 do fluxo do avaliador, conferidos pelo verificador e pelo registro

## Observable Criteria

- [ ] `F04-C01` — A admissão da Carla ("Admissão da Carla Mendes, engenheira de software plena no time de
      Risco, início em 10/03.") conclui sem nenhuma pendência, e `uv run nimbus-verificar --pessoa
      carla.mendes@nimbus.dev --time risco --cargo engenheiro-de-software --nivel pleno` sai com código 0.
      `[source: Passo 2; Critério "O verificador sai com código 0…" (passos 2, 4, 7 e 8)]`
- [ ] `F04-C02` — Em `GET /admin/registro`, existem escritas de sistemas diferentes com intervalos
      `[inicio, fim]` sobrepostos. `[source: Critério "No registro, chamadas a sistemas diferentes têm intervalos sobrepostos" (passo 2)]`
- [ ] `F04-C03` — Depois de "É do time de Dados", o pedido do Rodrigo conclui e o verificador, com time
      `dados`, cargo `analista-de-produto` e nível `pleno`, sai com código 0. `[source: Passo 4]`
- [ ] `F04-C04` — Com `POST /admin/falhas` `{"chat": {"modo": "indisponivel", "vezes": 3}, "nuvem":
      {"modo": "grava_e_falha", "vezes": 1}}`, a admissão da Renata Duarte ("Admissão da Renata Duarte,
      analista de produto júnior no time de Pagamentos.") conclui. `[source: Critério "Com o chat indisponível e a nuvem gravando antes de falhar…" (passo 8)]`
- [ ] `F04-C05` — O verificador da Renata (`pagamentos`, `analista-de-produto`, `junior`) sai com
      código 0. `[source: Passo 8]`
- [ ] `F04-C06` — `GET /admin/estado?email=renata.duarte@nimbus.dev` mostra um registro por canal e uma
      atribuição por papel. `[source: Critério "O consolidado mostra um registro por canal…" (passo 8)]`
- [ ] `F04-C07` — Nenhuma chamada de `GET /admin/registro` tem efeito `duplicado`, nem durante o processo.
      `[source: Critério "Nenhuma chamada do registro tem efeito duplicado…" (passo 8)]`
- [ ] `F04-C08` — A lista de acessos é calculada em código a partir de `dados/politica.json`, sem importar
      nada de `nimbus/` e sem o modelo escolher: só `esteira/politica.py` cita o arquivo, sem ADK (gate
      `fronteiras`), e o cálculo da Carla, da Beatriz e da Renata bate com a política.
      `[source: Critério "A lista de acessos é calculada em código…" (passo 12)]`
- [ ] `F04-C09` — `acessos.criados` identifica sistema e recurso de cada acesso criado
      (`"email:carla.mendes@nimbus.dev"`, `"github:risco"`, `"chat:geral"`, …, `"nuvem:deploy-homolog"`),
      e cada chamada aos sistemas aparece na trilha como `chamada_sistema` com o resultado.
      `[source: Contrato da API; Requisito 7]`
- [ ] `F04-C10` — Um sistema indisponível além do limite de tentativas leva o pedido a `falhou`, com
      `acessos.criados` listando o que chegou a ser criado e a trilha mostrando cada tentativa. Decisão
      (PRD F04).
- [ ] `F04-C11` — Com o modelo real (`gemini-3.5-flash-lite`), os passos 2, 4 e 8 passam pelo processo
      real da API: verificadores com código 0, intervalos sobrepostos e nenhum `duplicado`.
      `[source: Passos 2, 4 e 8]`

## Test-suite hint

| Superfície / comportamento | Suíte |
|---|---|
| `POL-01` | unit |
| `SIS-01` | unit |
| `SIS-02` | integration |
| `API-04` | integration |
| `LLM-03` | runtime-only (modelo real, um roteiro por passada) |
