# Checklist de testes de unidade — F03 Trilha de auditoria

Escrito no protocolo do `unit-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/trilha.py — `tests/unit/test_trilha.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `mascarar` | chave configurada em texto, lista e chave de dicionário | nenhum | cada ocorrência vira `***` | `test_mascarar_troca_a_chave_configurada_em_textos_aninhados` |
| `mascarar` | trechos `AIza` + 35 e `AQ.` + 44 | nenhum | `***` | `test_mascarar_troca_trechos_no_formato_de_chave_do_google` |
| `mascarar` | detalhe sem segredo, segredo vazio na lista | nenhum | igual ao recebido | `test_mascarar_deixa_o_resto_como_veio` |
| `mascarar` | segredos com menos de 8 caracteres; segredo de 8 | nenhum | curtos não mascaram nada; o de 8 vira `***` | `test_mascarar_ignora_segredo_curto_demais_para_ser_chave` |
| `Trilha.registrar` | detalhe com a chave, chave de entrada dada | `ArmazenamentoFalso` (ponto de troca `RegistroDeEtapas`) | grava mascarado com a chave dada; devolve `True` | `test_registrar_grava_o_detalhe_mascarado_com_a_chave_dada` |
| `Trilha.registrar` | duas gravações sem chave | idem | duas entradas, chaves diferentes | `test_registrar_sem_chave_usa_uma_chave_nova_a_cada_vez` |
| `Trilha.registrar` | armazenamento lança `OSError` | `ArmazenamentoQuebrado` | devolve `False`; log com etapa e pedido | `test_registrar_falha_de_gravacao_vai_para_o_log_e_nao_propaga` |
| `PluginTrilha.on_user_message_callback` | texto inicial | `ArmazenamentoFalso`; `Session` do ADK em memória | `pedido_recebido`, chave `recebido`; devolve `None` | `test_plugin_registra_o_texto_recebido_como_pedido_recebido` |
| `PluginTrilha.on_event_callback` | pausa `dado_faltante` | idem; `Event` do ADK | `pergunta_rh`, chave `pausa:p1`, com `pendencia_id` e `mensagem` | `test_plugin_registra_a_pausa_de_dado_faltante_como_pergunta_rh` |
| `PluginTrilha.on_event_callback` | pausa `aprovacao` | idem | `aprovacao_solicitada` com gestor e acessos | `test_plugin_registra_a_pausa_de_aprovacao_com_gestor_e_acessos` |
| `PluginTrilha.on_user_message_callback` | resposta a pausa `dado_faltante` | idem | `resposta_rh`, chave `resposta:p1` | `test_plugin_registra_a_resposta_a_dado_faltante_como_resposta_rh` |
| `PluginTrilha.on_user_message_callback` | resposta a pausa `aprovacao` | idem | `decisao_gestor` com `aprovado` | `test_plugin_registra_a_resposta_a_aprovacao_como_decisao_gestor` |
| `PluginTrilha.on_event_callback` | texto do agente, outra função, evento sem conteúdo | idem | nada gravado | `test_plugin_ignora_eventos_que_nao_sao_pausas` |
| `PluginTrilha.on_event_callback` | a mesma pausa duas vezes (reapresentada) | idem | uma entrada | `test_plugin_nao_repete_a_pausa_reapresentada_na_retomada` |
| `PluginTrilha.on_user_message_callback` | texto com a chave configurada | idem | `{"texto": "use a chave ***"}` | `test_plugin_mascara_a_chave_da_api_no_texto_recebido` |
| `PluginTrilha` | armazenamento lança | `ArmazenamentoQuebrado` | os dois callbacks devolvem `None` sem propagar | `test_plugin_nao_derruba_o_pedido_quando_a_gravacao_falha` |

### Notas

- Arquivo de linguagem: `references/languages/python.md`. O armazenamento (SQLite em disco) é a
  fronteira: entra pelo ponto de troca `RegistroDeEtapas` (I2, I6). `Session`, `Event` e os tipos do
  `google.genai` são objetos de dados em memória e rodam de verdade (I7).
- O contexto de invocação é um `SimpleNamespace` com a sessão: o plugin só lê `session`.
- Valores esperados escritos à mão a partir da spec da F03 (V5).

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| trilha (15) | `uv run python -m pytest tests/unit/test_trilha.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 15 | 15 passaram (0,9 s de sessão; teste mais lento 0,01 s) |
| trilha — vermelho (E4) | mesmo comando, expectativas invertidas | 15 | 15 falharam na asserção |
| trilha — restaurado | mesmo comando | 15 | 15 passaram |
| trilha + execução, etapa 2 (5 novos: 1 de `mascarar`, 4 de `causa_do_erro`) | `… tests/unit/test_trilha.py tests/unit/test_execucao.py …` | 20 | 20 passaram (1,2 s de sessão) |
| idem — vermelho (E4) | expectativas invertidas (`is` → `is not` à mão em `test_execucao.py`) | 20 | 20 falharam na asserção |
| idem — restaurado | mesmo comando | 20 | 20 passaram |

## esteira/execucao.py — `tests/unit/test_execucao.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `causa_do_erro` | erro do runner → `DiretorioIndisponivel` → erro de rede | nenhum (exceções encadeadas à mão) | a `DiretorioIndisponivel` | `test_causa_do_erro_prefere_a_excecao_da_esteira_embrulhada_pelo_runner` |
| `causa_do_erro` | grupo de exceções com a da esteira em primeiro | nenhum | a da esteira | `test_causa_do_erro_entra_no_primeiro_item_de_um_grupo_de_excecoes` |
| `causa_do_erro` | nenhuma exceção da esteira; exceção sem causa | nenhum | a última causa; ela mesma | `test_causa_do_erro_sem_excecao_da_esteira_devolve_a_ultima_causa` |
| `causa_do_erro` | cadeia circular | nenhum | termina, devolve a última antes de repetir | `test_causa_do_erro_termina_numa_cadeia_circular` |

`Esteira` (execução pelo `Runner`) não tem teste de unidade: é orquestração do ADK com o armazenamento
e as sessões, coberta pela suíte de integração (`test_api_leitura.py`, `test_api_trilha.py`).
