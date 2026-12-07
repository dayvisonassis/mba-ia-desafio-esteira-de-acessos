# Plano de implementação: Política e provisionamento paralelo

**Pré-requisitos:**
- F01, F02 e F03 concluídas (CLEAN).
- Serviços da Nimbus no ar (`uv run nimbus-sistemas` e `uv run nimbus-diretorio`).
- `.env` com `GOOGLE_API_KEY`; para a checagem com modelo real, `GEMINI_MODELO=gemini-3.5-flash-lite`.

### Etapa 1: Política e cliente dos sistemas

**1. Política** - Criar o módulo que lê o arquivo da política e calcula, para um time e um nível, os
acessos comuns e os sensíveis de cada sistema, sem repetição e na ordem da política.

**2. Cliente dos sistemas** - Criar o cliente HTTP dos quatro sistemas com uma operação idempotente de
criação por sistema, conforme a spec, a repetição com espera exponencial e o relato de cada chamada.

### Etapa 2: Ramos paralelos no workflow

**3. Cálculo e ramos** - Acrescentar ao workflow o nó que calcula os acessos e registra o cálculo na
trilha, os quatro ramos de provisionamento abertos em paralelo, a junção e a conclusão que junta os
acessos criados ou marca a falha.

**4. Ligação na aplicação** - Ler a política e montar o cliente dos sistemas no ciclo de vida, com o
ponto de troca para os testes, e ajustar a execução para não registrar a falha duas vezes.
