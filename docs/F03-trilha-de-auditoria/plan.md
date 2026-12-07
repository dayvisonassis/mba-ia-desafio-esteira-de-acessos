# Plano de implementação: Trilha de auditoria

**Pré-requisitos:**
- F01 e F02 concluídas (CLEAN).
- Serviços da Nimbus no ar (`uv run nimbus-sistemas` e `uv run nimbus-diretorio`).
- `.env` com `GOOGLE_API_KEY`; para a checagem com modelo real, `GEMINI_MODELO=gemini-3.5-flash-lite`.

### Etapa 1: Registro da trilha

**1. Modelo e tabela** - Acrescentar a lista fechada de etapas e o modelo da entrada da trilha, e a
tabela da trilha no armazenamento, com a gravação que ignora chave repetida e a leitura em ordem.

**2. Registro e plugin** - Criar o registro da trilha, que mascara segredos e nunca derruba o pedido
por falha de gravação, e o plugin do ADK que registra o texto recebido, as pausas e as respostas
humanas com chaves estáveis.

### Etapa 2: Ligação ao fluxo e rota

**3. Registros dos nós de código** - Fazer os nós que leem o catálogo, conferem o pedido e concluem
registrarem suas etapas, e a execução registrar a falha do pedido.

**4. Plugin no App e rota da trilha** - Montar o registro e o plugin no ciclo de vida da aplicação,
com a chave da API como segredo, e acrescentar a rota de consulta da trilha.
