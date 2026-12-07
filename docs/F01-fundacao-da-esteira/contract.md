# Contrato — F01 Fundação da esteira

> Contrato operacional desta feature, gerado pelo `spec-writer` a partir do PRD e da spec.
> Consumido pelo `implement-feature` (precisa cumpri-lo) e pelo `evaluator` (valida contra ele).
> Fonte normativa: `docs/ENUNCIADO.md`.

## Environment Contract

Pré-requisitos mínimos para executar e testar a feature. Se não forem atendidos, a avaliação não
começa (ambiente inválido não é implementação errada).

- Python 3.12 gerenciado pelo uv 0.13, com `uv sync` concluído na raiz.
- Serviços da Nimbus no ar, a partir da raiz: `uv run nimbus-sistemas` (porta 8100) e
  `uv run nimbus-diretorio` (porta 8765, `/mcp`) — exigidos pelo gate `integration`.
- `.env` local com `GOOGLE_API_KEY` não vazia, para a checagem de subida (RUN-01).
- Porta 8000 livre em `127.0.0.1`.
- **Serviço com cota (Gemini):** a F01 não chama o modelo. Orçamento de chamadas na avaliação: **0**.
  `GEMINI_MODELO` é lida e registrada no log, mas não usada.

## Quality Gates

Comandos de `GATES.md`, por `uv run python scripts/run_gate.py <id>`.

- [ ] `protegidos` — `dados/`, `nimbus/`, `testes/` idênticas ao commit base `9acdff9`
- [ ] `segredos` — `.env` fora do Git; `.env.example` completo e sem segredo; nenhuma chave versionada
- [ ] `adk-fixado` — `google-adk==2.15.1` no `pyproject.toml` e no `uv.lock`
- [ ] `lock` — `uv lock --check`
- [ ] `fronteiras` — sem `nimbus`, sem leitura direta do diretório, ambiente só em `esteira/config.py`
- [ ] `lint` — `ruff check` + `ruff format --check`
- [ ] `typecheck` — `mypy esteira`
- [ ] `unit` — `pytest tests/unit`
- [ ] `integration` — `pytest tests/integration`

> O gate `readme` não é declarado: o README da entrega só existe a partir da F07.

## Security review

required: yes — a feature cria uma rota HTTP alcançável de fora do serviço (`GET /pedidos/{pedido_id}`)
e trata um segredo (a carga de `GOOGLE_API_KEY` do `.env`).

> Preenchido pela regra "Security review triggers" de `../gate-builder/references/security-gates.md`.
> O `GATES.md` não configura `### Security review`; o passe de segurança não roda, e o gate
> `segredos` cobre a exigência do enunciado sobre chaves.

## Coverage Manifest

- Superfície `CFG-01` (módulo) → configuração: padrões, variáveis, recusa sem chave
- Superfície `ARM-01` (módulo) → armazenamento SQLite: criar, ler, atualizar, reabrir
- Superfície `MOD-01` (módulo) → forma do objeto de resposta de cinco campos e das pendências
- Superfície `API-01` (HTTP) → `GET /pedidos/{pedido_id}`: 200, 404, nova instância sobre a mesma pasta
- Superfície `RUN-01` (processo) → `uv run esteira-api`: sobe em `:8000`, recusa sem chave, Ctrl+C e nova subida
- Superfície `REP-01` (repositório) → dependências fixadas, `.env.example`, pastas protegidas, fronteiras

## Surfaces & Behaviors

### Surface: `CFG-01` — `esteira/config.py`
- Estado inicial: ambiente sem as variáveis da esteira, sem `.env` na pasta de teste.
- Comportamentos:
  - [ ] só `GOOGLE_API_KEY` definida → modelo `gemini-3.1-flash-lite`, `http://127.0.0.1:8100`,
        `http://127.0.0.1:8765/mcp`, pasta `var`, `127.0.0.1:8000` (desvio registrado na F02: 127.0.0.1
        em vez de localhost, pela espera do IPv6 no Windows)
  - [ ] cada variável definida sobrescreve o padrão correspondente
  - [ ] `GOOGLE_API_KEY` ausente ou vazia → `ConfiguracaoInvalida` com mensagem que cita
        `GOOGLE_API_KEY` e o README

### Surface: `ARM-01` — `esteira/armazenamento.py`
- Estado inicial: pasta de dados vazia (temporária).
- Comportamentos:
  - [ ] cria a pasta e o banco na primeira abertura
  - [ ] grava e lê um pedido com os mesmos campos; id desconhecido → `None`
  - [ ] atualiza situação, pendência e listas de acessos, e `atualizado_em`
  - [ ] outra instância sobre a mesma pasta lê o que a primeira gravou

### Surface: `MOD-01` — `esteira/modelos.py`
- Estado inicial: um pedido armazenado.
- Comportamentos:
  - [ ] a resposta tem exatamente `pedido_id`, `situacao`, `pendencia`, `pedido`, `acessos`
  - [ ] `pedido` mantém `tipo`, `pessoa`, `time`, `cargo`, `nivel` com `null` quando desconhecidos
  - [ ] pendência `dado_faltante` = `id`, `tipo`, `mensagem`; `aprovacao` acrescenta `gestor` e `acessos`

### Surface: `API-01` — `GET /pedidos/{pedido_id}`
- Estado inicial: aplicação de `criar_app` sobre pasta temporária.
- Comportamentos:
  - [ ] id inexistente → 404 `{"erro": "pedido não encontrado"}`
  - [ ] pedido gravado → 200 com os cinco campos
  - [ ] uma segunda aplicação sobre a mesma pasta devolve o mesmo pedido

### Surface: `RUN-01` — processo da API
- Estado inicial: `.env` com a chave, serviços da Nimbus no ar, porta 8000 livre.
- Comportamentos:
  - [ ] `uv run esteira-api` responde em `http://localhost:8000` (404 em JSON para id inexistente)
  - [ ] sem `GOOGLE_API_KEY`, o comando sai com código 2 e a mensagem
  - [ ] parado com Ctrl+C (ou encerramento do processo) e subido de novo, responde igual e os
        pedidos gravados continuam lá

### Surface: `REP-01` — repositório
- Estado inicial: a branch da feature.
- Comportamentos:
  - [ ] `uv sync` conclui sem erro; `google-adk==2.15.1` exato
  - [ ] `.env.example` versionado com as variáveis e sem segredo; `.env` ignorado
  - [ ] nenhum arquivo da solução importa `nimbus`; pastas protegidas intactas

## Observable Criteria

- [ ] `F01-C01` — `uv sync` instala o projeto sem erro, com `google-adk==2.15.1` fixado no
      `pyproject.toml` e no `uv.lock` (gates `adk-fixado` e `lock` verdes). `[source: Critério "uv sync instala…" (passos 1 e 12)]`
- [ ] `F01-C02` — Com os serviços da Nimbus no ar, `uv run esteira-api` sobe a API e
      `GET http://localhost:8000/pedidos/inexistente` responde do processo real. `[source: Critério "Os comandos do README sobem a API…" (passo 1)]`
- [ ] `F01-C03` — `GET /pedidos/{pedido_id}` com id inexistente responde `404` com
      `{"erro": "pedido não encontrado"}`. `[source: Contrato da API]`
- [ ] `F01-C04` — `.env` fora do repositório e `.env.example` versionado listando `GOOGLE_API_KEY`,
      `GEMINI_MODELO`, `NIMBUS_SISTEMAS_URL` e `NIMBUS_DIRETORIO_URL`, sem nenhum segredo (gate
      `segredos` verde). `[source: Critério "Nenhuma chave de API está versionada…" (passo 12)]`
- [ ] `F01-C05` — `dados/`, `nimbus/` e `testes/` idênticas à base e nenhum arquivo da solução
      importa `nimbus` (gates `protegidos` e `fronteiras` verdes). `[source: Critério "As pastas dados/, nimbus/ e testes/…" (passo 12)]`
- [ ] `F01-C06` — Sem `GOOGLE_API_KEY`, `uv run esteira-api` não sobe: sai com código 2 e uma mensagem
      que cita `GOOGLE_API_KEY` e o README. Decisão (PRD F01).
- [ ] `F01-C07` — Um pedido gravado é devolvido por uma nova instância da aplicação sobre a mesma
      pasta; com o processo real, encerrar e subir de novo com o mesmo comando preserva os pedidos de
      `var/`. `[source: Passo 7]`
- [ ] `F01-C08` — `GET /pedidos/{pedido_id}` de um pedido gravado responde `200` com exatamente os
      cinco campos, `pedido` com as cinco chaves (nulas quando desconhecidas) e `pendencia` no formato
      do seu tipo. `[source: Contrato da API]`

## Test-suite hint

| Superfície / comportamento | Suíte |
|---|---|
| `CFG-01` | unit |
| `ARM-01` | integration (SQLite real numa pasta temporária: banco é fronteira, PY-5 proíbe `tmp_path` na unidade) |
| `MOD-01` | unit |
| `API-01` | integration |
| `RUN-01` | runtime-only |
| `REP-01` | gates (`adk-fixado`, `lock`, `segredos`, `protegidos`, `fronteiras`) |
