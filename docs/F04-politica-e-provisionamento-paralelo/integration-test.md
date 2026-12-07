# Checklist de testes de integração — F04 Política e provisionamento paralelo

Escrito no protocolo do `integration-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/sistemas.py e a leitura da política — `tests/integration/test_sistemas.py`

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_carregar_politica_le_o_arquivo_da_raiz_do_projeto` | leitura real | `carregar_politica()` | `dados/politica.json` da raiz; 4 times; sensíveis `infraestrutura` e `deploy-producao` |
| `test_cliente_com_as_falhas_do_passo_8_cria_cada_acesso_uma_vez` | falhas reais (F04-C05, C06, C07) | falhas do passo 8; os 7 acessos da Renata, 4 sistemas em paralelo | todos criados; nenhum `duplicado` no registro; um registro por canal e uma atribuição por papel; verificador código 0 |
| `test_cliente_relata_as_tres_recusas_do_chat_e_o_504_da_nuvem` | relato | idem | 3 × `503` e 3 × `201` no chat; `504` e `201` na nuvem; o registro mostra o `504` com efeito `criado` |
| `test_email_que_grava_e_falha_recebe_409_e_conta_como_criado` | `grava_e_falha` no e-mail | 1 vez | criado; registro `504 criado`, `409 ja_existia` |
| `test_github_indisponivel_duas_vezes_conclui_na_terceira` | indisponível | 2 vezes | tentativas 503, 503, 200; a pessoa no time |
| `test_chat_de_quem_ja_esta_no_canal_nao_escreve` | já existente | Marcos em `geral` (dado inicial) | já existia; nenhuma escrita no chat; continua um registro |
| `test_nuvem_de_quem_ja_tem_o_papel_nao_escreve` | já existente | Marcos com `leitura-basica` | já existia; nenhuma atribuição nova |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- Sistemas descartáveis: a fixture `nimbus` reseta antes e depois e desliga as falhas no fim.
- A espera da repetição é reduzida a 0,01 s (teto 0,05 s) no cliente dos testes; a escrita continua
  levando ~800 ms nos sistemas reais.
- Os auxiliares `registro()` e `ligar_falhas()` conferem o status das rotas administrativas; na prova
  E5 eles ficam intactos, para cada teste falhar na própria asserção.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| cliente (7) | `uv run python -m pytest tests/integration/test_sistemas.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 7 | 7 passaram (17 s) |
| idem — vermelho (E5) | expectativas invertidas, menos os auxiliares | 7 | 7 falharam na própria asserção |
| idem — restaurado | mesmo comando | 7 | 7 passaram |
| suíte | `uv run python scripts/run_gate.py integration` | 61 | 61 passaram (32 s) |
