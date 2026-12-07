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
