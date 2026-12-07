# Plano de implementação: Fundação da esteira

**Pré-requisitos:**
- Python 3.12 e uv 0.13 (o projeto já usa).
- Serviços da Nimbus **parados** antes de mudar dependências no Windows (ver `GATES.md`, "Ambiente
  de desenvolvimento"), e no ar de novo para o gate `integration`.
- `.env` local com `GOOGLE_API_KEY` para a checagem de subida.

### Etapa 1: Projeto e configuração

**1. Dependências e empacotamento** - Acrescentar ao manifesto o ADK com versão exata e o leitor de
`.env`, registrar o comando da API e incluir o pacote da solução no empacotamento ao lado do mundo da
Nimbus, e travar as dependências de novo. Detalhes na seção 3 e 4 da spec.

**2. Configuração** - Criar o pacote da solução e o módulo único de configuração, que lê o `.env` e
as variáveis, aplica os padrões e recusa a ausência da chave com a mensagem prevista.

**3. Modelo do `.env`** - Versionar o `.env.example` com todas as variáveis, comentadas, e nenhuma
secreta preenchida.

### Etapa 2: Persistência e contrato

**4. Armazenamento de pedidos** - Criar o armazenamento SQLite na pasta de dados configurada, com a
tabela de pedidos, e as operações de criar, ler e atualizar um pedido.

**5. Objeto de resposta** - Definir os modelos do contrato da API (pedido, pendências por tipo,
acessos e a resposta de cinco campos) e a conversão a partir do pedido armazenado.

### Etapa 3: API e ponto de entrada

**6. Aplicação HTTP** - Criar a fábrica da aplicação, com o ciclo de vida do armazenamento, a rota
de consulta de pedido e os erros 404 e 422 em JSON.

**7. Comando da API** - Criar o ponto de entrada que carrega a configuração, recusa subir sem a
chave, registra o que está em uso sem expor segredo e sobe o servidor em `127.0.0.1:8000`.

**8. Harness de integração** - Acrescentar ao harness a fixture que monta a aplicação sobre uma pasta
temporária para os testes de integração.
