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

## Admissão pela API — `tests/integration/test_api_provisionamento.py`

O fluxo inteiro em processo: `abrir_api` com o modelo falso (as leituras da F02 mais Renata e
Beatriz), o MCP real e os sistemas reais. `abrir_api` depende da fixture `nimbus` (reset antes e
depois).

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_admissao_da_carla_conclui_com_os_oito_acessos_e_o_verificador_aprova` | sucesso (F04-C01, C09) | texto da Carla | 201 `concluido`, sem pendência, os 8 rótulos em `acessos.criados`; verificador código 0 |
| `test_admissao_atende_os_quatro_sistemas_em_paralelo` | paralelismo (F04-C02) | texto da Carla | a primeira escrita de cada um dos 4 sistemas se sobrepõe, par a par, às dos outros 3 |
| `test_rodrigo_conclui_depois_de_dados_e_o_verificador_aprova` | passo 4 (F04-C03) | Rodrigo e "Dados" | nada antes da resposta; 200 `concluido` com os 8 rótulos de `dados`/`pleno`; verificador 0 |
| `test_renata_com_as_falhas_do_passo_8_conclui_sem_duplicar_nada` | passo 8 (F04-C04 a C07) | falhas do passo 8; texto da Renata | 201 `concluido`; verificador 0; um registro por canal e uma atribuição por papel; nenhum `duplicado`; três `503` no chat; um `504` com efeito `criado` |
| `test_sistema_indisponivel_alem_do_limite_leva_a_falhou_com_os_criados_parciais` | limite (F04-C10) | GitHub indisponível 10 vezes; cliente com 3 tentativas | 201 `falhou` com os 7 outros criados; 3 tentativas do GitHub na trilha; um `pedido_falhou` com `FalhaDeSistema` |
| `test_cada_chamada_aos_sistemas_aparece_na_trilha_com_o_resultado` | trilha (F04-C09) | texto da Carla | 14 `chamada_sistema`, tantas quanto o registro; operação e resultado de cada uma; todos os campos; `acessos_calculados` exato |
| `test_beatriz_ganha_os_comuns_e_nenhum_sensivel_sem_o_gestor` | sensíveis (F04-C08) | texto da Beatriz | comuns criados; `infraestrutura` e `deploy-producao` ausentes; sensíveis no cálculo |

### Notas

- A Beatriz não tem a situação conferida aqui: até a F05 o pedido conclui só com os comuns; a partir
  dela, fica aguardando o gestor. O que o teste confere vale nos dois casos.
- Os testes do passo 8 e do limite ligam as falhas com `POST /admin/falhas`; a fixture `nimbus` as
  desliga no fim.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| admissão (7) | `uv run python -m pytest tests/integration/test_api_provisionamento.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 7 | 7 passaram (31 s) |
| admissão, leitura e trilha — vermelho (E5) | os três arquivos, expectativas invertidas, menos as conferências de auxiliares e de preparação | 32 | 32 falharam na própria asserção |
| idem — restaurado | os três arquivos | 32 | 32 passaram (74 s) |
| suíte | `uv run python scripts/run_gate.py integration` | 68 | 68 passaram (94 s) |
