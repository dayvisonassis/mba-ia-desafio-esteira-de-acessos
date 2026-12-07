# Revisão final da entrega — esteira de acessos da Nimbus

Faixa revisada: `9acdff9..8a10a1e` (branch `desenvolvimento`). Autoridade: `docs/ENUNCIADO.md`.

Como foi feita, em passadas:
1. Li o enunciado inteiro.
2. Li todo o código de produção em `esteira/`: `fluxo.py`, `execucao.py`, `api.py`, `sistemas.py`,
   `politica.py`, `leitura.py`, `diretorio.py`, `trilha.py`, `armazenamento.py`, `modelos.py`,
   `config.py`, `principal.py`, `pessoas.py` e `aprovacao.py`.
3. Li o "mundo" do repositório base (`nimbus/sistemas.py`, `estado.py`, `diretorio_mcp.py`,
   `verificar.py`, `dados/*.json`) para conferir o comportamento real de cada sistema diante de
   `indisponivel`, `grava_e_falha` e `lento`.
4. Conferi o README contra o código, incluindo cada intervalo `#Lx-Ly` e cada trecho citado.
5. Li `scripts/validar_fluxo.py`, os gates `readme.py` e `fronteiras.py`, o harness de integração e
   `tests/unit/test_leitura.py`.
6. Conferi `pyproject.toml`, `uv.lock` (`google-adk` 2.15.1, `mcp` 1.30.0), `.env.example` e
   `.gitignore`.
7. Conferi as pastas protegidas: `git diff --stat 9acdff9 8a10a1e -- dados nimbus testes` saiu vazio.
8. Procurei chaves no histórico da branch: nenhum `AIza…` nem `AQ.…` em `git log -p`, e nenhum `.env`,
   `.db` ou `.log` adicionado.
9. Rodei a suíte de unidade offline: **129 passed**.
10. Conferi no código instalado o comportamento padrão de repetição do ADK e do google-genai.

Não executei o modelo real nem mexi nos serviços da Nimbus.

## Strengths

- **A fronteira entre modelo e código está bem traçada.** O agente devolve só um `PedidoLido`
  (`esteira/leitura.py:26-42`), um esquema sem nenhum campo de acesso. Times, cargos e níveis válidos
  vêm do MCP. O pedido é conferido por código (`conferir`, `leitura.py:156-209`). A política é um
  módulo puro, sem ADK e sem genai (`politica.py:96-124`), e o gate de AST `fronteiras` garante isso.
  O e-mail do desligamento vem do diretório, nunca do texto. Uma injeção de prompt no texto do RH não
  tem por onde acrescentar acesso.
- **A garantia 3 está bem resolvida, sistema por sistema** (`sistemas.py`):
  - chat e nuvem leem antes de cada escrita, e o chat ainda manda uma `Idempotency-Key`
    determinística;
  - e-mail (`409`) e GitHub (`ja_era_membro`) contam a repetição como sucesso;
  - a flag `aplicou` separa "criado por mim" de "já existia".
  Conferi com o simulador real: `grava_e_falha` e `lento` aplicam o efeito *antes* de responder ou
  dormir, então a leitura seguinte sempre enxerga o efeito e nenhum caminho gera `duplicado`. Não há
  "cria o repetido e limpa depois".
- **O grafo é limpo.** Os quatro ramos de provisionamento, mais o de aprovação, ficam numa tupla com
  `JoinNode`. Os ramos de revogação espelham essa estrutura. Uma falha vira dado (`{"falha": ...}`) e
  não cancela os ramos irmãos no meio de uma escrita (`fluxo.py:193-215`, `327-357`).
- **A aprovação aguenta o reinício por construção.** O id da pausa nasce em `calcular_acessos`, cuja
  saída fica persistida (`fluxo.py:183-188`). `aprovar_sensiveis` usa `rerun_on_resume=True`. As
  sessões ficam em `SqliteSessionService` com `ResumabilityConfig(is_resumable=True)`. O `409` nasce
  da pendência gravada (`execucao.py:188-196`). Só o booleano estrito `true` cria sensível
  (`StrictBool` + `is True`).
- **A trilha é sólida.** Ela é durável (SQLite), tem chaves estáveis que absorvem os eventos que o ADK
  reapresenta na retomada (`UNIQUE` + `INSERT OR IGNORE`) e mascara segredos (`trilha.py:54-71`). O
  pedido estruturado entra pelo nó de código, contornando a dica do enunciado de que a saída do
  agente não chega ao plugin.
- **O contrato da API está fiel.** O objeto de cinco campos é igual nas três rotas, e os códigos
  404, 409 e 422 estão em JSON. A pendência de aprovação traz o `gestor` `{id, nome, email}` e os
  `acessos`.
- **O README está correto.** Conferi à mão cada link `#Lx-Ly` da seção Garantias contra o código, e
  todos batem. O gate `readme` ainda confere que cada linha de trecho existe no arquivo citado. As
  três seções cumprem o parágrafo "Entregável".
- **A engenharia de apoio é boa.** São 10 gates, entre eles: pastas protegidas contra `9acdff9`,
  segredos no histórico, ADK fixado e fronteiras por AST. Os testes de integração rodam contra os
  serviços reais, com um dublê do modelo no ponto de troca, e bloqueiam a resolução de DNS de
  `googleapis.com`. `validar_fluxo.py` reproduz os 12 passos com Ctrl+C de verdade.

## Issues

### Critical (Must Fix)

Nenhum. Percorri os 27 critérios de aceite e os 12 passos do avaliador contra o código, e não achei
nenhuma divergência do enunciado.

### Important (Should Fix)

**I1. Um "chute" do modelo sobre o time (ou o nível) passa pela conferência sem pergunta.
`esteira/leitura.py:127-133` (time) e `146-153` (nível).**

- **O que está errado.** `_conferir_time` testa `lido.time` *antes* de `lido.time_citado` e aceita o
  primeiro que o diretório reconhece. Se o modelo traduz um termo que não existe para um id válido
  parecido, por exemplo "Jurídico" → `risco` ou "Financeiro" → `pagamentos`, devolvendo
  `time="risco", time_citado="Jurídico"`, o MCP acha `risco` e o pedido segue sem pergunta.
  `_conferir_nivel` tem a mesma ordem: com `nivel="junior", nivel_citado="estagiário"`, o nível é
  aceito.
- **Por que importa.**
  - É exatamente o critério "Um time que não existe no diretório gera nova pergunta em vez de chute"
    (passo 4).
  - O enunciado avisa que o avaliador "pode variar a redação dos pedidos", e que modelos menores
    "trocam cargo e nível".
  - Time e nível decidem os acessos. Um nível trocado para `senior`, por exemplo, abre um pedido de
    `deploy-producao`.
  - Hoje a garantia contra o chute depende só da instrução do prompt ("Nunca invente nem chute um
    id").
  - O README (linha 73) promete mais do que o código entrega: "o modelo pode errar ou inventar; a
    conferência é determinística e diz ao RH o que não existe".
  - Nenhum teste cobre o caso: `tests/unit/test_leitura.py` só testa `time_citado` com `time=None`.
- **Como corrigir.**
  - Quando `time_citado` vier preenchido, aceite `lido.time` só se o termo citado for coerente com
    ele. Por exemplo, `_normalizar(time_citado)` contém o id ou o nome normalizado do time
    ("time de Dados" ⊃ "dados"; "Jurídico" não contém nenhum).
  - Caso contrário, devolva `Falta(campo="time", citado=time_citado)`.
  - Faça o mesmo para o nível, normalizando "sênior/plena/júnior" para o masculino.
  - O cargo pode ficar como está: a flexão de gênero torna o cruzamento frágil, e o cargo não muda
    acesso.
  - Acrescente os testes de unidade `time="risco", time_citado="Jurídico"` → pergunta e
    `nivel="junior", nivel_citado="estagiário"` → pergunta.

**I2. Um erro transitório do Gemini (5xx) mata o pedido de vez.
`esteira/leitura.py:111-119` e `esteira/api.py:72`.**

- **O que está errado.**
  - O modelo é passado como string. O `Gemini` do ADK nasce com `retry_options=None`
    (`google/adk/models/google_llm.py:191`), e o google-genai, com `None`, para depois de 1 tentativa
    (`google/genai/_api_client.py:677-678`).
  - O `RetryConfig` do agente repete só `ValidationError`.
  - Um único `503 UNAVAILABLE` ("model overloaded", comum em modelos preview e flash-lite) ou um 500
    vira exceção. `_executar` projeta o pedido como `falhou`.
  - Na resposta a uma pendência, o pior acontece: a pendência some (`projetar(falhou=True)`), e a
    próxima resposta do RH recebe `409`. O pedido não tem como continuar.
- **Por que importa.**
  - O fluxo do avaliador faz cerca de 9 chamadas ao modelo, e "se qualquer verificação falhar, a
    entrega está incompleta".
  - Um soluço do provedor nos passos 2, 4, 7, 8, 9 ou 10 reprova o passo, sem defeito nenhum no
    código.
  - Quem usa a API espera que uma falha passageira do provedor não destrua um pedido que esperava o RH.
- **Como corrigir.** Uma linha resolve:
  - ou `RetryConfig(max_attempts=3, initial_delay=1.0, exceptions=["ValidationError", "ServerError"])`;
  - ou montar `Gemini(model=..., retry_options=types.HttpRetryOptions(attempts=3, http_status_codes=[500, 502, 503, 504]))`
    em `api.py`.
  Mantenha o 429 sem repetição, conforme a regra do projeto ("429 é ambiente, não repetir em laço").
  Um teste de integração com o `ModeloFalso` lançando um `ServerError` na primeira chamada fecha o
  caso.

### Minor (Nice to Have)

**M1. A revogação para na primeira falha do sistema e não tenta o resto.
`esteira/fluxo.py:285-290` e `esteira/sistemas.py:356-361`.**

- **O que acontece.** `revogar` faz `break` no primeiro `FalhaDeSistema`, então os times e canais
  seguintes daquele sistema nunca são tentados. O laço de `revogar_nuvem` também propaga a primeira
  falha. Com isso, as atribuições restantes não são removidas, e as que já foram removidas somem de
  `acessos.revogados`, porque a lista é descartada junto com a exceção.
- **Por que importa.** No desligamento, o caminho crítico de segurança do enunciado, o esperado é
  remover o máximo possível e relatar o que faltou.
- **Como corrigir.** Continue o laço, acumule as falhas e devolva os revogados parciais. O mesmo vale,
  com menos peso, para `provisionar` (`fluxo.py:202-212`).

**M2. "Insiste até concluir" tem teto, e o README não diz o que fazer depois.**
`sistemas.py:103` usa `tentativas_revogacao=15`, cerca de 48 s de espera.

- **O que acontece.** Esgotado o teto, o pedido fica `falhou`, terminal, e não há rota para retomar.
- **Situação.** A decisão está registrada no roteiro e é defensável, porque a chamada HTTP é
  síncrona.
- **Como corrigir.** Na seção "Como rodar", diga ao operador que um desligamento `falhou` se resolve
  abrindo um novo pedido de desligamento, que é seguro porque as operações são idempotentes.

**M3. Duas respostas simultâneas à mesma pendência não são serializadas.
`esteira/execucao.py:184-206`.**

- **O que acontece.** Num duplo clique, por exemplo, as duas requisições passam pela checagem da
  pendência gravada e retomam a mesma sessão ao mesmo tempo. A criação dos sensíveis na nuvem
  (GET → POST) pode rodar duas vezes em paralelo, e a segunda leva efeito `duplicado`.
- **Situação.** Concorrência está fora do escopo ("um pedido por vez"), e o passo 7 testa só a
  repetição sequencial.
- **Como corrigir.** Um `asyncio.Lock` por pedido em `Esteira.responder`, relendo a pendência dentro
  da trava, garante o 409 também sob concorrência.

**M4. A admissão não confere se o e-mail derivado já pertence a um colaborador ativo.
`esteira/leitura.py:200-209`.**

- **O que acontece.** Admitir um homônimo (por exemplo "Marcos Antônio Vieira" → `marcos.vieira@`)
  reaproveita a conta existente (`409` → `ja_existia`) e põe os acessos do novo time no e-mail de
  outra pessoa ativa.
- **Situação.** "Admitir quem já está ativo" está fora do escopo, mas um homônimo é outra pessoa.
- **Como corrigir.** Chamar `consultar_colaborador(email)` na conferência e perguntar ao RH quando
  houver colaborador ativo com esse e-mail.

**M5. O `.env` e a pasta `var` são resolvidos a partir da pasta atual.
`esteira/config.py:54` e `:72`.**

- **O que acontece.** `uv run esteira-api` disparado de uma subpasta (o uv acha o projeto subindo as
  pastas) não acha o `.env` e diz "Defina GOOGLE_API_KEY no arquivo .env", mesmo com a chave
  definida.
- **Como corrigir.** Resolver a partir da raiz do projeto, como `CAMINHO_POLITICA` já faz, ou citar a
  pasta atual na mensagem.

**M6. A trilha não guarda o que o agente leu nas rodadas incompletas.
`esteira/fluxo.py:127-134`.**

- **O que acontece.** `pedido_estruturado` só é registrado quando o pedido fica completo. Na trilha do
  Rodrigo não aparece que o agente leu `time_citado="Jurídico"`. O passo 11 confere o Tiago, que é
  completo, então nada reprova.
- **Por que importa.** O requisito 7 pede "o pedido estruturado que o agente extraiu".
- **Como corrigir.** Incluir o pedido parcial e as faltas no detalhe de `pergunta_rh`, ou numa etapa
  própria.

**M7. Uma frase do README generaliza demais (`README.md:251-253`).**

- **O que acontece.** O texto diz "uma escrita só se repete depois de a leitura confirmar que o
  efeito não existe". Isso vale para chat e nuvem. E-mail e GitHub repetem a escrita sem ler, o que é
  seguro pela semântica deles (409 e PUT).
- **Como corrigir.** Ajustar a frase.

## Declined to judge

1. **Desligar alguém admitido pela própria esteira.** A pessoa não está no diretório, que é estático
   e somente leitura, então o pedido pergunta para sempre. O enunciado manda conferir a pessoa no
   diretório no desligamento, e o avaliador só desliga quem está nele.
2. **Reinício da API durante o provisionamento.** O pedido ficaria `aguardando_resposta` sem
   pendência. Fora de escopo pelo enunciado.
3. **Dois pedidos diferentes ao mesmo tempo.** Fora de escopo pelo enunciado. A resposta duplicada
   simultânea à mesma pendência ficou registrada como M3.
4. **Qualquer um pode aprovar pela API.** Autenticação está fora de escopo; o próprio enunciado diz
   que a resposta do gestor chega pela mesma rota.
5. **Readmissão e admissão de quem já está ativo.** Fora de escopo. O homônimo, que é outra pessoa,
   ficou registrado como M4.
6. **O modelo confundir o tipo** (admissão ↔ desligamento) e acabar revogando alguém do diretório.
   O enunciado atribui o tipo ao agente e não pede confirmação. O código limita o alcance a pessoas
   encontradas no diretório pelo nome completo ou pelo e-mail.
7. **A API escuta só em `127.0.0.1`.** Clientes que resolvem `localhost` para `::1` primeiro, sem
   happy-eyeballs (httpx no Windows), pagam latência, mas não falham. Os serviços do repositório base
   fazem o mesmo.
8. **Tom e redação das mensagens.** Fora de escopo.
9. **Precedência 422 × 404** em `POST /pedidos/{id}/respostas` com corpo inválido e pedido
   inexistente. O contrato não define, e é o padrão do FastAPI.
10. **Instalação não editável** (`uv sync --no-editable`) quebraria `CAMINHO_POLITICA`. O enunciado
    manda `uv sync` padrão, que é editável.
11. **Cargo sem cruzamento com `cargo_citado`.** A flexão de gênero torna o cruzamento frágil, e o
    cargo não decide acesso. Por isso o I1 cobre só time e nível.
12. **Nuvem com POST atrasado na rede** (a requisição chega ao servidor depois do timeout do cliente
    e da leitura seguinte). É inerente a um sistema sem chave de idempotência. O simulador aplica o
    efeito ao receber a requisição, e o timeout de 10 s cobre o modo `lento`.
13. **Pedir a aprovação do gestor quando um ramo comum já falhou** e o pedido vai terminar `falhou`.
    É uma questão de experiência de uso, sem efeito nas garantias.
14. **`CLAUDE.md` no `.gitignore`.** Inofensivo para a entrega.
15. **A escolha do modelo** (`gemini-3.1-flash-lite`) e a latência. É decisão do implementador,
    validada nos dois clones limpos. Não executei o modelo.

## Recommendations

- Corrigir I1 e I2 antes do merge. As duas correções são pequenas, locais e cobertas por teste de
  unidade ou integração com o dublê, e reduzem o risco de um passo do avaliador falhar por variação
  de redação ou por instabilidade do provedor.
- Depois das correções, rodar de novo `scripts/run_gate.py` e uma passada do
  `scripts/validar_fluxo.py`, já que a mudança no I1 toca o passo 4.
- Ajustar a linha 73 do README junto com o I1, para que o texto descreva o que o código garante.
- Lembrete do "Entregável": tudo precisa estar na `main` do fork público. Por enquanto, a branch é
  `desenvolvimento` com PR pendente.

## Assessment

**Ready to merge?** With fixes

**Reasoning:** Do código, a entrega cumpre os 27 critérios e os 12 passos, e as cinco garantias valem
por construção. As duas falhas Important (o chute do modelo no time e no nível não é barrado pelo
código, e não há repetição para um 5xx transitório do Gemini) são baratas de corrigir e afastam os
riscos mais prováveis de reprovação num passo do avaliador.
