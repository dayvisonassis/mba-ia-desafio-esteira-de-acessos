# Pesquisa técnica — Google ADK 2.x para a esteira de acessos

Resultado da Fase 1 do [roteiro](ROTEIRO.md), feita em 2026-12-06 num laboratório separado do
projeto, com o código-fonte do ADK instalado, a documentação oficial (servida pelo context7) e
três protótipos executados contra os serviços reais da Nimbus. Cada conclusão abaixo foi observada
rodando, não deduzida da documentação.

## Versão do ADK

- Publicadas na série 2: de 2.0.0 (19/05/2026) a 2.16.0 (03/12/2026).
- **Escolhida: `google-adk==2.15.1`** (25/11/2026), uma versão de correção madura. A 2.16.0 saiu três
  dias antes da pesquisa. A 2.2.0 (a do curso) é anterior a vários meses de correções em workflow e
  retomada. A escolhida cumpre a exigência: série 2, ≥ 2.2.0, versão exata fixada.
- Ela exige `mcp>=1.24` no extra `mcp`, compatível com o `mcp>=1.20,<2` que o `pyproject.toml`
  base já declara (o resolvedor escolhe uma versão 1.x ≥ 1.24).

## Modelo Gemini

Chave do Google AI Studio testada em 2026-12-06:

| Modelo | Situação | Latência (extração) | Acerto nos 9 casos do fluxo do avaliador | Preço pago (entrada / saída, por 1M tokens) |
|---|---|---|---|---|
| `gemini-2.5-flash`, `gemini-2.5-flash-lite` | 404: "no longer available to new users" | — | — | — |
| `gemini-3.1-flash-lite` | disponível | 0,7–1,2 s | 9/9 | US$ 0,25 / US$ 1,50 |
| `gemini-3.5-flash-lite` | disponível | 0,7–1,0 s | 9/9 | US$ 0,30 / US$ 2,50 |
| `gemini-3.5-flash`, `gemini-3.8-flash` | disponíveis | 4–5 s | não testados no agente | mais caros |

No plano gratuito os modelos testados não cobram. **Decisão:** `gemini-3.1-flash-lite`, o mais
barato que cumpre a tarefa (pedido do usuário), é o padrão da entrega e o modelo da validação
final. Durante o desenvolvimento, as checagens com modelo real usam `gemini-3.5-flash-lite`, para
preservar a cota diária do modelo da entrega, como o enunciado recomenda. Os modelos 2.5 ficam
descartados, porque o avaliador provavelmente usa uma conta nova.

Os nove casos: os sete pedidos do fluxo do avaliador e as duas respostas do Rodrigo ("É do time
Jurídico", "É do time de Dados"). Os dois modelos mapearam "engenheira" para `engenheiro-de-software`,
"plena" para `pleno` e "sênior" para `senior`, e devolveram `null` (sem chute) para o time
"Jurídico", que não existe.

## O que o ADK 2.x oferece e como se comportou

| Necessidade do desafio | Recurso do ADK 2.15.1 | Observado no protótipo |
|---|---|---|
| Grafo do workflow | `Workflow(name=..., edges=[...])`; nós são funções Python, agentes ou `@node(...)` | nós de função recebem `node_input` (saída do anterior), `ctx: Context` e, pelo nome, chaves de `ctx.state` |
| Ramos paralelos e junção (garantia 4) | uma tupla de nós numa aresta abre os ramos; `JoinNode` espera todos e entrega um dicionário `{nome_do_nó: saída}` | as quatro escritas na Nimbus começaram no mesmo milissegundo e terminaram ~800 ms depois, com intervalos sobrepostos no `/admin/registro` |
| Pausa por resposta humana (garantia 2) | o nó faz `yield RequestInput(interrupt_id=..., message=..., payload=...)`; com `@node(rerun_on_resume=True)` ele roda de novo na retomada e lê a resposta em `ctx.resume_inputs[interrupt_id]` | a pausa vira uma chamada de função `adk_request_input` com `long_running_tool_ids`; **só o ramo pausa**, os irmãos vão até o fim |
| Retomada pela API, fora do `adk web` | o cliente manda, na mesma sessão, `types.FunctionResponse(id=<interrupt_id>, name="adk_request_input", response={...})` como `new_message` de `Runner.run_async` | funciona; o ADK tem o auxiliar `create_request_input_response` com esse formato |
| Sobreviver ao reinício (garantia 2) | `SqliteSessionService(caminho)` + `App(..., resumability_config=ResumabilityConfig(is_resumable=True))` | **retomada num processo novo funcionou**: os nós concluídos não reexecutaram (o registro da Nimbus não ganhou chamadas), suas saídas foram reaproveitadas do histórico, e a junção recebeu todas |
| Roteamento (admissão × desligamento, dado faltante) | o nó faz `yield Event(route="nome", output=...)`; a aresta leva um dicionário `{rota: destino}` (e `DEFAULT_ROUTE`) | laço de dado faltante funcionou em três processos: pergunta → "Jurídico" → nova pergunta → "Dados" → segue |
| Agente com saída estruturada | `Agent(name, model, instruction, output_schema=ModeloPydantic)` como nó; a saída vira o `node_input` do próximo | campos opcionais precisam de `default=None`: o modelo omite campos nulos e a validação falha sem o padrão |
| Política de repetição (garantia 3) | `@node(retry_config=RetryConfig(max_attempts, initial_delay, backoff_factor, max_delay, jitter, exceptions))` repete o nó quando ele lança exceção | o nó falhou duas vezes e concluiu na terceira; repetir o nó inteiro só é seguro se cada operação dele for idempotente |
| Trilha (hooks e plugins) | `BasePlugin` com `on_user_message_callback`, `on_event_callback`, `before/after_model_callback`, `before/after_tool_callback`, `on_*_error_callback`, `after_run_callback`; não há gancho por nó | o plugin vê as mensagens do usuário (inclusive as respostas de pausa), as saídas dos nós e as chamadas `adk_request_input` |

## Armadilhas encontradas

1. **Eventos reapresentados na retomada.** Ao retomar, o ADK reapresenta os eventos já ocorridos
   (sem chamar o modelo de novo), e o `on_event_callback` do plugin os recebe outra vez. A trilha
   gravada pelo plugin usa uma chave estável (caminho do nó, `interrupt_id`) com inserção que ignora
   repetição. Nós de código não reexecutam na retomada; o que eles gravam não duplica.
2. **A saída do agente não deve ser a única fonte da trilha** (dica do enunciado). O pedido
   estruturado entra na trilha pela saída do nó de código que o confere no diretório, não pelo
   evento do agente.
3. **Ferramenta + saída estruturada em modelo pequeno.** O enunciado avisa que modelos pequenos
   devolvem resposta vazia depois de chamar ferramenta. Por isso o diretório é consultado por
   código, pelo servidor MCP (`listar_times`, `listar_cargos`, `consultar_time`,
   `consultar_colaborador`), e o agente recebe os ids válidos na instrução e só interpreta o texto. O
   enunciado permite: "Essa conferência pode ser feita pelo agente ou por código, desde que passe
   pelo servidor MCP".
4. **Cliente MCP.** `mcp.client.streamable_http.streamablehttp_client("http://localhost:8765/mcp")` +
   `ClientSession`; o resultado estruturado vem em `CallToolResult.structuredContent`. Cada consulta
   aparece em `var/diretorio-consultas.log`.

## Semântica dos sistemas da Nimbus que o desenho precisa respeitar

Lida em `nimbus/sistemas.py` e `nimbus/estado.py`, sem importar nada de lá.

| Sistema | Escrita repetida | Depois de 504 (`grava_e_falha`) | Estratégia de idempotência |
|---|---|---|---|
| E-mail | `POST` responde 409 se a conta existe | a conta existe; o próximo `POST` dá 409 (`ja_existia`) | 201 e 409 contam como sucesso; `DELETE` com 204 ou 404 conta como sucesso |
| GitHub | `PUT` sempre 200 | o membro existe; o próximo `PUT` dá `ja_existia` | idempotente por natureza; `DELETE` sempre 204 |
| Chat | `POST` cria um registro novo a cada chamada (`duplicado` se a pessoa já está no canal), salvo repetição com a mesma `Idempotency-Key` | o registro existe e a chave ficou gravada | consultar o canal (`GET`) antes; se ausente, `POST` com chave determinística por pessoa e canal |
| Nuvem | `POST` cria uma atribuição nova a cada chamada; sem chave de idempotência | **a atribuição existe** e um novo `POST` registraria `duplicado` | sempre consultar (`GET /nuvem/papeis?email=`) antes de cada tentativa e só criar o papel ausente; na revogação, apagar por id cada atribuição listada |

As falhas (`indisponivel` = 503 sem efeito; `grava_e_falha` = efeito aplicado e 504; `lento`) valem
para as escritas, inclusive as remoções, e não afetam as leituras. O efeito é aplicado **antes**
da espera de ~800 ms, então uma leitura feita depois de um erro ou de um tempo esgotado já enxerga o
que a escrita aplicou.
