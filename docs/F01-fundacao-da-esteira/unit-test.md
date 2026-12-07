# Checklist de testes de unidade — F01 Fundação da esteira

Escrito pelo `unit-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/config.py — `tests/unit/test_config.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `carregar_configuracao` | só `GOOGLE_API_KEY` definida | nenhum (ambiente por `monkeypatch`) | `Configuracao` com `gemini-3.1-flash-lite`, `http://localhost:8100`, `http://localhost:8765/mcp`, `Path("var")`, `127.0.0.1`, `8000` | `test_carregar_configuracao_aplica_os_padroes_quando_so_a_chave_existe` |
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
