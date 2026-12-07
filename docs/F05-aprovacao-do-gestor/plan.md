# Plano de implementação: Aprovação do gestor

**Pré-requisitos:**
- F01 a F04 concluídas (CLEAN).
- Serviços da Nimbus no ar (`uv run nimbus-sistemas` e `uv run nimbus-diretorio`).
- `.env` com `GOOGLE_API_KEY`; para a checagem com modelo real, `GEMINI_MODELO=gemini-3.5-flash-lite`.

### Etapa 1: Ramo de aprovação

**1. Pendência de aprovação** - Criar o módulo que monta a mensagem e o payload da pendência de
aprovação, e o formato da resposta do gestor.

**2. Ramo paralelo** - Acrescentar à tupla de ramos da admissão o ramo que pausa à espera do gestor e,
retomado, cria ou não os sensíveis; fazer a conclusão juntar os criados dos cinco ramos.

**3. Resposta e projeção** - Aceitar a resposta de aprovação na rota de respostas e projetar os acessos
já criados enquanto o pedido espera.
