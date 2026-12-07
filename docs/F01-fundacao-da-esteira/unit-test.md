# Checklist de testes de unidade — F01 Fundação da esteira

Escrito pelo `unit-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/config.py — `tests/unit/test_config.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `carregar_configuracao` | só `GOOGLE_API_KEY` definida | nenhum (ambiente por `monkeypatch`) | `Configuracao` com `gemini-3.1-flash-lite`, `http://127.0.0.1:8100`, `http://127.0.0.1:8765/mcp`, `Path("var")`, `127.0.0.1`, `8000` | `test_carregar_configuracao_aplica_os_padroes_quando_so_a_chave_existe` |
| `carregar_configuracao` | todas as variáveis definidas | ambiente | modelo, URLs e pasta com os valores das variáveis | `test_carregar_configuracao_usa_cada_variavel_definida` |
| `carregar_configuracao` | variável opcional vazia ou só espaços | ambiente | volta ao padrão | `test_carregar_configuracao_volta_ao_padrao_quando_a_variavel_esta_vazia` |
| `carregar_configuracao` | chave com espaços em volta | ambiente | chave sem os espaços | `test_carregar_configuracao_remove_espacos_em_volta_da_chave` |
| `carregar_configuracao` | chave ausente | ambiente | `ConfiguracaoInvalida` com "Defina GOOGLE_API_KEY … README" | `test_carregar_configuracao_recusa_quando_a_chave_esta_ausente` |
| `carregar_configuracao` | chave vazia | ambiente | `ConfiguracaoInvalida` com a mensagem | `test_carregar_configuracao_recusa_quando_a_chave_esta_vazia[vazia]` |
| `carregar_configuracao` | chave só com espaços | ambiente | `ConfiguracaoInvalida` com a mensagem | `test_carregar_configuracao_recusa_quando_a_chave_esta_vazia[so-espacos]` |
| `carregar_configuracao` | `.env` existe | `load_dotenv` falso no módulo `esteira.config`; caminho falso | `load_dotenv(caminho, override=False)` uma vez; a chave do arquivo é usada | `test_carregar_configuracao_le_o_env_existente_sem_sobrescrever_o_ambiente` |
| `carregar_configuracao` | `.env` não existe | `load_dotenv` falso; caminho falso | `load_dotenv` não é chamado | `test_carregar_configuracao_ignora_env_inexistente` |
| `carregar_configuracao` | `arquivo_env=None` | `load_dotenv` falso | `load_dotenv` não é chamado | `test_carregar_configuracao_nao_le_arquivo_quando_recebe_none` |
| `Configuracao.__repr__` | chave definida | nenhum | a chave não aparece no texto | `test_configuracao_nao_mostra_a_chave_na_representacao` |
| `Configuracao.caminho_banco` / `caminho_sessoes` | pasta `base` | nenhum | `base/esteira.db` e `base/adk-sessoes.db` | `test_configuracao_monta_os_caminhos_dos_bancos_na_pasta_de_dados` |

### Notas

- Arquivo de linguagem aplicado: `references/languages/python.md`. Perfil de testes lido do
  `GATES.md` (suíte `unit`, pytest 9.1 com pytest-asyncio, `--import-mode=importlib`).
- Regras do projeto (`docs/regras-de-teste.md`) seguidas: nenhum import de `nimbus`, nenhuma rede.
- O sistema de arquivos não é tocado (PY-5): o `.env` entra por um caminho falso com `is_file()` e
  pelo `load_dotenv` trocado no módulo da unidade, que o consulta em tempo de execução (I3).
- O ambiente é limpo por uma fixture automática do arquivo, com `monkeypatch.delenv`, para as cinco
  variáveis lidas; nada é deixado para outro teste (C1, F5).
- Os valores esperados vêm do contrato da F01 (CFG-01) e da spec, escritos como literais (V5).

### Execução

| Lote | Comando | Executados | Resultado | Tempo |
|---|---|---|---|---|
| 1 (12 testes) | `uv run python -m pytest tests/unit/test_config.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 12 | 12 passaram | 0,08 s |
| 1 — vermelho (E4) | mesmo comando, com cada expectativa invertida | 12 | 12 falharam, todos em `AssertionError` na asserção (ou `Regex pattern did not match` nos erros esperados) | 0,11 s |
| 1 — restaurado | mesmo comando, arquivo restaurado da cópia fora do repositório | 12 | 12 passaram | 0,05 s |
| suíte | `uv run python scripts/run_gate.py unit` | 12 | 12 passaram | 0,06 s (sessão) |

## esteira/modelos.py — `tests/unit/test_modelos.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `RegistroPedido.para_resposta` | registro concluído | nenhum | chaves exatas `pedido_id`, `situacao`, `pendencia`, `pedido`, `acessos` | `test_para_resposta_tem_exatamente_os_cinco_campos_do_contrato` |
| `RegistroPedido.para_resposta` | registro com pedido e acessos criados | nenhum | JSON igual ao exemplo do contrato (`pendencia` nula, `revogados` vazio) | `test_para_resposta_copia_situacao_pedido_e_acessos_do_registro` |
| `PedidoEstruturado` | time desconhecido | nenhum | as cinco chaves, `time` com `null` | `test_pedido_estruturado_mantem_as_cinco_chaves_com_null_quando_desconhecidas` |
| `PendenciaDadoFaltante` | pergunta ao RH | nenhum | só `id`, `tipo` = `dado_faltante`, `mensagem` | `test_pendencia_dado_faltante_tem_so_id_tipo_e_mensagem` |
| `PendenciaAprovacao` | decisão do gestor | nenhum | `id`, `tipo` = `aprovacao`, `mensagem`, `gestor`, `acessos` | `test_pendencia_aprovacao_traz_o_gestor_e_os_acessos_sensiveis` |
| `RegistroPedido.pendencia` | dicionário com `tipo` `aprovacao` | nenhum | instância de `PendenciaAprovacao` | `test_registro_reconhece_a_pendencia_de_aprovacao_pelo_campo_tipo` |
| `RegistroPedido.pendencia` | dicionário com `tipo` `dado_faltante` | nenhum | instância de `PendenciaDadoFaltante` | `test_registro_reconhece_a_pendencia_de_dado_faltante_pelo_campo_tipo` |
| `RegistroPedido.situacao` | valor fora de `aguardando_resposta`/`concluido`/`falhou` | nenhum | `ValidationError` sobre `situacao` | `test_registro_recusa_situacao_fora_do_contrato` |
| `RegistroPedido.pendencia` | `tipo` desconhecido | nenhum | `ValidationError` sobre `pendencia` | `test_registro_recusa_pendencia_de_tipo_desconhecido` |

### Notas

- A unidade é lógica pura, sem fronteira: nenhum dublê (I7). Os testes conferem a forma que o
  contrato da API define (seção "Contrato da API" do enunciado e MOD-01), não o pydantic (F4).
- Valores esperados escritos como literais, do contrato e do exemplo do enunciado (V5).

### Execução

| Lote | Comando | Executados | Resultado | Tempo |
|---|---|---|---|---|
| 2 (9 testes) | `uv run python -m pytest tests/unit/test_modelos.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 9 | 9 passaram | 0,20 s |
| 2 — vermelho (E4) | mesmo comando, com cada expectativa invertida | 9 | 9 falharam, todos na asserção (`AssertionError` ou `Regex pattern did not match`) | 0,46 s |
| 2 — restaurado | mesmo comando, arquivo restaurado da cópia fora do repositório | 9 | 9 passaram | 0,20 s |
| suíte | `uv run python scripts/run_gate.py unit` | 21 | 21 passaram | — |

## esteira/principal.py — `tests/unit/test_principal.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `main` | configuração inválida | `carregar_configuracao` que lança `ConfiguracaoInvalida`; `uvicorn` falso | `SystemExit` com código 2 | `test_main_sai_com_codigo_2_quando_a_configuracao_e_invalida` |
| `main` | configuração inválida | idem | stderr = `esteira-api: Defina GOOGLE_API_KEY no arquivo .env (veja o README, seção Como rodar)` | `test_main_explica_no_stderr_como_corrigir_quando_a_configuracao_e_invalida` |
| `main` | configuração inválida | idem | o servidor não sobe | `test_main_nao_sobe_o_servidor_quando_a_configuracao_e_invalida` |
| `main` | configuração válida | `carregar_configuracao` falso; `uvicorn` falso | servidor com uma `FastAPI`, `127.0.0.1`, `8000` | `test_main_sobe_a_aplicacao_em_127_0_0_1_porta_8000` |
| `main` | configuração válida | idem | uma linha de log com endereço, modelo, URLs e pasta de dados | `test_main_registra_endereco_modelo_urls_e_pasta_de_dados` |
| `main` | configuração válida | idem | a chave não aparece em nenhum registro de log | `test_main_nunca_registra_a_chave_no_log` |

### Notas

- `carregar_configuracao` é trocada no módulo da unidade, que a importou pelo nome (I3, PY-1): o
  `.env` real nunca é lido. `uvicorn` é trocado no módulo da unidade por um dublê que só registra
  a chamada: nenhum servidor real sobe (I2). `criar_app` roda de verdade, porque é lógica do
  próprio projeto e não faz I/O ao montar a aplicação (I7).
- A mensagem esperada no stderr é a da decisão da spec (F01, "Falta de chave"); a unidade a
  prefixa com `esteira-api: `.
- O que o processo real faz (subir em `:8000`, Ctrl+C e nova subida) é `runtime-only` (RUN-01) e
  fica com a checagem em ambiente.

### Execução

| Lote | Comando | Executados | Resultado | Tempo |
|---|---|---|---|---|
| 3 (6 testes) | `uv run python -m pytest tests/unit/test_principal.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 6 | 6 passaram | 0,73 s (sessão, com o import do FastAPI) |
| 3 — vermelho (E4) | mesmo comando, com cada expectativa invertida | 6 | 6 falharam na asserção | 0,98 s |
| 3 — restaurado | mesmo comando, arquivo restaurado da cópia fora do repositório | 6 | 6 passaram | 0,75 s |
| suíte | `uv run python scripts/run_gate.py unit` | 27 | 27 passaram | 0,65 s (sessão) |

## Correção (revisão final)

Testes novos ou alterados pela onda de correções da revisão final; cada um foi invertido (vermelho na própria asserção), restaurado e rodado de novo (verde).

| Teste | Correção | Vermelho (inversão) | Restaurado |
|---|---|---|---|
| `test_carregar_configuracao_sem_argumento_procura_o_env_na_raiz_do_projeto` | M5 | `outra` esperado: falhou | verde |
| `test_carregar_configuracao_sem_argumento_le_o_env_da_pasta_atual` | M5 | `outra` esperado: falhou | verde |
| `test_carregar_configuracao_mantem_a_pasta_de_dados_absoluta` | M5 | `tmp_path / "x"`: falhou | verde |
| `test_carregar_configuracao_sem_env_em_lugar_nenhum_recusa` | M5 | sem inversão própria: a recusa já é coberta pelos testes de chave ausente | verde |
| `testes de padrão e de `main` (`test_config.py`, `test_principal.py`)` | M5; pasta de dados passa a `RAIZ_PROJETO / "var"` | expectativa ajustada, não nova | verde |
