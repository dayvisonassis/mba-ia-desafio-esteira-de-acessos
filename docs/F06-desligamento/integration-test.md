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

## Desligamento pela API — `tests/integration/test_api_desligamento.py`

O fluxo inteiro em processo: `abrir_api` com o modelo falso (as leituras da F02 mais Priscila e uma
pessoa fora do diretório), o MCP real e os sistemas reais no estado inicial.

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_desligamento_do_marcos_revoga_tudo_e_o_verificador_aprova` | passo 9 (F06-C01, C04) | texto do Marcos | 201 `concluido`; `criados` `[]`; os 9 `revogados` na ordem; consolidado vazio; verificador `--desligado` 0 |
| `test_desligamento_do_marcos_nao_toca_a_priscila_nem_ninguem` | passo 9 (F06-C02) | texto do Marcos | consolidado da Priscila igual; toda escrita no registro tem o e-mail do Marcos no alvo ou um id de atribuição dele |
| `test_desligamento_da_priscila_com_o_email_indisponivel_duas_vezes_conclui` | passo 10 (F06-C03) | e-mail indisponível 2 vezes | 201 `concluido`; verificador 0; registro `503`, `503`, `204 removido` |
| `test_desligamento_registra_cada_chamada_na_trilha` | trilha (F06-C05) | texto do Marcos | `acessos_calculados` com os times e canais da política; tantas `chamada_sistema` quanto o registro; os removidos são os 9 |
| `test_desligamento_com_sistema_fora_do_ar_alem_do_limite_falha_com_os_parciais` | limite (F06-C05) | chat indisponível 50 vezes; 3 tentativas | 201 `falhou`; `revogados` sem o chat; `pedido_falhou` com `FalhaDeSistema` |
| `test_desligamento_de_quem_nao_esta_no_diretorio_pergunta_e_nao_remove_nada` | pessoa fora do diretório | "Fulano de Tal" | pendência `dado_faltante`; nenhuma escrita nos sistemas |

### Notas

- A Priscila do passo 9 é conferida pelo consolidado; "ninguém mais" é conferido pelo alvo de cada
  escrita do registro (o teste não lê `dados/diretorio.json`).
- Nenhum teste da F02 ou da F03 precisou de correção: os que desligam o Marcos conferem só o pedido e a
  trilha de leitura, que não mudaram.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| desligamento (6) | `uv run python -m pytest tests/integration/test_api_desligamento.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 6 | 6 passaram (24 s) |
| idem — vermelho (E5) | expectativas invertidas, menos os auxiliares e a preparação | 6 | 6 falharam na própria asserção |
| idem — restaurado | mesmo comando | 6 | 6 passaram |
| leitura e trilha (25) com o desligamento novo | `… tests/integration/test_api_leitura.py tests/integration/test_api_trilha.py …` | 25 | 25 passaram |
| suíte | `uv run python scripts/run_gate.py integration` | 85 | 85 passaram (173 s) |

## Correção (revisão final)

Testes novos ou alterados pela onda de correções da revisão final; cada um foi invertido (vermelho na própria asserção), restaurado e rodado de novo (verde).

| Teste | Correção | Vermelho (inversão) | Restaurado |
|---|---|---|---|
| `test_desligamento_com_sistema_fora_do_ar_alem_do_limite_falha_com_os_parciais` | M1; os três canais do Marcos são tentados e as falhas vêm juntas | só `chat:geral` esperado: falhou | verde |
