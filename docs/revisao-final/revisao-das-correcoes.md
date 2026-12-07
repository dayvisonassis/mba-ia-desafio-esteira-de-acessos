### Finding Verdicts

- **I1. A model guess on the team or level passed the directory check without a question.** ADDRESSED.
  - Team: `esteira/leitura.py:141-152`. `time_citado` is looked up first. The model's `time` is accepted only when the cited term is empty or contains the team's id or name as a whole word (`_contem_palavra`/`_coerente`, `leitura.py:130-138`, regex `\b`). Otherwise the result is `Falta(campo="time", citado=citado or lido.time)`.
  - Level: `esteira/leitura.py:165-189`. When `nivel_citado` is present, the cited term decides. The accepted forms are the id, the feminine form (`-o`→`-a`) and `jr`/`pl`/`sr` (only for ids in the catalog). If no form matches, the result is a `Falta` even when `lido.nivel` is a valid id.
  - Cargo is unchanged, as the brief decided (`leitura.py:155-162`).
  - Tests: `tests/unit/test_leitura.py:174`, `:195`, `:212`, `:260`, `:284` (the last is parametrized with 4 cases). Together they cover every case the brief lists.
  - Check I ran: I read the real catalog from the session state in `var/adk-sessoes.db`, opened read-only (`mode=ro&immutable=1`). Levels are `junior, pleno, senior`. Teams are `pagamentos/Pagamentos, risco/Risco, plataforma/Plataforma, dados/Dados`. With that catalog I ran `_conferir_time`/`_conferir_nivel` offline:
    - Accepted with no question: "Risco", "time de Risco", "no time de Risco", "Dados", "É do time de Dados", "time de Pagamentos", "Plataforma.", "plena", "engenheira de software plena", "analista de produto pleno", "sênior", "júnior", "Sr.", "PL", "nível pleno".
    - Turned into a question: `risco`+"Jurídico", `dados`+"Jurídico" and `junior`+"estagiário".
  - Check I ran: I replayed the real-model reader outputs recorded in `var/adk-sessoes.db` from the earlier validation run through the new rules. All give the same result as before, so no extra question appears in the 12-step flow:
    - Carla: `risco`/"Risco", `pleno`/"plena".
    - Rodrigo, three rounds: `time=null/null`, then `null/"Jurídico"`, then `dados/"Dados"`.
    - Beatriz and Tiago: `plataforma`/"Plataforma", `senior`/"sênior".
    - Renata: `pagamentos`/"Pagamentos", `junior`/"júnior".
    - Marcos and Priscila: desligamento, so the time and level checks do not run.
- **I2. A transient Gemini 5xx killed the request.** ADDRESSED.
  - The reader now has `RetryConfig(max_attempts=3, initial_delay=1.0, exceptions=["ValidationError", "ServerError"])` (`esteira/leitura.py:119-121`).
  - The ADK matches the configured names against the exception's MRO: `.venv/Lib/site-packages/google/adk/workflow/utils/_retry_utils.py:61-65`.
  - `ServerError` goes through the ADK unwrapped. The real `Gemini` turns a 429 into `_ResourceExhaustedError(ClientError)` (`google/adk/models/google_llm.py:78`, `:408-415`). That class has no `ServerError` in its MRO, so a 429 is not retried.
  - Tests: `tests/integration/test_api_provisionamento.py:284` (503 → 2 calls, concluido) and `:300` (429 → 1 call, falhou). The `ModeloFalso.erros` field is in `tests/integration/conftest.py`, and `GATES.md` documents it.
- **M1. Revocation and provisioning stopped at the first system failure.** ADDRESSED.
  - `FalhaDeSistema.parciais`: `esteira/sistemas.py:70-77`.
  - `revogar_nuvem` tries every assignment, gathers the failures and raises with the successful ones as `parciais` (`sistemas.py:356-369`).
  - `revogar` keeps going and adds `erro.parciais` to the revoked list (`esteira/fluxo.py:291-303`). `provisionar` keeps going and still writes `criados_<sistema>` (`fluxo.py:207-223`).
  - Tests: `tests/unit/test_sistemas.py:463`, and `tests/integration/test_api_desligamento.py:150`, where the three chat channels now appear in the message.
- **M2. The README did not say how to resolve a request that ended in `falhou`.** ADDRESSED.
  - `README.md:385-387` says to open the same request again, and that this is safe because the operations are idempotent.
- **M3. Two simultaneous answers to the same pending item were not serialized.** ADDRESSED.
  - `esteira/execucao.py:175` and `:194-214`: one `asyncio.Lock` per request, created with `setdefault`. Inside the lock, `responder` re-reads the request and checks the pending item, then runs `_executar`, which writes the projection before the lock is released.
  - The routes are `async` (`esteira/api.py:122-136`), so both answers run on the same event loop.
  - The harness enters the `TestClient` (`tests/integration/conftest.py:151-152`), so the two threads in the test share one portal and one loop.
  - Test: `tests/integration/test_api_aprovacao.py:278`.
- **M5. `.env` and the data folder were resolved from the current folder.** ADDRESSED.
  - `RAIZ_PROJETO` is defined at `esteira/config.py:17`.
  - The `.env` is read from the current folder, or from the project root when there is none there (`config.py:56-59`, `:71-74`). `None` still means "no file".
  - A relative `ESTEIRA_DIR_DADOS` is resolved from the project root, and an absolute one is kept, because `/` with an absolute path replaces the root (`config.py:85`).
  - Only `config.py` reads the environment, as the `fronteiras` gate requires.
  - Tests: `tests/unit/test_config.py:178-217`.
- **M6. The audit trail did not record what the agent read in incomplete rounds.** ADDRESSED.
  - `esteira/fluxo.py:131-138` records `diretorio_consultado` with `{"consulta": "conferencia", "lido", "faltas"}` before it routes to `perguntar_rh`.
  - Node entries get a new uuid key each time (`esteira/trilha.py:93`), so `INSERT OR IGNORE` does not merge the entries of different rounds.
  - Test: `tests/integration/test_api_trilha.py:159` checks the order and the `lido`/`faltas` of both rounds.
- **M7. A README sentence over-generalized when a write is repeated.** ADDRESSED.
  - `README.md:250-255` now says chat and cloud read before they repeat a write, while e-mail and GitHub repeat their own write (`409` and `PUT`).
  - The link `#L394-L410` points to `_com_repeticao`, at `esteira/sistemas.py:394-410`.

Check I ran (README ranges): I compared every `#Lx-Ly` link in the Garantias section with the current files.
- Each changed range covers the quoted excerpt:
  - `fluxo.py#L183-L188`: the `aplicar_politica(...)` call.
  - `leitura.py#L27-L43`: `PedidoLido`.
  - `fluxo.py#L237-L271`: `aprovar_sensiveis` up to the `gather`.
  - `execucao.py#L186-L214`: `responder`.
  - `sistemas.py#L186-L219`: `garantir_chat`.
  - `sistemas.py#L221-L254`: `garantir_nuvem`.
  - `sistemas.py#L394-L410`: `_com_repeticao`.
  - `fluxo.py#L368-L388`: from `ramos = (` to the end of `Workflow(...)`.
  - `sistemas.py#L339-L369`: `revogar_nuvem`.
  - `sistemas.py#L256-L276`: `revogar_email`.
- The unchanged links `politica.py#L96-L124`, `politica.py#L134-L149` and `api.py#L68-L82` point to files the fix did not touch.

Check I ran (test claims): the report says unit 142 passed. That matches 129 (the earlier run) plus 13 new cases: 8 for I1, 1 for `revogar_nuvem` and 4 for config. The gate output lists all 10 gates passing. The tests it names match the diff. Each checklist has a "Correção (revisão final)" section with the inversion run of each test. I did not re-run the suite.

### New Breakage in the Fix Diff

- **Minor:** `README.md:78`. The `conferir_pedido` row says "O termo citado pelo RH tem precedência sobre o id do modelo: um id que não bate com o termo citado vira pergunta" with no qualifier. That holds only for time and level. The cargo still takes the model's id first (`esteira/leitura.py:155-162`). The row should say "no time e no nível".
- **Minor:** `README.md:199-207`. The `execucao.py` excerpt is no longer a verbatim copy. The M3 change moved those lines inside `async with trava:`, so in `esteira/execucao.py:199-213` they are indented 12 spaces, while the excerpt still shows 8. The `readme` gate compares stripped lines (`scripts/gates/readme.py:109-111`), so it still passes, and the range still covers the excerpt.
- **Minor:** `esteira/execucao.py:194`. `_travas` is never pruned. It also gets an entry for request ids that do not exist, because `api.py:126` calls `responder` before any existence check. The growth is negligible for this scope.
- **Minor, a direct consequence of the brief's design:** `esteira/fluxo.py:210-215` and `:293-298`. When a system stays down past the retry limit, the request now spends the full retry budget on every access of that system before it returns `falhou`. In a desligamento that is about 47.5 s for each channel or team, instead of about 47.5 s once. Nothing changes when the system comes back within the budget, which covers steps 8 and 10 of the evaluator flow.
- **Minor, cosmetic:** `esteira/sistemas.py:368`. The cloud failure message repeats the label, for example "nuvem:<email>: nuvem:<papel>: …". The implementer already noted this.
- **Minor, process:** `docs/F01-fundacao-da-esteira/unit-test.md:117` records that `test_carregar_configuracao_sem_env_em_lugar_nenhum_recusa` had no inversion of its own. The report says every new test was inverted, so the two disagree. Separately, row `:118` has nested backticks that break the Markdown.
- **Residual risk, not a defect:** in the last round of step 4, the code now relies on the model setting `time_citado` to the RH's latest term. The prompt asks for it ("copie o termo como o RH escreveu por último", `leitura.py:102-103`). If the model returned `time="dados"` with the earlier `time_citado="Jurídico"`, the request would ask again. In the recorded real-model run, that round returned `time_citado="Dados"`. The controller's planned `validar_fluxo.py` run with the real model will confirm it.

No Critical or Important breakage.

### Out-of-Scope Observations

None.

### Verdict

**Fix round:** All findings addressed, no new Critical/Important breakage.
