# Checklist de testes de integração — F02 Leitura do pedido

Escrito no protocolo do `integration-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/diretorio.py — `tests/integration/test_diretorio.py`

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_catalogo_traz_times_com_gestor_cargos_e_niveis` | sucesso | `catalogo()` | 4 times com os gestores do diretório; 3 cargos; `junior`, `pleno`, `senior` |
| `test_consultar_time_encontra_pelo_nome_ou_pelo_id[nome/id/maiusculas]` | sucesso; fronteira de grafia | "Dados", "dados", "DADOS" | `dados`, gestor `caio.ferraz@nimbus.dev` |
| `test_consultar_time_inexistente_devolve_none` | não encontrado | "Jurídico" | `None` |
| `test_consultar_colaborador_devolve_o_email_do_diretorio` | sucesso | "Marcos Vieira" | `marcos.vieira@nimbus.dev`, `ativo` |
| `test_consultar_colaborador_inexistente_devolve_none` | não encontrado | "Fulano de Tal" | `None` |
| `test_diretorio_fora_do_ar_lanca_diretorio_indisponivel` | ambiente indisponível | endereço fechado `127.0.0.1:9` | `DiretorioIndisponivel` com o endereço |
| `test_cada_consulta_fica_no_log_do_servidor` | efeito verificado (V3) | uma consulta | `var/diretorio-consultas.log` ganha uma linha |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- O diretório é somente leitura: nenhum registro criado, nada a remover. Autenticação, validação e
  entrada hostil não se aplicam ao cliente (as ferramentas do servidor recebem texto e só leem).
- Desvio de desempenho encontrado aqui: com `localhost`, cada consulta levava ~1,35 s no Windows
  (recusa do IPv6 antes do IPv4); com `127.0.0.1`, 0,04 s. Os padrões passaram a `127.0.0.1`.
- Avisos: `DeprecationWarning` da biblioteca `mcp` (não do código).

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| diretório (9) | `uv run python -m pytest tests/integration/test_diretorio.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 9 | 9 passaram |
| diretório — vermelho (E5) | mesmo comando, expectativas invertidas | 9 | 9 falharam na asserção, sem erro de fixture |
| diretório — restaurado | mesmo comando | 9 | 9 passaram |
| suíte | `uv run python scripts/run_gate.py integration` | 22 | 22 passaram (3,2 s) |
