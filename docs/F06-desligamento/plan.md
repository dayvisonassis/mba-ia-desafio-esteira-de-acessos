# Plano de implementação: Desligamento

**Pré-requisitos:**
- F01 a F05 concluídas (CLEAN).
- Serviços da Nimbus no ar (`uv run nimbus-sistemas` e `uv run nimbus-diretorio`).
- `.env` com `GOOGLE_API_KEY`; para a checagem com modelo real, `GEMINI_MODELO=gemini-3.5-flash-lite`.

### Etapa 1: Revogação nos sistemas

**1. Alvos da revogação** - Acrescentar à política a lista dos times e canais em que a revogação deve
procurar a pessoa.

**2. Operações de revogação** - Acrescentar ao cliente dos sistemas uma operação idempotente de
revogação por sistema, conforme a spec, com a repetição longa do desligamento.

### Etapa 2: Ramos de revogação no workflow

**3. Ramos e conclusão** - Rotear o desligamento para os quatro ramos paralelos de revogação, com a
junção, e fazer a conclusão e a projeção levarem os acessos revogados.
