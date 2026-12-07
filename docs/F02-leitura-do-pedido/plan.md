# Plano de implementação: Leitura do pedido

**Pré-requisitos:**
- F01 concluída (CLEAN).
- Serviços da Nimbus no ar (o diretório MCP em `http://localhost:8765/mcp`).
- `.env` com `GOOGLE_API_KEY`; para a checagem com modelo real, `GEMINI_MODELO=gemini-3.5-flash-lite`
  (modelo de desenvolvimento).

### Etapa 1: Diretório e regras de leitura

**1. Cliente do diretório** - Criar o cliente que consulta o diretório só pelo servidor MCP, com as
quatro ferramentas e um erro próprio para o servidor fora do ar.

**2. Regra do e-mail** - Implementar a derivação do endereço a partir do nome, conforme a regra de
negócio, e a verificação de nome completo.

**3. Leitura e conferência** - Criar o esquema de saída do agente, a instrução montada com os ids do
diretório, o agente leitor e a conferência por código que devolve o pedido conferido ou as faltas e a
pergunta ao RH.

### Etapa 2: Workflow

**4. Grafo da leitura** - Montar o workflow com os nós de recebimento, consulta ao diretório, leitura,
conferência, pergunta ao RH com retomada e conclusão, com o laço da pergunta de volta ao agente.

### Etapa 3: Execução e rotas

**5. Execução pelo Runner** - Criar a camada que abre a sessão do pedido, roda o workflow, encontra a
pausa pendente, devolve a resposta do RH à sessão e projeta o resultado no armazenamento, tratando
as falhas como pedido falho.

**6. Rotas de pedido e de resposta** - Acrescentar as rotas de abrir pedido e de responder pendência,
com a validação de entrada, os códigos do contrato e os pontos de troca do modelo e do diretório na
fábrica da aplicação.

**7. Harness** - Acrescentar ao harness de integração o modelo falso e o ajuste da fábrica de
aplicações para recebê-lo.
