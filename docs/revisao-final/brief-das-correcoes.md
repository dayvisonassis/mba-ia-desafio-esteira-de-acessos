# Brief — onda de correções da revisão final (esteira de acessos da Nimbus)

Repositório: `c:\angular\MBA\desafio-esteira-de-acessos\mba-ia-desafio-esteira-de-acessos`, branch
`desenvolvimento` (HEAD atual `c22393b`). Tudo em português (código, docstrings, testes, mensagens).

A revisão final da branch está em `.superpowers/sdd/ROTEIRO/final-review-report.md` (mesma pasta deste
brief): leia as seções **I1, I2, M1, M2, M3, M5, M6, M7** inteiras antes de começar. Abaixo, a decisão
de projeto para cada uma — siga exatamente; onde algo não couber, pare e pergunte (NEEDS_CONTEXT).

A fonte normativa é `docs/ENUNCIADO.md`. Leia também `GATES.md` (perfil de testes, fixtures do harness,
gates) e `docs/regras-de-teste.md` (regras de teste do projeto, obrigatórias).

## Correções

### I1 — chute do modelo no time e no nível (`esteira/leitura.py`)

O termo citado pelo RH passa a ter precedência sobre o id que o modelo escolheu, e um id que não bate
com o termo citado vira pergunta.

`_conferir_time(lido, diretorio)`:
1. `citado = (lido.time_citado or "").strip()`. Se houver `citado`, `consultar_time(citado)`; achou →
   devolve o time achado (o termo do RH manda).
2. Se houver `lido.time`, `consultar_time(lido.time)`; achou e (`citado` vazio, ou `citado` coerente com
   o time achado) → devolve o time.
3. Senão → `Falta(campo="time", citado=citado or lido.time)`.

"Coerente": o `citado` normalizado (função `_normalizar` existente: minúsculas, sem acentos) contém,
como palavra inteira, o id ou o nome normalizado do time (ex.: "time de dados" contém "dados";
"juridico" não contém "risco"). Use fronteira de palavra (regex `\b`), não substring solta.

`_conferir_nivel(lido, catalogo)`:
1. Se houver `lido.nivel_citado`: reconheça o nível pelo termo — para cada id de `catalogo.niveis`, as
   formas aceitas são o id, a forma feminina quando o id termina em "o" (`pleno` → `plena`) e as
   abreviações `{"junior": ["jr"], "pleno": ["pl"], "senior": ["sr"]}` (só para ids que existem no
   catálogo); o nível é reconhecido se alguma forma aparece como palavra inteira no termo normalizado
   ("sênior" → "senior", "engenheira plena" → "pleno", "Sr." → "senior"). Reconheceu → devolve.
   Não reconheceu → `Falta(campo="nivel", citado=lido.nivel_citado)` — mesmo que `lido.nivel` seja um
   id válido (é o chute: "estagiário" com `nivel="junior"` → pergunta).
2. Sem `nivel_citado`: o comportamento atual (aceita `lido.nivel` se for um id do catálogo,
   normalizado; senão falta).

O cargo fica como está (decisão da revisão: a flexão de gênero torna o cruzamento frágil e o cargo não
decide acesso).

Testes de unidade (em `tests/unit/test_leitura.py`, com o `DiretorioFalso` que já existe):
`time="risco", time_citado="Jurídico"` → falta de time com citado "Jurídico" e a pergunta "O time
Jurídico não existe…"; `time="risco", time_citado="Dados"` → `dados` (o citado manda);
`time="dados", time_citado="time de Dados"` → `dados`; `nivel="junior", nivel_citado="estagiário"` →
falta de nível; `nivel_citado="Sr."` sem `nivel` → `senior`; `nivel_citado="plena"` → `pleno`. Os testes
que já existem continuam passando (confira os que usam `time_citado`/`nivel_citado`).

Depois da correção, a frase do `README.md` sobre a conferência ("o modelo pode errar ou inventar; a
conferência é determinística e diz ao RH o que não existe") passa a ser verdadeira; acrescente na
tabela de nós, na linha de `conferir_pedido`, que o termo citado pelo RH tem precedência sobre o id do
modelo e que um id que não bate com o termo citado vira pergunta.

### I2 — erro transitório do Gemini (`esteira/leitura.py`, `criar_leitor`)

`RetryConfig(max_attempts=3, initial_delay=1.0, exceptions=["ValidationError", "ServerError"])`.
O `ServerError` do google-genai cobre os 5xx; o 429 é `ClientError` e **não** pode ser repetido
(regra do projeto). O ADK casa o nome com toda a MRO da exceção (`_retry_utils.py`).

Teste de integração (onde o harness permite, com o `ModeloFalso` de `tests/integration/conftest.py`):
o modelo falso lança `google.genai.errors.ServerError(503, {...})` na primeira chamada e responde na
segunda → a admissão da Carla conclui; e um `google.genai.errors.ClientError(429, {...})` → o pedido vai
a `falhou` com **uma** chamada só ao modelo. Para isso o `ModeloFalso` pode ganhar um campo opcional com
as exceções a lançar nas primeiras chamadas (documente no docstring do harness e em `GATES.md`, seção do
harness, onde o `ModeloFalso` está descrito). Confira primeiro como a exceção lançada no
`generate_content_async` chega ao `RetryConfig` do nó do agente; se o ADK a embrulhar de um jeito que o
nome não case, pare e reporte (NEEDS_CONTEXT) com o que viu.

### M1 — falha parcial no desligamento e no provisionamento

- `esteira/sistemas.py`: `FalhaDeSistema` ganha um atributo opcional `parciais: list[Revogacao]`
  (padrão vazio). `revogar_nuvem` tenta **todas** as atribuições; acumula as falhas; no fim, se alguma
  falhou, lança `FalhaDeSistema` com o motivo de cada uma (juntos por "; ") e `parciais` = as revogações
  que deram certo.
- `esteira/fluxo.py`, função `revogar`: numa `FalhaDeSistema`, soma os `parciais` removidos aos
  revogados, guarda a mensagem e **continua** com os próximos passos (sem `break`); no fim devolve
  `falha` = as mensagens juntas por "; " (ou `None`).
- `esteira/fluxo.py`, função `provisionar`: numa `FalhaDeSistema`, guarda a mensagem e **continua** com
  os próximos acessos do sistema; no fim devolve `falha` = as mensagens juntas (ou `None`) e grava
  `criados_<sistema>` como hoje.
- Ajuste os testes que conferem a mensagem exata de falha e que mudam com isso (por exemplo,
  `tests/integration/test_api_desligamento.py::test_desligamento_com_sistema_fora_do_ar_alem_do_limite_falha_com_os_parciais`,
  onde agora os três canais do Marcos são tentados). Acrescente um teste de unidade de `revogar_nuvem`
  com uma atribuição que falha e outra que é removida (a removida aparece em `parciais`).

### M2 e M7 — README (`README.md`)

- M2: na seção "Como rodar", diga que um pedido que termina em `falhou` (um sistema fora do ar além do
  limite de tentativas) se resolve abrindo o mesmo pedido de novo, o que é seguro porque as operações são
  idempotentes (o que já existe não é criado de novo; o que já saiu não é removido de novo).
- M7: corrija a frase da Garantia 3 que generaliza ("uma escrita só se repete depois de a leitura
  confirmar…"): vale para chat e nuvem; e-mail e GitHub repetem a própria escrita, que é segura pela
  semântica deles (`409` e `PUT`).

### M3 — respostas simultâneas à mesma pendência (`esteira/execucao.py`)

Uma `asyncio.Lock` por pedido em `Esteira.responder` (dicionário `pedido_id → Lock`, criado sob
demanda): dentro da trava, relê o pedido do armazenamento, confere a pendência e executa. Assim a
segunda resposta concorrente encontra a pendência já respondida e recebe `409`. Teste de integração: duas
respostas `{"aprovado": true}` simultâneas ao pedido do Tiago (por exemplo, duas threads chamando o
`TestClient`) → uma `200`, uma `409`, e nenhum efeito `duplicado` em `GET /admin/registro`.

### M5 — `.env` e pasta de dados a partir da raiz (`esteira/config.py`)

`RAIZ_PROJETO = Path(__file__).resolve().parents[1]`. `carregar_configuracao()` sem argumento procura o
`.env` na pasta atual e, se não houver, em `RAIZ_PROJETO / ".env"`. `ESTEIRA_DIR_DADOS` relativo (o
padrão `var` incluído) é resolvido a partir de `RAIZ_PROJETO`; absoluto fica como está. Ajuste os testes
de `tests/unit/test_config.py` ao novo comportamento (o padrão deixa de ser `Path("var")` e passa a ser
`RAIZ_PROJETO / "var"`) e acrescente testes da procura do `.env` na raiz. O gate `fronteiras` exige que
só `esteira/config.py` leia o ambiente — mantenha assim.

### M6 — a trilha guarda o que o agente leu nas rodadas incompletas (`esteira/fluxo.py`)

Em `conferir_pedido`, quando faltam dados, registre `diretorio_consultado` com
`{"consulta": "conferencia", "lido": <PedidoLido sem as chaves nulas>, "faltas": [{"campo", "citado"}]}`
antes de seguir para `perguntar_rh` (a entrada da conferência completa continua como está). Ajuste os
testes da F03 que conferem a ordem das etapas do Rodrigo (`tests/integration/test_api_trilha.py`) — agora
há um `diretorio_consultado` de conferência antes de cada `pergunta_rh` — e faça um deles conferir o
`lido` e as `faltas` da primeira rodada (time ausente).

## Linhas do README

As correções deslocam linhas de `esteira/leitura.py`, `esteira/fluxo.py` e `esteira/sistemas.py`. A
seção Garantias do `README.md` aponta intervalos `arquivo.py#Lx-Ly` com trechos copiados: depois das
mudanças, confira cada link e ajuste os intervalos para que cubram exatamente o trecho citado (o gate
`readme` confere que as linhas existem e que cada linha do trecho existe no arquivo, mas não confere a
posição — confira você).

## Regras que valem para tudo

- Nunca altere nada em `dados/`, `nimbus/` e `testes/`; nunca importe `nimbus` (nem nos testes); nunca
  leia `dados/diretorio.json`.
- Os testes nunca chamam o Gemini de verdade (o harness bloqueia `googleapis.com`). **Não rode o modelo
  real** nem `scripts/validar_fluxo.py` (o controlador faz a validação com o modelo real depois).
- Os serviços da Nimbus já estão no ar (8100 e 8765) e são necessários aos testes de integração: não os
  pare, não os reinicie.
- Armadilha do Bash nesta máquina: `cd` dispara um gancho que quebra cadeias com `&&` — use
  `uv --directory <raiz>` e `git -C <raiz>`, nunca `cd`.
- Prova de que cada teste novo ou alterado pode falhar (regras E4/E5 dos test-writers do projeto):
  inverta a expectativa, rode e veja o teste falhar **na própria asserção**, restaure, rode de novo.
  Registre isso.
- Atualize os checklists de teste das features afetadas (`docs/F0*/unit-test.md`,
  `docs/F0*/integration-test.md`) com uma seção "Correção (revisão final)": testes novos ou alterados e
  as execuções (verde, vermelho, restaurado).
- Rode `uv --directory <raiz> run python scripts/run_gate.py` (os 10 gates, ~3 min) antes de commitar;
  todos precisam passar.
- Commits: um ou poucos commits com mensagem no estilo do repositório (`fix: …` em português, sem
  acentos no assunto, corpo curto), terminando com a linha
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Adicione os arquivos pelo nome (nunca
  `git add -A`/`git add .`), não pule ganchos, não troque de branch, **não dê push**.
