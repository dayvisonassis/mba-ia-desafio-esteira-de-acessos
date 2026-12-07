# Esteira de acessos da Nimbus

## 1. Resumo executivo (Executive Summary)

A esteira de acessos da Nimbus é uma API em Python, construída com Google ADK, que recebe do RH
pedidos de admissão e de desligamento escritos em português, em texto livre, e os transforma
**exatamente** nos acessos que a política da empresa prevê, nos quatro sistemas da Nimbus: e-mail
corporativo, GitHub interno, chat e nuvem. A fonte normativa deste documento é o enunciado do
desafio, preservado sem alteração em `docs/ENUNCIADO.md`; as decisões técnicas que ele deixa em
aberto vêm de `docs/pesquisa-adk.md` e aparecem aqui como "Decisão:".

Ela serve ao RH, que abre os pedidos e responde às perguntas; aos gestores de time, que aprovam ou
recusam os acessos sensíveis; e às áreas de segurança e plataforma, que precisam explicar depois cada
mudança de acesso. O valor central está na divisão de papéis que a segurança exigiu: **o modelo lê o
pedido, a política decide o acesso e o código garante que ele aconteça uma vez só**, mesmo quando os
sistemas caem, demoram ou gravam e respondem erro.

Em alto nível: um agente Gemini extrai do texto o tipo, a pessoa e, na admissão, o time, o cargo e o
nível; o código confere esses dados no diretório da empresa, consultado apenas pelo servidor MCP, e
pergunta ao RH o que faltar ou não existir. Um workflow do ADK calcula os acessos a partir de
`dados/politica.json`, atende os quatro sistemas em ramos paralelos com operações idempotentes e
repetição, pausa só o ramo dos acessos sensíveis até o gestor responder, sobrevive a um reinício da
API durante essa espera e registra tudo numa trilha de auditoria consultável pela API.

## 2. Problema e oportunidade (Problem and Opportunity)

### O problema

**Admissão manual e lenta**
- Cada admissão vira uma "maratona manual": criar conta de e-mail, adicionar em times do GitHub,
  incluir em canais do chat e atribuir papéis na nuvem, um sistema de cada vez.
- O trabalho começa quando o RH avisa, em texto livre, sem formato fixo, e muitas vezes incompleto.
- Uma pessoa sênior de Plataforma soma 9 acessos em 4 sistemas; com ~800 ms por escrita, atender os
  sistemas em fila multiplica a espera.

**Acesso esquecido no desligamento**
- O desligamento é "a mesma maratona ao contrário", e o que passa despercebido vira um ex-funcionário
  com acesso ativo.
- Os acessos estão espalhados por times do GitHub, canais e papéis diferentes conforme time e nível.

**Sistemas que falham deixam acesso duplicado ou faltando**
- Os sistemas "caem, demoram e às vezes gravam e respondem erro".
- Repetir uma escrita na nuvem ou no chat cria uma segunda atribuição ou um segundo registro.
- Desistir na primeira falha deixa a pessoa sem acesso, ou com acesso que deveria ter sido revogado.

**Acesso sensível sem controle e sem explicação**
- Acessos como o time `infraestrutura` no GitHub e o papel `deploy-producao` na nuvem exigem a
  aprovação do gestor do time.
- Nenhuma mudança de acesso tem hoje uma trilha que explique quem pediu, o que foi entendido, quem
  aprovou e o que cada sistema respondeu.

### A oportunidade

- **Admissão manual →** um agente que entende o pedido em português e um workflow que provisiona os
  quatro sistemas em paralelo, sem intervenção, quando o pedido está completo.
- **Pedido incompleto →** o fluxo pergunta ao RH o que falta ou não existe no diretório, sem inventar
  valor e sem criar nada antes da resposta.
- **Acesso esquecido →** o desligamento revoga tudo nos quatro sistemas, considerando todos os times e
  canais que aparecem na política, e insiste enquanto um sistema estiver fora do ar.
- **Duplicidade em falhas →** cada operação é idempotente do jeito que cada sistema permite (409,
  `PUT` idempotente, `Idempotency-Key`, leitura antes de escrever) e é repetida com espera crescente.
- **Sensível sem controle →** o ramo dos sensíveis pausa até o gestor do time responder pela mesma
  API, enquanto os acessos comuns já são criados.
- **Sem explicação →** uma trilha por pedido, persistente, com o pedido estruturado, as perguntas e
  respostas, a decisão do gestor e cada chamada aos sistemas com o resultado.
- **Diferencial:** a lista de acessos sai sempre de código determinístico a partir de
  `dados/politica.json`; o modelo nunca escolhe, acrescenta nem remove acesso.

## 3. Público-alvo (Target Audience)

### Usuários principais

**Analista de RH**
- Abre pedidos de admissão e de desligamento em texto livre pela API (`POST /pedidos`).
- Responde às perguntas da esteira quando falta um dado ou ele não existe no diretório.
- Precisa saber, a cada chamada, se o pedido concluiu, falhou ou espera uma resposta.

**Gestor do time**
- É o responsável, no diretório, pelo time da pessoa admitida.
- Aprova ou recusa os acessos sensíveis pela mesma rota de respostas, com `{"aprovado": true}` ou
  `{"aprovado": false}`.
- Precisa ver na pendência quais acessos sensíveis estão em jogo.

**Segurança e auditoria**
- Exige que o modelo nunca decida acesso e que nada sensível seja criado sem o gestor.
- Consulta a trilha de cada pedido (`GET /pedidos/{pedido_id}/trilha`) para explicar uma mudança de
  acesso depois.
- Confere que nenhuma chamada teve efeito `duplicado` e que ninguém além da pessoa foi afetado.

**Time de plataforma**
- Sobe os serviços da Nimbus e a API com os comandos documentados no README.
- Opera a esteira em máquinas Windows, Linux e macOS.
- Precisa que um reinício da API não perca pedidos à espera de resposta.

### Perfil comportamental

Todos interagem só por HTTP com JSON, sem interface visual. Ninguém se autentica: quem chama a API é
o RH, e a resposta do gestor chega pela mesma rota. Os pedidos são abertos um de cada vez. As
pessoas esperam respostas rápidas (segundos) e uma trilha que dispense reconstruir o que aconteceu a
partir de logs soltos.

## 4. Objetivos (Objectives)

### Objetivos do produto

1. **Conceder** exatamente os acessos que a política prevê para o time e o nível de cada admitido,
   fora os sensíveis recusados.
2. **Proteger** os acessos sensíveis: nenhum é criado sem a aprovação do gestor do time.
3. **Garantir** que cada acesso seja criado ou revogado uma única vez, mesmo com falhas nos sistemas.
4. **Atender** os quatro sistemas em paralelo, concluindo o pedido só quando todos terminam.
5. **Explicar** toda mudança de acesso numa trilha persistente por pedido.

### Métricas de sucesso

1. `uv run nimbus-verificar` sai com código 0 em 100% das admissões do fluxo do avaliador (passos 2,
   4, 7 e 8), medido logo depois que o pedido chega a `concluido`.
2. 0 acessos sensíveis existentes antes da aprovação (passo 5) e 100% das pendências de aprovação
   identificando o gestor do time, medido em `GET /admin/estado` e na pendência.
3. 0 chamadas com efeito `duplicado` em `GET /admin/registro` em todo o fluxo do avaliador, inclusive
   com o chat indisponível por 3 chamadas e a nuvem gravando e falhando 1 vez (passo 8).
4. Em toda admissão, pelo menos duas chamadas a sistemas diferentes com intervalos sobrepostos no
   registro; uma admissão sem pendência e sem falhas conclui em até 30 s com `gemini-3.1-flash-lite`.
5. 100% das chamadas aos sistemas aparecem na trilha com o resultado, e a trilha continua disponível
   depois de reiniciar a API (passos 7 e 11).

## 5. Histórias de usuário (User Stories)

### F01. Fundação da esteira
- Como time de plataforma, quero instalar o projeto com `uv sync` e subir a API em
  `http://localhost:8000` com um único comando documentado, para operar a esteira sem passos ocultos.
- Como time de plataforma, quero copiar o `.env.example` para `.env` e preencher só a chave do Google
  AI Studio, para configurar a esteira sem segredos versionados.
- Como RH, quero receber `404` ao consultar um pedido que não existe, para saber que o id está errado.
- Como sistema, quero guardar pedidos e sessões em disco, para que um reinício da API não perca nada.

### F02. Leitura do pedido
- Como RH, quero abrir um pedido de admissão em texto livre e recebê-lo concluído quando estiver
  completo, sem precisar preencher campos.
- Como RH, quero ser perguntado sobre o dado que falta (por exemplo, "Qual é o time do Rodrigo
  Salles?"), para completar o pedido respondendo em texto livre.
- Como RH, quero ser perguntado de novo quando cito um time, cargo ou nível que não existe no
  diretório, em vez de a esteira adivinhar.
- Como segurança, quero que nada seja criado nos sistemas enquanto o pedido espera uma resposta.
- Como sistema, quero conferir time, cargo, nível e, no desligamento, a pessoa no diretório pelo
  servidor MCP, para nunca depender do que o modelo inventar.

### F03. Trilha de auditoria
- Como segurança, quero consultar a trilha de um pedido com o pedido estruturado, as perguntas e
  respostas, a decisão do gestor e cada chamada aos sistemas com o resultado.
- Como segurança, quero que a trilha continue disponível depois de reiniciar a API.
- Como time de plataforma, quero que a trilha nunca exponha a chave da API.

### F04. Política e provisionamento paralelo
- Como RH, quero que a pessoa admitida receba exatamente os acessos da política para o time e o nível
  dela, somando `todos`, `por_time` e `por_nivel`.
- Como time de plataforma, quero que os quatro sistemas sejam atendidos ao mesmo tempo, para a
  admissão não esperar um sistema de cada vez.
- Como segurança, quero que uma falha de sistema (indisponível, ou gravou e respondeu erro) nunca vire
  acesso duplicado nem acesso faltando.
- Como RH, quero ver em `acessos.criados` o que foi criado, identificando sistema e recurso.

### F05. Aprovação do gestor
- Como gestor, quero receber uma pendência de aprovação que diga que sou o responsável e quais acessos
  sensíveis estão em jogo.
- Como gestor, quero aprovar com `{"aprovado": true}` para os sensíveis serem criados, ou recusar com
  `{"aprovado": false}` para o pedido terminar sem eles e sem erro.
- Como RH, quero que os acessos não sensíveis sejam criados enquanto a decisão do gestor não chega.
- Como time de plataforma, quero reiniciar a API enquanto um pedido espera o gestor e continuar de onde
  parou.
- Como segurança, quero que uma resposta repetida à mesma pendência receba `409` e não mude nada.

### F06. Desligamento
- Como RH, quero abrir um pedido de desligamento em texto livre e ter a pessoa sem nenhum acesso nos
  quatro sistemas, inclusive os sensíveis.
- Como segurança, quero que o desligamento de uma pessoa não toque nos acessos de mais ninguém.
- Como time de plataforma, quero que o desligamento insista enquanto um sistema estiver fora do ar, até
  concluir.

### F07. Entrega e validação ponta a ponta
- Como avaliador, quero seguir o README num clone limpo do fork e subir os serviços da Nimbus e a API.
- Como avaliador, quero que o README explique a arquitetura, aponte o arquivo e o trecho de cada
  garantia e diga por que ela não depende do modelo.
- Como time de plataforma, quero um roteiro que execute os 12 passos do fluxo do avaliador e confira
  cada verificação, para provar a entrega em Windows e em Linux.

## 6. Funcionalidades (Functionalities)

### F01. Fundação da esteira

**Fornece (Provides):**
- Configuração da esteira (URL dos sistemas da Nimbus, URL do servidor MCP do diretório, modelo
  Gemini, chave da API, caminhos dos bancos), a aplicação HTTP em `http://localhost:8000` e o
  armazenamento persistente de pedidos (used by F02, F03)
- Comando único de subida da API e lista de variáveis do `.env` (used by F07)

**Capacidades (Capabilities):**
- Python 3.12 ou superior, projeto gerenciado por uv; as dependências da solução são adicionadas ao
  `pyproject.toml` que já existe. `[source: Tecnologias obrigatórias e restrições]`
- Google ADK na série 2, versão exata fixada. Decisão: `google-adk==2.15.1` (≥ 2.2.0; motivo em
  `docs/pesquisa-adk.md`). `[source: Tecnologias obrigatórias e restrições]`
- Modelos Gemini com chave do Google AI Studio. Decisão: o modelo vem da variável `GEMINI_MODELO`,
  com padrão `gemini-3.1-flash-lite`, o mais barato que cumpre a tarefa; os modelos 2.5 respondem 404
  para contas novas e ficam descartados. `[source: Tecnologias obrigatórias e restrições]`
- As pastas `dados/`, `nimbus/` e `testes/` não são alteradas, e o código da solução não importa nada
  de `nimbus/`: aquele pacote é o mundo externo, não biblioteca. Vale para todo código, inclusive
  testes próprios. Os serviços simulados sobem com os comandos do enunciado, na configuração padrão.
  `[source: Tecnologias obrigatórias e restrições]`
- Decisão: o código da solução fica no pacote `esteira/`, na raiz do repositório.
- A API responde em `http://localhost:8000` e sobe com um comando documentado no README. Decisão:
  `uv run esteira-api`, que escuta em `127.0.0.1:8000`. `[source: Tecnologias obrigatórias e restrições]`
- Todas as rotas recebem e devolvem JSON; as rotas com `{pedido_id}` respondem `404` quando o pedido
  não existe. Decisão: corpo do 404 `{"erro": "pedido não encontrado"}`. `[source: Contrato da API]`
- Nenhuma chave de API versionada: o `.env` fica fora do Git e o `.env.example` é versionado com os
  nomes das variáveis e sem nenhum segredo. Decisão: variáveis `GOOGLE_API_KEY` (vazia no exemplo),
  `GEMINI_MODELO`, `NIMBUS_SISTEMAS_URL` (`http://127.0.0.1:8100`) e `NIMBUS_DIRETORIO_URL`
  (`http://127.0.0.1:8765/mcp`) — o mesmo host de `localhost`, sem a espera de ~1 s do IPv6 que o
  Windows tem a cada conexão (medido: 1,35 s contra 0,04 s por consulta ao MCP). `[source: Tecnologias obrigatórias e restrições]`
- Decisão: persistência em SQLite dentro de `var/` (já ignorada pelo Git): `var/esteira.db` para os
  pedidos, pendências, acessos e trilha, e `var/adk-sessoes.db` para as sessões do ADK. Os bancos são
  criados na primeira subida e reabertos nas seguintes.
- O diretório da empresa nunca é lido de `dados/diretorio.json`; só pelo servidor MCP em
  `http://localhost:8765/mcp`. `[source: Tecnologias obrigatórias e restrições]`
- Se esbarrar numa limitação do framework, documentar no README o que foi encontrado e como foi
  contornado, em vez de abandonar a garantia. `[source: Tecnologias obrigatórias e restrições]`

**Experiência (Experience):**
1. O operador clona o fork, copia `.env.example` para `.env` e preenche `GOOGLE_API_KEY`.
2. Roda `uv sync` e, em dois terminais a partir da raiz, `uv run nimbus-sistemas` e
   `uv run nimbus-diretorio`.
3. Num terceiro terminal, `uv run esteira-api`; o log mostra o endereço `http://localhost:8000`, o
   modelo em uso e os endereços dos serviços da Nimbus.
4. `GET /pedidos/qualquer-id-inexistente` responde `404` com `{"erro": "pedido não encontrado"}`.
5. Ctrl+C encerra a API; o mesmo comando a sobe de novo, com os dados preservados em `var/`.

**Tratamento de erros (Error Handling):**
- `GOOGLE_API_KEY` ausente ou vazia: a API não sobe e imprime "Defina GOOGLE_API_KEY no arquivo .env
  (veja o README, seção Como rodar)". Decisão.
- Porta 8000 ocupada: a API não sobe e o erro do servidor HTTP indica a porta em uso.
- Corpo que não é JSON válido ou não segue o formato da rota: `422` com a descrição do campo inválido.
- Banco em `var/` inacessível: a API não sobe e informa o caminho.

### F02. Leitura do pedido

**Consome (Consumes):**
- F01: configuração (URL do diretório MCP, modelo Gemini), aplicação HTTP e armazenamento de pedidos

**Fornece (Provides):**
- Pedido estruturado e conferido no diretório: tipo, pessoa, e-mail, time, cargo, nível e gestor do
  time (used by F03, F04, F05, F06)
- Perguntas feitas ao RH e respostas recebidas (used by F03)

**Capacidades (Capabilities):**
- `POST /pedidos` com `{"texto": "..."}` abre o pedido e responde `201` com o objeto de cinco campos:
  `pedido_id`, `situacao`, `pendencia`, `pedido`, `acessos`. As três rotas devolvem sempre esse mesmo
  objeto. `situacao` é `aguardando_resposta`, `concluido` ou `falhou`; `pendencia` é `null` quando
  não há nada esperando; o `tipo` da pendência é `dado_faltante` ou `aprovacao`. Uma chamada devolve
  quando o pedido conclui ou quando ele para esperando uma resposta humana. `[source: Contrato da API]`
- O agente transforma o texto do RH em um pedido estruturado: o tipo (admissão ou desligamento), a
  pessoa e, na admissão, o time, o cargo e o nível. `[source: Requisito 1]`
- O objeto `pedido` traz `tipo` (`admissao` ou `desligamento`), `pessoa`, `time`, `cargo` e `nivel`,
  com os ids do diretório, por exemplo `{"tipo": "admissao", "pessoa": "Carla Mendes", "time":
  "risco", "cargo": "engenheiro-de-software", "nivel": "pleno"}`. Decisão: o dado ainda não conhecido,
  ou que não se aplica (time, cargo e nível no desligamento), vem `null`. `[source: Contrato da API]`
- Time, cargo e nível são conferidos no diretório, e no desligamento a pessoa também, sempre passando
  pelo servidor MCP (`listar_times`, `consultar_time`, `listar_cargos`, `consultar_colaborador`).
  Cada consulta fica registrada em `var/diretorio-consultas.log`. `[source: Requisito 1; O ponto de partida]`
- Decisão: a conferência é feita por código. Antes do agente, o código lê pelo MCP os times, os cargos
  e os níveis válidos e os entrega na instrução do agente; o agente (um `LlmAgent` do ADK com
  `output_schema`, sem ferramentas) só interpreta o texto e devolve ids ou `null`; depois o código
  confere cada id pelo MCP (`consultar_time` para o time, a lista de `listar_cargos` para cargo e
  nível, `consultar_colaborador` para a pessoa do desligamento). Motivo: a dica do enunciado de que
  modelos menores devolvem resposta vazia depois de chamar uma ferramenta, e a regra de que "essa
  conferência pode ser feita pelo agente ou por código, desde que passe pelo servidor MCP".
  `[source: Requisito 1; Dicas finais]`
- Quando falta um dado, ou quando o dado não existe no diretório, o fluxo para e pergunta ao RH, sem
  inventar valor e sem criar nada antes da resposta. A pendência é do tipo `dado_faltante` e a
  mensagem pergunta pelo dado, por exemplo "Qual é o time do Rodrigo Salles?". Decisão: quando o dado
  citado não existe, a mensagem diz isso antes de perguntar, por exemplo "O time Jurídico não existe
  no diretório. Qual é o time do Rodrigo Salles?"; quando faltam vários dados, uma única pendência
  pergunta por todos. `[source: Requisito 1; Regra de negócio 5]`
- `POST /pedidos/{pedido_id}/respostas` com `{"pendencia_id": "...", "resposta": {"texto": "..."}}`
  responde `200` com o mesmo objeto; responde `409` quando não existe pendência com esse id nesse
  pedido. O agente lê de novo o pedido original com todas as perguntas e respostas, e a conferência
  se repete até o pedido ficar completo e válido. `[source: Contrato da API]`
- O endereço de e-mail é o primeiro nome e o último sobrenome, em minúsculas, sem acentos, separados
  por ponto, seguidos de `@nimbus.dev` (por exemplo, `carla.mendes@nimbus.dev`). Decisão: no
  desligamento, o e-mail vem do registro do colaborador no diretório, não da regra. Decisão: um nome
  sem sobrenome gera `dado_faltante` pedindo o nome completo. `[source: Regra de negócio 3]`
- O modelo não escolhe acesso, não acrescenta e não remove; a saída do agente tem só os campos do
  pedido. `[source: Requisito 2]`
- Decisão: cada pedido gasta 1 chamada ao modelo, mais 1 por resposta do RH a uma pendência
  `dado_faltante`; o fluxo do avaliador inteiro gasta cerca de 9.
- Fora de escopo: admitir quem já está ativo no diretório e readmitir quem foi desligado; a leitura
  não trata esses casos. `[source: Fora de escopo]`

**Experiência (Experience):**
1. O RH envia `POST /pedidos` com "Admissão da Carla Mendes, engenheira de software plena no time de
   Risco, início em 10/03."; o agente extrai Carla Mendes, `risco`, `engenheiro-de-software`, `pleno`;
   o código confere no MCP e o pedido segue para a política (F04) e conclui sem pendência.
2. O RH envia "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."; a
   resposta `201` traz `situacao` `aguardando_resposta` e `pendencia` `{"id": "...", "tipo":
   "dado_faltante", "mensagem": "Qual é o time do Rodrigo Salles?"}`; nada é criado nos sistemas.
3. O RH responde "É do time Jurídico"; `consultar_time` não o encontra; a resposta `200` traz uma nova
   pendência `dado_faltante` (com outro id) dizendo que o time não existe; nada é criado.
4. O RH responde "É do time de Dados" com o id da nova pendência; o pedido fica completo e segue.
5. No desligamento ("Desligamento do Marcos Vieira, último dia 30/04."), `consultar_colaborador`
   encontra a pessoa e o e-mail `marcos.vieira@nimbus.dev`.

**Tratamento de erros (Error Handling):**
- Modelo indisponível, cota esgotada (HTTP 429, `RESOURCE_EXHAUSTED`) ou chave inválida: o pedido vai
  a `falhou`, com o motivo na trilha e nenhum acesso criado. Decisão.
- Resposta do agente vazia ou fora do esquema: uma nova tentativa; persistindo, o pedido vai a
  `falhou` com "não foi possível interpretar o pedido". Decisão.
- Servidor MCP do diretório fora do ar: o pedido vai a `falhou` com "diretório indisponível em
  http://localhost:8765/mcp"; nada é criado. Decisão.
- `pendencia_id` diferente da pendência atual, pendência já respondida ou pedido sem pendência:
  `409` com `{"erro": "não existe pendência com esse id nesse pedido"}`, e nada muda. `[source: Contrato da API]`
- Resposta sem `texto`, ou com `texto` vazio, numa pendência `dado_faltante`: `422`, e a pendência
  continua a mesma. Decisão.

### F03. Trilha de auditoria

**Consome (Consumes):**
- F01: armazenamento persistente
- F02: pedido estruturado e conferido, perguntas feitas ao RH e respostas recebidas

**Fornece (Provides):**
- Registro de etapas na trilha do pedido, usado para cada chamada aos sistemas, a pendência de
  aprovação e a decisão do gestor (used by F04, F05, F06)
- Consulta da trilha pela API (used by F07)

**Capacidades (Capabilities):**
- Toda mudança de acesso precisa se explicar depois. Cada pedido tem uma trilha consultável pela API
  com o pedido estruturado que o agente extraiu, as perguntas feitas ao RH e as respostas recebidas,
  a decisão do gestor quando houve, e cada chamada aos sistemas com o resultado. A trilha continua
  disponível depois de reiniciar a API. `[source: Requisito 7]`
- `GET /pedidos/{pedido_id}/trilha` responde `200` com a lista em ordem, cada item com horário, etapa
  e detalhe; `404` quando o pedido não existe. Decisão: cada item é `{"horario": "<ISO 8601 com fuso>",
  "etapa": "<etapa>", "detalhe": {...}}`. `[source: Contrato da API]`
- Decisão: etapas de uma lista fechada: `pedido_recebido`, `diretorio_consultado`,
  `pedido_estruturado`, `pergunta_rh`, `resposta_rh`, `acessos_calculados`, `aprovacao_solicitada`,
  `decisao_gestor`, `chamada_sistema`, `pedido_concluido`, `pedido_falhou`.
- Decisão: a trilha é alimentada por um plugin do ADK (`BasePlugin`), que registra o texto recebido, as
  perguntas (`adk_request_input`), as respostas e a decisão do gestor, e pelos nós de código, que
  registram o pedido estruturado, os acessos calculados e cada chamada aos sistemas. Motivo: "a saída de
  um agente não chega ao plugin como saída de nó, então uma trilha montada só pelo plugin pode não
  enxergar o pedido extraído". `[source: Requisito 7; Dicas finais]`
- Decisão: como o ADK reapresenta os eventos já ocorridos quando um pedido é retomado, cada entrada
  gravada pelo plugin tem uma chave estável (o caminho do nó ou o id da pendência) e é gravada uma vez só.
- Decisão: cada `chamada_sistema` traz sistema, operação, método e alvo, tentativa, status HTTP,
  resultado (`criado`, `ja_existia`, `removido`, `nao_encontrado`, `consultado`, `falha`) e duração em
  ms — inclusive as leituras e as tentativas que falharam.
- A trilha nunca contém a chave da API nem outro segredo. Decisão.

**Experiência (Experience):**
1. Depois do pedido do Tiago Prado aprovado, `GET /pedidos/{pedido_id}/trilha` devolve, em ordem:
   `pedido_recebido` (o texto), `diretorio_consultado`, `pedido_estruturado` (`{"tipo": "admissao",
   "pessoa": "Tiago Prado", "time": "plataforma", "cargo": "engenheiro-de-software", "nivel": "senior"}`),
   `acessos_calculados`, várias `chamada_sistema`, `aprovacao_solicitada` (com a gestora Sofia
   Arantes), `decisao_gestor` (`{"aprovado": true}`), as chamadas dos sensíveis e `pedido_concluido`.
2. Com a API reiniciada no meio do processo, a mesma consulta devolve a mesma lista, sem entradas
   repetidas.

**Tratamento de erros (Error Handling):**
- Pedido inexistente: `404` com `{"erro": "pedido não encontrado"}`.
- Falha ao gravar uma entrada: o erro aparece no log da API e o pedido segue; o banco de trilha é o
  mesmo dos pedidos, então uma falha de disco também impede o progresso do pedido, que vai a `falhou`.
- Evento reapresentado na retomada: ignorado pela chave estável, sem duplicar a entrada.

### F04. Política e provisionamento paralelo

**Consome (Consumes):**
- F02: pedido estruturado e conferido (tipo `admissao`, e-mail, time, nível)
- F03: registro de etapas na trilha

**Fornece (Provides):**
- Acessos calculados da política, separados em comuns e sensíveis (used by F05)
- Operações idempotentes nos quatro sistemas, com repetição e registro na trilha (used by F05, F06)

**Capacidades (Capabilities):**
- Na admissão, a pessoa recebe exatamente os acessos que a política dá para o time e o nível dela,
  somando os três blocos: `todos`, o bloco do time em `por_time` e o do nível em `por_nivel`.
  `[source: Regra de negócio 1; Os dados]`
- A lista de acessos sai de `dados/politica.json`, aplicada em código a partir do time e do nível. O
  modelo não escolhe acesso, não acrescenta e não remove. Ao final de uma admissão, a pessoa tem
  exatamente os acessos previstos, fora os sensíveis recusados. A política é lida por código da
  solução, sem importar nada de `nimbus/`. `[source: Requisito 2]`
- Acessos por sistema: e-mail (uma conta, quando `email` é verdadeiro em algum bloco), GitHub
  (`times_github`), chat (`canais`) e nuvem (`papeis_nuvem`); um acesso repetido entre blocos conta
  uma vez. Os listados em `sensiveis` ficam para F05. `[source: Os dados]`
- Uma admissão não atende um sistema de cada vez. Os quatro são atendidos em paralelo e o pedido só
  conclui quando todos terminam; no registro, as chamadas a sistemas diferentes aparecem com
  intervalos que se sobrepõem. Decisão: um ramo do workflow por sistema, abertos por uma tupla de nós
  e unidos por um `JoinNode` do ADK. `[source: Requisito 5]`
- Os sistemas falham: um fica indisponível por algumas chamadas e outro aplica o efeito e responde
  erro mesmo assim. O pedido conclui apesar disso, sem acesso faltando no fim e sem acesso criado duas
  vezes no caminho: nenhuma chamada no registro dos sistemas pode ter efeito `duplicado`. Criar o
  repetido e limpar depois não vale. `[source: Requisito 4; Regra de negócio 6]`
- Idempotência por sistema, conforme o jeito próprio de cada um lidar com a chamada repetida:
  `[source: O ponto de partida; Requisito 4]`
  - E-mail: `POST /email/contas`; `201` e `409` (a conta já existe) contam como sucesso.
  - GitHub: `PUT /github/times/{time}/membros/{email}`, idempotente por natureza (`200`, com
    `ja_era_membro`).
  - Chat: antes de criar, consulta `GET /chat/canais/{canal}/membros`; só cria se a pessoa não está no
    canal, com `POST /chat/canais/{canal}/membros` e o cabeçalho `Idempotency-Key`. Decisão: chave
    determinística por pessoa e canal, por exemplo `esteira:<email>:<canal>`.
  - Nuvem: antes de **cada** tentativa, consulta `GET /nuvem/papeis?email=...`; só cria com
    `POST /nuvem/papeis` o papel ausente. Motivo: a nuvem não tem chave de idempotência e, no modo
    `grava_e_falha`, já criou a atribuição quando responde `504`.
- Decisão: repetição de cada operação diante de `503`, `504`, tempo esgotado ou conexão recusada, com
  espera exponencial (0,5 s, dobrando até 4 s) e até 8 tentativas por operação na admissão; tempo
  limite de 10 s por chamada HTTP. Uma escrita só é repetida depois de a leitura confirmar que o
  efeito não existe. As leituras não sofrem as falhas simuladas.
- `acessos.criados` lista o que o pedido criou, identificando sistema e recurso. Decisão: itens
  `"email:<email>"`, `"github:<time>"`, `"chat:<canal>"` e `"nuvem:<papel>"`, por exemplo
  `"email:carla.mendes@nimbus.dev"`, `"github:risco"`, `"chat:geral"`, `"nuvem:deploy-homolog"`;
  `acessos.revogados` fica `[]` na admissão. `[source: Contrato da API]`
- Cada chamada aos sistemas, com o resultado, vai para a trilha (F03). `[source: Requisito 7]`
- Dica do enunciado: quando um acesso duplicar, `GET /admin/registro` mostra cada tentativa com o
  efeito real, inclusive a chamada que gravou antes de responder erro; o mesmo registro denuncia
  provisionamento em fila, porque cada escrita leva cerca de 800 ms. `[source: Dicas finais]`

**Experiência (Experience):**
1. Carla Mendes (`risco`, `pleno`): a política dá conta de e-mail, GitHub `risco`, chat `geral`,
   `avisos` e `risco`, nuvem `leitura-basica`, `risco-leitura` e `deploy-homolog`; nenhum sensível.
2. Os quatro ramos começam juntos; o pedido conclui com `situacao` `concluido`, `pendencia` `null` e
   os 8 acessos em `acessos.criados`; `uv run nimbus-verificar --pessoa carla.mendes@nimbus.dev --time
   risco --cargo engenheiro-de-software --nivel pleno` sai com código 0.
3. Renata Duarte (`pagamentos`, `junior`) com o chat indisponível por 3 chamadas e a nuvem em
   `grava_e_falha` por 1: o ramo do chat repete até o sistema voltar; o da nuvem lê de novo, vê a
   atribuição gravada e não a cria outra vez; o pedido conclui com um registro por canal e uma
   atribuição por papel, e nenhuma chamada com efeito `duplicado`.

**Tratamento de erros (Error Handling):**
- `503` (indisponível, sem efeito): repete depois da espera, até o limite.
- `504` (gravou e falhou): na nuvem e no chat, a leitura seguinte mostra o efeito e a escrita não se
  repete; no e-mail, a nova tentativa recebe `409` e conta como sucesso; no GitHub, `ja_era_membro`.
- Tempo esgotado ou conexão recusada: tratado como resultado desconhecido; lê antes de repetir.
- Limite de tentativas esgotado: o pedido vai a `falhou`, a trilha mostra cada tentativa, e
  `acessos.criados` lista o que chegou a ser criado.
- `422` de um sistema (dado inválido): não se repete; o pedido vai a `falhou` com o detalhe.

### F05. Aprovação do gestor

**Consome (Consumes):**
- F02: gestor do time (id, nome, e-mail), vindo do diretório pelo MCP
- F03: registro de etapas na trilha
- F04: acessos sensíveis calculados e operações idempotentes nos sistemas

**Capacidades (Capabilities):**
- Acesso marcado como sensível só é criado depois que o gestor do time aprova. Se ele recusar, o pedido
  termina com os demais acessos criados. O bloco `sensiveis` da política marca quais acessos exigem
  aprovação (hoje `infraestrutura` em `times_github` e `deploy-producao` em `papeis_nuvem`).
  `[source: Regra de negócio 2; Os dados]`
- Os acessos sensíveis ficam pendentes até o gestor daquele time responder pela API, e a pendência diz
  quem é esse gestor. A admissão não para por causa disso: os acessos que não são sensíveis são
  criados enquanto a decisão não chega. Se o gestor aprovar, os sensíveis entram; se recusar, o pedido
  termina sem eles e sem erro. `[source: Requisito 3]`
- Decisão: um ramo de aprovação corre em paralelo aos quatro ramos comuns e pausa com `RequestInput`;
  só ele pausa, os ramos irmãos vão até o fim, e a chamada devolve depois que eles terminam.
  `[source: Requisito 3; Dicas finais]`
- Numa pendência de aprovação, a pendência traz também o gestor responsável e os acessos sensíveis em
  questão. Decisão: `{"id": "...", "tipo": "aprovacao", "mensagem": "Sofia Arantes, aprova os
  acessos sensíveis de Beatriz Nunes: github:infraestrutura, nuvem:deploy-producao?", "gestor":
  {"id": "g3", "nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"}, "acessos":
  ["github:infraestrutura", "nuvem:deploy-producao"]}`. `[source: Contrato da API]`
- A resposta é `{"aprovado": true}` ou `{"aprovado": false}` em `POST /pedidos/{pedido_id}/respostas`,
  com `200`; responder de novo a mesma pendência recebe `409` e não muda nada. `[source: Contrato da API; Passo 7]`
- Para devolver a resposta fora do `adk web`, a API envia à mesma sessão do ADK uma
  `FunctionResponse` de nome `adk_request_input` com o `interrupt_id` da pausa, que é também o `id`
  da pendência. Vale igual para as pendências `dado_faltante` de F02. `[source: Dicas finais]`
- Enquanto a espera dura, o pedido sobrevive a um reinício da API e continua de onde parou. Decisão:
  sessões do ADK em `SqliteSessionService` com `ResumabilityConfig(is_resumable=True)`, e o estado do
  pedido em `var/esteira.db`. `[source: Requisito 3]`
- Decisão: aprovado, os sensíveis são criados com as mesmas operações idempotentes de F04 (GitHub e
  nuvem em paralelo) e entram em `acessos.criados`; recusado, o pedido conclui com `situacao`
  `concluido` e a trilha registra a recusa.
- Perfis sem acesso sensível (por exemplo, `risco` `pleno`) não geram pendência de aprovação.

**Experiência (Experience):**
1. Beatriz Nunes (`plataforma`, `senior`): a resposta `201` traz `aguardando_resposta` e a pendência
   `aprovacao` com Sofia Arantes; os acessos comuns já existem; `infraestrutura` no GitHub e
   `deploy-producao` na nuvem ainda não.
2. A resposta `{"aprovado": false}` conclui o pedido; `uv run nimbus-verificar --pessoa
   beatriz.nunes@nimbus.dev --time plataforma --cargo engenheiro-de-software --nivel senior
   --sem-sensiveis` sai com código 0.
3. Tiago Prado (`plataforma`, `senior`): com a pendência aberta, a API é parada com Ctrl+C e sobe de
   novo; `GET /pedidos/{pedido_id}` ainda mostra a pendência; `{"aprovado": true}` cria os sensíveis e
   o verificador, sem a flag, sai com código 0; a mesma resposta enviada de novo recebe `409` e nada
   muda.

**Tratamento de erros (Error Handling):**
- Resposta repetida ou com `pendencia_id` de outra pendência: `409`, nada muda.
- Resposta de aprovação sem `aprovado` booleano: `422`, a pendência continua.
- Reinício da API durante a espera: a pendência continua a mesma (mesmo id) e a retomada usa a sessão
  persistida.
- Falha ao criar um sensível depois de aprovado: repetição de F04; esgotada, o pedido vai a `falhou`.

### F06. Desligamento

**Consome (Consumes):**
- F02: pedido estruturado de desligamento, com a pessoa conferida e o e-mail do diretório
- F03: registro de etapas na trilha
- F04: operações idempotentes nos sistemas e política de repetição

**Capacidades (Capabilities):**
- No desligamento, a pessoa fica sem nenhum acesso nos quatro sistemas, e ninguém mais é afetado.
  `[source: Regra de negócio 4]`
- O desligamento revoga todos os acessos da pessoa nos quatro sistemas, inclusive os sensíveis,
  considerando os times e os canais que aparecem na política. Se um sistema estiver fora do ar, o
  fluxo insiste até concluir. Acesso de outra pessoa não é tocado. `[source: Requisito 6]`
- Decisão, por sistema, operando só sobre o e-mail da pessoa:
  - E-mail: `DELETE /email/contas/{email}`; `204` e `404` contam como sucesso.
  - GitHub: para cada time que aparece em qualquer bloco da política (inclusive `sensiveis`),
    consulta `GET /github/times/{time}/membros` e, se a pessoa é membro, `DELETE
    /github/times/{time}/membros/{email}` (sempre `204`).
  - Chat: para cada canal que aparece na política, consulta o canal e, se a pessoa tem registro,
    `DELETE /chat/canais/{canal}/membros/{email}`, que remove todos os registros dela no canal.
  - Nuvem: `GET /nuvem/papeis?email=...` e `DELETE /nuvem/papeis/{id}` para cada atribuição da pessoa;
    `404` conta como sucesso.
- Decisão: roteamento no grafo por tipo de pedido; o desligamento também atende os quatro sistemas em
  ramos paralelos; repetição como em F04, com até 15 tentativas por operação (cerca de 45 s), para
  "insistir até concluir". `[source: Requisito 6]`
- `acessos.revogados` lista o que o pedido removeu, nos mesmos formatos de `criados`; `criados` fica
  `[]`. `[source: Contrato da API]`

**Experiência (Experience):**
1. "Desligamento do Marcos Vieira, último dia 30/04.": a pessoa é encontrada no diretório; os quatro
   ramos removem conta, times, registros e atribuições; o pedido conclui; `uv run nimbus-verificar
   --pessoa marcos.vieira@nimbus.dev --desligado` sai com código 0; os acessos da Priscila Alencar
   continuam intactos.
2. "Desligamento da Priscila Alencar." com o e-mail indisponível por 2 chamadas: o ramo do e-mail
   repete até remover a conta; o pedido conclui e o verificador com `--desligado` sai com código 0.

**Tratamento de erros (Error Handling):**
- Sistema indisponível (`503`): repete com espera, até 15 tentativas por operação.
- Remoção que gravou e falhou (`504`): a nova tentativa recebe `404` ou `204` sem efeito e conta como
  sucesso.
- Pessoa não encontrada no diretório: pendência `dado_faltante` pedindo o nome completo ou o e-mail.
- Limite esgotado: o pedido vai a `falhou`, com a trilha e `acessos.revogados` mostrando o que foi
  removido.

### F07. Entrega e validação ponta a ponta

**Consome (Consumes):**
- F01: comando de subida da API e lista de variáveis do `.env`
- F03: consulta da trilha pela API

**Capacidades (Capabilities):**
- Entregáveis: link do fork público do repositório base, com tudo na branch `main`, e o `README.md`
  na raiz, substituindo o enunciado. `[source: Entregável]`
- O README tem três seções. **Arquitetura** descreve o grafo do workflow, cada nó e cada agente, com o
  motivo de cada escolha. **Garantias** mostra, para cada uma das cinco, o arquivo e o trecho do
  código que a implementam e por que ela não depende do que o modelo decide. **Como rodar** traz os
  pré-requisitos, as variáveis do `.env`, os comandos para subir os serviços da Nimbus e a API.
  `[source: Entregável]`
- Os dois serviços da Nimbus sobem em terminais separados e a partir da raiz do projeto, e o endereço
  do diretório termina em `/mcp`. `[source: Dicas finais]`
- Conferências de repositório: versão exata do ADK fixada; `dados/`, `nimbus/` e `testes/` idênticos
  aos do repositório base; nenhuma chave versionada; lista de acessos calculada em código a partir de
  `dados/politica.json`, sem o modelo escolher e sem importar nada de `nimbus/`; diretório consultado
  pelo MCP; README com as seções pedidas, apontando arquivos e trechos que existem. `[source: Passo 12]`
- Decisão: um roteiro de validação executa os 12 passos do fluxo do avaliador, na ordem, a partir de
  um clone limpo, com o modelo da entrega (`gemini-3.1-flash-lite`), e confere cada verificação; ele
  roda no Windows e no Linux (WSL).
- Do ambiente limpo ao último desligamento, as cinco garantias ficam de pé em todos os passos; se
  qualquer verificação falhar, a entrega está incompleta. `[source: Fluxo do avaliador]`

**Experiência (Experience):**
1. O avaliador segue o README num clone limpo: copia `.env.example` para `.env`, preenche a chave,
   roda `uv sync`, sobe os dois serviços da Nimbus e a API.
2. Executa os passos 1 a 12 do fluxo do avaliador; todos passam.
3. Lê no README o grafo, os nós, o agente e, para cada garantia, o arquivo e o trecho que a
   implementam.

**Tratamento de erros (Error Handling):**
- Passo que falha no roteiro de validação: o roteiro para, indica o passo e a verificação, e a
  entrega não é considerada concluída.
- Cota do modelo esgotada durante a validação: tratada como problema de ambiente, nunca como defeito;
  a validação é refeita quando a cota renova.
- Referência do README a um arquivo ou trecho que não existe: o gate de documentação reprova.

## 7. Fora de escopo (Out of Scope)

**Interface e acesso**
- Interface visual: a entrega é só a API.
- Autenticação: quem chama a API é o RH, e a resposta do gestor chega pela mesma rota.

**Casos de negócio**
- Mudança de time, cargo ou nível de quem já está na empresa.
- Readmitir alguém que já foi desligado, ou admitir quem já está ativo no diretório.
- Notificação real para as pessoas envolvidas.
- Tom e redação das mensagens, fora os pontos citados no fluxo do avaliador.

**Operação**
- Reinício da API no meio da criação dos acessos. O reinício só é testado enquanto o pedido espera uma
  resposta humana.
- Dois pedidos processados ao mesmo tempo: o avaliador abre um pedido por vez.

**Qualidade e entrega**
- Testes automatizados, avaliações (evals) e deploy, como entregáveis. Os testes próprios que o
  processo de desenvolvimento usa não alteram `testes/` e não fazem parte do que é avaliado.

## 8. Grafo de dependências (Dependency Graph)

### Part 1: Tabela de dependências

| # | Feature | Priority | Dependencies |
|---|---------|----------|--------------|
| F01 | Fundação da esteira | 1 | None |
| F02 | Leitura do pedido | 1 | F01 |
| F03 | Trilha de auditoria | 1 | F01, F02 |
| F04 | Política e provisionamento paralelo | 1 | F02, F03 |
| F05 | Aprovação do gestor | 1 | F02, F03, F04 |
| F06 | Desligamento | 1 | F02, F03, F04 |
| F07 | Entrega e validação ponta a ponta | 1 | F01, F02, F03, F04, F05, F06 |

### Part 2: Foundation Features
These features set up shared project infrastructure. In a greenfield project they must be implemented sequentially before or alongside any feature that depends on them:
- **F01 Fundação da esteira** — pacote `esteira/`, dependências fixadas no `pyproject.toml`, configuração por `.env`, aplicação HTTP em `http://localhost:8000` com o comando de subida, e os bancos SQLite em `var/`

### Part 3: Execution Waves
Features within the same wave can be built in parallel. A wave starts only after every feature in earlier waves is complete.

**Note:** Foundation features (see "Foundation Features" above) cannot run in parallel in a greenfield project even if they appear together in a wave — they share scaffolding files and must be implemented sequentially until the base is in place.

- **Wave 1**: F01
- **Wave 2**: F02
- **Wave 3**: F03
- **Wave 4**: F04
- **Wave 5**: F05, F06
- **Wave 6**: F07

Decisão: F05 e F06 alteram o mesmo grafo do workflow e são implementadas em sequência (F05, depois
F06), embora estejam na mesma onda.

### Part 4: Priority levels
- **1** = Essential — product does not work without it
- **2** = Important — significant value addition
- **3** = Desirable — incremental improvement

### Part 5: Diagrama

```mermaid
graph TD
  F01[Fundação] --> F02[Leitura]
  F01 --> F03[Trilha]
  F02 --> F03
  F02 --> F04[Política]
  F03 --> F04
  F02 --> F05[Aprovação]
  F03 --> F05
  F04 --> F05
  F02 --> F06[Desligamento]
  F03 --> F06
  F04 --> F06
  F01 --> F07[Entrega]
  F02 --> F07
  F03 --> F07
  F04 --> F07
  F05 --> F07
  F06 --> F07
```

## 9. Critérios de aceite (Acceptance Criteria)

### F01. Fundação da esteira
- [ ] `uv sync` instala o projeto sem erro, com a versão exata do ADK fixada no `pyproject.toml`, na
      série 2 e igual ou superior à 2.2.0 (`google-adk==2.15.1`). `[source: Critério "uv sync instala…" (passos 1 e 12)]`
- [ ] Com os serviços da Nimbus no ar, o comando documentado (`uv run esteira-api`) sobe a API em
      `http://localhost:8000`. `[source: Critério "Os comandos do README sobem a API…" (passo 1)]`
- [ ] `GET /pedidos/{pedido_id}` com um id inexistente responde `404` com corpo JSON. `[source: Contrato da API]`
- [ ] O `.env` não está no repositório e o `.env.example` versionado lista `GOOGLE_API_KEY`,
      `GEMINI_MODELO`, `NIMBUS_SISTEMAS_URL` e `NIMBUS_DIRETORIO_URL`, sem nenhum segredo. `[source: Critério "Nenhuma chave de API está versionada…" (passo 12)]`
- [ ] `dados/`, `nimbus/` e `testes/` continuam idênticas às do repositório base, e nenhum arquivo da
      solução importa `nimbus`. `[source: Critério "As pastas dados/, nimbus/ e testes/…" (passo 12)]`
- [ ] Sem `GOOGLE_API_KEY`, a API não sobe e diz como corrigir. Decisão.
- [ ] Parada com Ctrl+C e subida de novo com o mesmo comando, a API reabre os bancos de `var/` sem
      perder pedidos. `[source: Passo 7]`

### F02. Leitura do pedido
- [ ] `POST /pedidos` com "Admissão da Carla Mendes, engenheira de software plena no time de Risco,
      início em 10/03." responde `201` com os cinco campos e `pedido` igual a `{"tipo": "admissao",
      "pessoa": "Carla Mendes", "time": "risco", "cargo": "engenheiro-de-software", "nivel": "pleno"}`.
      `[source: Critério "Um pedido completo vira pedido estruturado…" (passo 2); Contrato da API]`
- [ ] `POST /pedidos` com "Admissão do Rodrigo Salles como analista de produto pleno, começa semana
      que vem." responde `201` com `situacao` `aguardando_resposta` e `pendencia` do `tipo`
      `dado_faltante`, com `id` e `mensagem`. `[source: Critério "Um pedido sem o time gera pendência…" (passo 3)]`
- [ ] Enquanto o pedido do Rodrigo espera, `GET /admin/estado?email=rodrigo.salles@nimbus.dev` não
      traz nenhum acesso. `[source: Passo 3]`
- [ ] Responder a pendência com "É do time Jurídico" mantém `situacao` `aguardando_resposta` com uma
      nova pendência `dado_faltante`, e nada é criado. `[source: Critério "Um time que não existe no diretório gera nova pergunta…" (passo 4)]`
- [ ] Responder a nova pendência com "É do time de Dados" completa o pedido com `time` `dados`.
      `[source: Passo 4]`
- [ ] Um desligamento ("Desligamento do Marcos Vieira, último dia 30/04.") vira `{"tipo":
      "desligamento", "pessoa": "Marcos Vieira", ...}` com a pessoa conferida pelo MCP. `[source: Requisito 1; Passo 9]`
- [ ] Toda leitura de pedido gera consultas em `var/diretorio-consultas.log`. `[source: Critério "As consultas ao diretório aparecem…" (passo 11)]`
- [ ] Nenhum arquivo da solução lê `dados/diretorio.json`; o diretório é consultado pelo MCP.
      `[source: Critério "O diretório é consultado pelo MCP…" (passo 12)]`
- [ ] `POST /pedidos/{pedido_id}/respostas` com um `pendencia_id` que não é o da pendência atual
      responde `409`, e nada muda. `[source: Contrato da API]`
- [ ] O e-mail derivado segue a regra: "Carla Mendes" → `carla.mendes@nimbus.dev`, com acentos
      removidos e minúsculas. `[source: Regra de negócio 3]`
- [ ] Com o servidor MCP fora do ar, o pedido vai a `falhou` e nada é criado. Decisão.

### F03. Trilha de auditoria
- [ ] `GET /pedidos/{pedido_id}/trilha` responde `200` com a lista em ordem, cada item com horário,
      etapa e detalhe, e `404` para pedido inexistente. `[source: Contrato da API]`
- [ ] A trilha traz o pedido estruturado que o agente extraiu. `[source: Critério "A trilha traz o pedido estruturado…" (passo 11)]`
- [ ] A trilha traz as perguntas feitas ao RH e as respostas recebidas. `[source: Requisito 7]`
- [ ] Depois de reiniciar a API, a trilha continua disponível e sem entradas repetidas.
      `[source: Critério "A trilha continua disponível depois do reinício…" (passos 7 e 11)]`
- [ ] Nenhuma entrada da trilha contém a chave da API. Decisão.

### F04. Política e provisionamento paralelo
- [ ] A admissão da Carla conclui sem nenhuma pendência, e `uv run nimbus-verificar --pessoa
      carla.mendes@nimbus.dev --time risco --cargo engenheiro-de-software --nivel pleno` sai com
      código 0. `[source: Passo 2; Critério "O verificador sai com código 0…" (passos 2, 4, 7 e 8)]`
- [ ] Em `GET /admin/registro`, existem chamadas a sistemas diferentes com intervalos sobrepostos.
      `[source: Critério "No registro, chamadas a sistemas diferentes têm intervalos sobrepostos" (passo 2)]`
- [ ] Depois de "É do time de Dados", o pedido do Rodrigo conclui e o verificador, com time `dados`,
      cargo `analista-de-produto` e nível `pleno`, sai com código 0. `[source: Passo 4]`
- [ ] Com `POST /admin/falhas` `{"chat": {"modo": "indisponivel", "vezes": 3}, "nuvem": {"modo":
      "grava_e_falha", "vezes": 1}}`, a admissão da Renata Duarte (analista de produto júnior no time
      de Pagamentos) conclui. `[source: Critério "Com o chat indisponível e a nuvem gravando antes de falhar…" (passo 8)]`
- [ ] O verificador da Renata (`pagamentos`, `analista-de-produto`, `junior`) sai com código 0.
      `[source: Passo 8]`
- [ ] `GET /admin/estado?email=renata.duarte@nimbus.dev` mostra um registro por canal e uma atribuição
      por papel. `[source: Critério "O consolidado mostra um registro por canal…" (passo 8)]`
- [ ] Nenhuma chamada do registro tem efeito `duplicado`, nem durante o processo. `[source: Critério "Nenhuma chamada do registro tem efeito duplicado…" (passo 8)]`
- [ ] A lista de acessos é calculada em código a partir de `dados/politica.json`, sem importar nada de
      `nimbus/` e sem o modelo escolher. `[source: Critério "A lista de acessos é calculada em código…" (passo 12)]`
- [ ] `acessos.criados` identifica sistema e recurso de cada acesso criado, e cada chamada aos sistemas
      aparece na trilha com o resultado. `[source: Contrato da API; Requisito 7]`

### F05. Aprovação do gestor
- [ ] A admissão da Beatriz Nunes (engenheira de software sênior, Plataforma) responde `201` com
      `situacao` `aguardando_resposta` e pendência do `tipo` `aprovacao`. `[source: Critério "Perfil com acesso sensível fica aguardando o gestor…" (passo 5)]`
- [ ] A pendência identifica Sofia Arantes como gestora e lista os acessos sensíveis em questão.
      `[source: Critério "A pendência de aprovação identifica o gestor do time" (passo 5)]`
- [ ] Nesse momento os acessos não sensíveis da Beatriz já existem, e `infraestrutura` no GitHub e
      `deploy-producao` na nuvem ainda não. `[source: Passo 5]`
- [ ] Com `{"aprovado": false}`, o pedido conclui e o verificador da Beatriz com `--sem-sensiveis`
      sai com código 0. `[source: Critério "Recusa conclui o pedido sem os sensíveis…" (passo 6)]`
- [ ] Com a pendência do Tiago Prado aberta, a API é parada com Ctrl+C e sobe de novo com o mesmo
      comando, e `GET /pedidos/{pedido_id}` ainda mostra a pendência. `[source: Critério "A pendência sobrevive ao reinício da API…" (passo 7)]`
- [ ] Depois do reinício, `{"aprovado": true}` conclui o pedido e o verificador do Tiago, sem a flag,
      sai com código 0. `[source: Passo 7]`
- [ ] A mesma resposta enviada de novo recebe `409` e nada muda. `[source: Critério "Responder de novo a mesma pendência recebe 409…" (passo 7)]`
- [ ] A trilha do Tiago traz a decisão do gestor. `[source: Passo 11]`

### F06. Desligamento
- [ ] Com as falhas desligadas (`{"chat": {"modo": "nenhum"}, "nuvem": {"modo": "nenhum"}}`), o
      desligamento do Marcos Vieira conclui e `uv run nimbus-verificar --pessoa
      marcos.vieira@nimbus.dev --desligado` sai com código 0. `[source: Critério "O desligamento deixa a pessoa sem nenhum acesso…" (passo 9)]`
- [ ] Depois do desligamento do Marcos, os acessos da Priscila Alencar continuam intactos.
      `[source: Critério "Os acessos de outras pessoas continuam intactos" (passo 9)]`
- [ ] Com `{"email": {"modo": "indisponivel", "vezes": 2}}`, o desligamento da Priscila Alencar conclui
      e o verificador dela, com `--desligado`, sai com código 0. `[source: Critério "Com um sistema fora do ar, o desligamento ainda conclui sem sobra" (passo 10)]`
- [ ] `acessos.revogados` identifica sistema e recurso de cada acesso removido. `[source: Contrato da API]`

### F07. Entrega e validação ponta a ponta
- [ ] Passo 1: num clone limpo do fork, com `.env` copiado do `.env.example` e a chave preenchida,
      `uv sync` funciona, os dois serviços da Nimbus e a API sobem como o README descreve, e depois de
      `POST /admin/reset`, `GET /admin/estado?email=marcos.vieira@nimbus.dev` traz os acessos
      iniciais dele. `[source: Passo 1]`
- [ ] Passo 2: o pedido da Carla conclui sem nenhuma pendência, o verificador sai com código 0 e o
      registro mostra chamadas a sistemas diferentes com intervalos sobrepostos. `[source: Passo 2]`
- [ ] Passo 3: o pedido do Rodrigo fica `aguardando_resposta` com pendência `dado_faltante`, e o estado
      dele não traz nenhum acesso. `[source: Passo 3]`
- [ ] Passo 4: "É do time Jurídico" mantém o pedido esperando sem criar nada; "É do time de Dados" o
      conclui e o verificador do Rodrigo (`dados`, `analista-de-produto`, `pleno`) sai com código 0.
      `[source: Passo 4]`
- [ ] Passo 5: a Beatriz fica com pendência `aprovacao` que identifica Sofia Arantes, com os não
      sensíveis criados e `infraestrutura`/`deploy-producao` ausentes. `[source: Passo 5]`
- [ ] Passo 6: `{"aprovado": false}` conclui e o verificador da Beatriz com `--sem-sensiveis` sai com
      código 0. `[source: Passo 6]`
- [ ] Passo 7: a pendência do Tiago sobrevive ao Ctrl+C e à nova subida; `{"aprovado": true}` faz o
      verificador do Tiago sair com código 0; a mesma resposta de novo recebe `409` e nada muda.
      `[source: Passo 7]`
- [ ] Passo 8: com o chat indisponível por 3 e a nuvem `grava_e_falha` por 1, a Renata conclui, o
      verificador dela sai com código 0, o estado mostra um registro por canal e uma atribuição por
      papel, e nenhuma chamada tem efeito `duplicado`. `[source: Passo 8]`
- [ ] Passo 9: com as falhas desligadas, o desligamento do Marcos conclui, o verificador com
      `--desligado` sai com código 0 e os acessos da Priscila continuam intactos. `[source: Passo 9]`
- [ ] Passo 10: com o e-mail indisponível por 2, o desligamento da Priscila conclui e o verificador dela
      com `--desligado` sai com código 0. `[source: Passo 10]`
- [ ] Passo 11: a trilha do Tiago traz o pedido estruturado, a decisão do gestor e as chamadas aos
      sistemas com o resultado de cada uma, e `var/diretorio-consultas.log` tem consultas ao diretório.
      `[source: Passo 11]`
- [ ] Passo 12: versão exata do ADK fixada; `dados/`, `nimbus/` e `testes/` idênticos aos do
      repositório base; nenhuma chave versionada; acessos calculados em código a partir de
      `dados/politica.json`, sem o modelo escolher e sem importar `nimbus/`; diretório consultado pelo
      MCP; README com as seções pedidas, apontando arquivos e trechos que existem. `[source: Passo 12]`
- [ ] O `README.md` substitui o enunciado e tem as seções Arquitetura, Garantias e Como rodar; a seção
      Garantias aponta arquivos e trechos que existem no repositório. `[source: Critério "O README tem as seções Arquitetura, Garantias e Como rodar…" (passo 12); Entregável]`
- [ ] Todas as rotas seguem o contrato: caminhos, campos, formatos e códigos de status, nos passos 2 a
      11. `[source: Critério "Todas as rotas seguem o contrato…" (passos 2 a 11)]`
- [ ] O roteiro de validação passa os 12 passos no Windows e no Linux (WSL), com
      `gemini-3.1-flash-lite`. Decisão.
- [ ] Tudo está na branch `main` do fork público. `[source: Entregável]`

### Cross-Feature Integration
- [ ] A configuração e o armazenamento de F01 são os que F02 usa: um pedido aberto antes de um
      reinício é encontrado depois dele por `GET /pedidos/{pedido_id}`.
- [ ] A trilha de F03 fica no armazenamento de F01 (`var/esteira.db`): depois de um reinício, a trilha
      de um pedido anterior é devolvida igual.
- [ ] O pedido estruturado e conferido de F02 aparece na trilha de F03 como `pedido_estruturado`, e as
      perguntas e respostas de F02 aparecem como `pergunta_rh` e `resposta_rh`.
- [ ] O pedido estruturado de F02 (e-mail, time, nível) é o que F04 usa para calcular os acessos: a
      admissão da Carla gera os acessos de `risco` + `pleno` para `carla.mendes@nimbus.dev`.
- [ ] Cada chamada que F04 faz aos sistemas aparece na trilha de F03 como `chamada_sistema`, com o
      resultado.
- [ ] O gestor que F02 obtém do diretório é o que a pendência de F05 identifica (Sofia Arantes para
      `plataforma`).
- [ ] Os acessos sensíveis que F04 calcula são exatamente os que F05 deixa pendentes e lista na
      pendência, e as operações de F04 são as que criam os sensíveis aprovados.
- [ ] A decisão do gestor em F05 aparece na trilha de F03 como `decisao_gestor`.
- [ ] A pessoa e o e-mail conferidos por F02 no desligamento são os únicos afetados pelas revogações de
      F06, que usam as operações e a repetição de F04 e registram cada chamada na trilha de F03.
- [ ] O comando e as variáveis de F01 são os que o README de F07 documenta, e a trilha de F03 é a que o
      passo 11 consulta.
