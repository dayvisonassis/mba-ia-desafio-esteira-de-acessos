# Checklist de testes de integração — F06 Desligamento

Escrito no protocolo do `integration-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## Revogação contra os sistemas reais — `tests/integration/test_sistemas.py` (acréscimo)

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_cliente_revoga_tudo_do_marcos_sem_tocar_a_priscila` | passo 9 (F06-C01, C02) | os acessos iniciais do Marcos; 4 sistemas em paralelo | os 9 acessos removidos; o consolidado do Marcos vazio; o da Priscila igual; verificador `--desligado` 0 |
| `test_revogacao_com_o_email_indisponivel_duas_vezes_remove_a_conta` | passo 10 (F06-C03) | e-mail indisponível 2 vezes | removido; registro `503`, `503`, `204 removido` |
| `test_revogacao_da_nuvem_que_grava_e_falha_conta_o_404_como_removido` | `grava_e_falha` | nuvem 1 vez | as 4 atribuições removidas; registro `504 removido`, `404 nao_encontrado`, `204` ×3 |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- Os acessos do Marcos e da Priscila são os do estado inicial da Nimbus, restaurado pela fixture
  `nimbus` antes e depois do teste.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| cliente (10; 3 novos) | `uv run python -m pytest tests/integration/test_sistemas.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 10 | 10 passaram (30 s) |
| idem — vermelho (E5) | junto com o lote de unidade, expectativas invertidas, menos os auxiliares | 10 | 10 falharam na própria asserção |
| idem — restaurado | mesmo comando | 10 | 10 passaram |
