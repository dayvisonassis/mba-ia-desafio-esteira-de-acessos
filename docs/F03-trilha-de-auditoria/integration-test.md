# Checklist de testes de integração — F03 Trilha de auditoria

Escrito no protocolo do `integration-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/armazenamento.py, tabela `trilha` — `tests/integration/test_armazenamento.py`

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_listar_trilha_devolve_as_entradas_na_ordem_de_gravacao` | sucesso; efeito lido de volta | duas etapas com relógio falso | as duas, na ordem, com horário ISO 8601 com fuso e detalhe |
| `test_registrar_etapa_ignora_chave_repetida_no_mesmo_pedido` | repetição (F03-C08) | a mesma chave duas vezes; a mesma chave em outro pedido | `True`, `False`, `True`; uma entrada só no primeiro pedido |
| `test_registrar_etapa_recusa_etapa_fora_da_lista` | validação | `etapa_inventada` | `ValueError`; nada gravado |
| `test_tabela_trilha_recusa_etapa_fora_da_lista_mesmo_sem_passar_pelo_codigo` | restrição do banco | `INSERT` direto com etapa inválida | `IntegrityError` do `CHECK` |
| `test_listar_trilha_de_pedido_sem_entradas_devolve_lista_vazia` | vazio | pedido sem entradas | `[]` |
| `test_trilha_sobrevive_a_reabertura_do_banco` | persistência (F03-C08) | fechar e abrir de novo a mesma pasta | a mesma lista; a chave antiga continua ignorada |
| `test_registrar_etapa_guarda_texto_com_aspas_e_comandos_sql_como_veio` | entrada hostil | texto com aspas e `DROP TABLE` | guardado e lido igual |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- Banco privado de cada teste, numa pasta temporária; as conexões são fechadas pela fixture `abrir`.
- O relógio falso é consumido também por uma gravação ignorada (o horário é lido antes do `INSERT`).

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| armazenamento (15, 7 novos) | `uv run python -m pytest tests/integration/test_armazenamento.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 15 | 15 passaram |
| armazenamento — vermelho (E5) | mesmo comando, expectativas invertidas | 15 | 14 falharam na asserção (os 7 novos entre eles); 1 passou: `test_armazenamento_cria_a_pasta_e_o_banco_na_primeira_abertura`, da F01, que o inversor não altera (`is_file()`) |
| armazenamento — restaurado | mesmo comando | 15 | 15 passaram |

## GET /pedidos/{pedido_id}/trilha — `tests/integration/test_api_trilha.py`

A trilha é produzida pelo fluxo real: `abrir_api` com o modelo falso do harness (as mesmas leituras
de `test_api_leitura.py`) e o servidor MCP real.

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_trilha_de_pedido_inexistente_responde_404` | não encontrado (F03-C01) | id inexistente | 404 `pedido não encontrado` |
| `test_trilha_de_pedido_sem_entradas_responde_lista_vazia` | vazio | pedido gravado fora do fluxo | 200 `[]` |
| `test_trilha_da_carla_traz_o_pedido_estruturado_em_ordem` | sucesso (F03-C02) | texto da Carla | 5 etapas em ordem, cada detalhe exato (texto, catálogo, conferência com e-mail e gestor, pedido, fim) |
| `test_trilha_tem_horarios_iso_8601_com_fuso_em_ordem` | formato (F03-C01) | texto da Carla | todos com fuso, em ordem crescente |
| `test_trilha_do_rodrigo_traz_perguntas_e_respostas_em_ordem` | perguntas e respostas (F03-C03) | Rodrigo, "Jurídico", "Dados" | 9 etapas em ordem; `pergunta_rh` com o id e a mensagem de cada pendência; `resposta_rh` com o texto de cada resposta |
| `test_trilha_sobrevive_ao_reinicio_sem_entradas_repetidas` | reinício (F03-C04) | Rodrigo pendente; aplicação fechada e reaberta; "Dados" | a mesma trilha depois do reinício; a anterior como prefixo da final; nenhuma etapa repetida para a mesma pendência ou consulta |
| `test_trilha_de_pedido_com_diretorio_fora_do_ar_termina_em_pedido_falhou` | falha (F03-C07) | MCP em `127.0.0.1:9` | `pedido_recebido`, `pedido_falhou` com `DiretorioIndisponivel` e o endereço |
| `test_trilha_de_pedido_com_falha_do_modelo_termina_em_pedido_falhou` | falha do modelo | modelo falso sem resposta | termina em `pedido_falhou` com a mensagem do modelo |
| `test_trilha_do_desligamento_traz_a_pessoa_conferida_no_diretorio` | desligamento | texto do Marcos | conferência com o e-mail do diretório; pedido de desligamento |
| `test_trilha_nunca_contem_a_chave_da_api` | segredo (F03-C06) | chave configurada e uma chave `AIza…` coladas no texto | nenhuma das duas na trilha; o texto gravado com `***` |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- A pausa de aprovação (F03-C05) ainda não existe no fluxo (F05): o mapeamento para
  `aprovacao_solicitada` e `decisao_gestor` está coberto na suíte de unidade (`test_trilha.py`).
- Nada é criado nos sistemas simulados nesta feature.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| trilha pela API (10) | `uv run python -m pytest tests/integration/test_api_trilha.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 10 | 10 passaram (5,4 s) |
| idem — vermelho (E5) | expectativas invertidas, menos a conferência de status do auxiliar `trilha()` | 10 | 10 falharam na própria asserção |
| idem — restaurado | mesmo comando | 10 | 10 passaram |
| suíte | `uv run python scripts/run_gate.py integration` | 54 | 54 passaram (15,3 s) |

### Correção (F04)

Uma admissão concluída passa a ter `acessos_calculados` e as `chamada_sistema` dos quatro ramos.
Quatro testes de `test_api_trilha.py` foram corrigidos (modo de correção do `integration-test-writer`):

| Teste | Agora |
|---|---|
| `test_trilha_da_carla_traz_o_pedido_estruturado_em_ordem` | as etapas sem as chamadas: as 5 anteriores com `acessos_calculados` (detalhe exato) antes de `pedido_concluido`; as chamadas ficam entre `acessos_calculados` e `pedido_concluido` |
| `test_trilha_tem_horarios_iso_8601_com_fuso_em_ordem` | 20 entradas (6 etapas e 14 chamadas) |
| `test_trilha_do_rodrigo_traz_perguntas_e_respostas_em_ordem` | as etapas sem as chamadas, com `acessos_calculados` |
| `test_trilha_sobrevive_ao_reinicio_sem_entradas_repetidas` | a chave de repetição inclui acesso, operação e tentativa das chamadas; o fim sem as chamadas termina em `acessos_calculados`, `pedido_concluido` |

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| correção — vermelho (E5) | `test_api_trilha.py` com as expectativas invertidas, menos o auxiliar `trilha()` | 10 | 10 falharam na própria asserção |
| correção — restaurado | mesmo arquivo | 10 | 10 passaram |

## Correção (revisão final)

Testes novos ou alterados pela onda de correções da revisão final; cada um foi invertido (vermelho na própria asserção), restaurado e rodado de novo (verde).

| Teste | Correção | Vermelho (inversão) | Restaurado |
|---|---|---|---|
| `test_trilha_do_rodrigo_traz_perguntas_e_respostas_em_ordem` | M6; `diretorio_consultado` de conferência antes de cada `pergunta_rh`, com `lido` e `faltas` | `citado="Dados"` na segunda rodada: falhou | verde |
| `test_trilha_sobrevive_ao_reinicio_sem_entradas_repetidas` | M6; a chave do teste passa a distinguir as rodadas da conferência | ajuste de chave; coberto pelo teste acima | verde |
