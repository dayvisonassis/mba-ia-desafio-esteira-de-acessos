# Checklist de testes de unidade — F04 Política e provisionamento paralelo

Escrito no protocolo do `unit-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/politica.py — `tests/unit/test_politica.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `calcular_acessos` | Carla, `risco`, `pleno` | política em memória (cópia de `dados/politica.json`) | 8 comuns na ordem, nenhum sensível | `test_calcular_acessos_da_carla_soma_os_tres_blocos_sem_sensiveis` |
| `calcular_acessos` | Beatriz, `plataforma`, `senior` | idem | 8 comuns; `github:infraestrutura` e `nuvem:deploy-producao` sensíveis | `test_calcular_acessos_da_beatriz_separa_os_sensiveis` |
| `calcular_acessos` | Renata, `pagamentos`, `junior` | idem | 7 comuns (o nível não dá nada) | `test_calcular_acessos_da_renata_junior_nao_ganha_nada_do_nivel` |
| `calcular_acessos` | o mesmo canal e papel em vários blocos; e-mail só no nível | política montada no teste | uma vez cada, na ordem da primeira aparição; conta de e-mail | `test_calcular_acessos_conta_uma_vez_o_acesso_repetido_entre_blocos` |
| `calcular_acessos` | nenhum bloco com e-mail | idem | sem conta de e-mail | `test_calcular_acessos_sem_email_em_nenhum_bloco_nao_cria_conta` |
| `calcular_acessos` | canal marcado como sensível | idem | separado dos comuns | `test_calcular_acessos_separa_canal_sensivel` |
| `calcular_acessos` | time fora da política | política em memória | `PoliticaIncompleta` com o time | `test_calcular_acessos_recusa_time_fora_da_politica` |
| `calcular_acessos` | nível fora da política | idem | `PoliticaIncompleta` com o nível | `test_calcular_acessos_recusa_nivel_fora_da_politica` |
| `comuns_de`, `resumo` | Beatriz | idem | canais do chat; detalhe da trilha `{email, comuns, sensiveis}` | `test_comuns_de_e_resumo_trazem_o_sistema_e_o_detalhe_da_trilha` |
| `Politica` | bloco com campo desconhecido | nenhum | erro de validação com o campo | `test_politica_recusa_bloco_com_campo_desconhecido` |

## esteira/sistemas.py — `tests/unit/test_sistemas.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `garantir_email` | `201` | `httpx.MockTransport` (`Nimbus`, roteiro por rota); `dormir` que anota | criado; chamada relatada com todos os campos; corpo `{"email"}` | `test_garantir_email_201_cria_e_relata_a_chamada` |
| `garantir_email` | `409` na primeira | idem | já existia | `test_garantir_email_409_na_primeira_tentativa_ja_existia` |
| `garantir_email` | `504` e depois `409` | idem | criado; espera 0,5 | `test_garantir_email_504_e_depois_409_conta_como_criado_por_este_pedido` |
| `garantir_email` | `503` e depois `409` | idem | já existia (o `503` não aplica) | `test_garantir_email_503_e_depois_409_ja_existia` |
| `garantir_email` | tempo esgotado e depois `409` | idem (`ReadTimeout`) | criado; status `null`, resultado `falha` | `test_garantir_email_tempo_esgotado_e_tratado_como_resultado_desconhecido` |
| `garantir_github` | `ja_era_membro` falso e verdadeiro | idem | criado e já existia; alvo `time:email` | `test_garantir_github_distingue_membro_novo_de_quem_ja_era_membro` |
| `garantir_github` | `504` e depois `ja_era_membro` | idem | criado | `test_garantir_github_504_e_depois_ja_era_membro_conta_como_criado` |
| `garantir_chat` | pessoa já no canal | idem | já existia, nenhum `POST` | `test_garantir_chat_com_a_pessoa_no_canal_nao_escreve` |
| `garantir_chat` | `503` ×3 e depois `201` | idem | leitura antes de cada escrita; esperas 0,5, 1, 2; a mesma `Idempotency-Key` | `test_garantir_chat_indisponivel_tres_vezes_le_antes_de_cada_escrita` |
| `garantir_chat` | `504` e a leitura mostra o registro | idem | criado; um `POST` só | `test_garantir_chat_depois_de_504_ve_o_registro_e_nao_escreve_de_novo` |
| `garantir_chat` | `200` pela chave | idem | já existia | `test_garantir_chat_200_pela_chave_de_idempotencia_ja_existia` |
| `garantir_nuvem` | `504` e a leitura mostra a atribuição | idem | criado; um `POST`; leitura com `email` | `test_garantir_nuvem_depois_de_504_ve_a_atribuicao_e_nao_escreve_de_novo` |
| `garantir_nuvem` | o mesmo papel de outra pessoa | idem | escreve o da pessoa | `test_garantir_nuvem_ignora_o_mesmo_papel_de_outra_pessoa` |
| repetição | `422` | idem | `FalhaDeSistema` sem repetir | `test_resposta_422_e_definitiva_sem_repetir` |
| repetição | `503` sempre, 3 tentativas | idem | `FalhaDeSistema`; esperas 0,5 e 1 | `test_limite_de_tentativas_esgotado_lanca_falha_de_sistema` |
| repetição | conexão recusada na leitura | idem (`ConnectError`) | repete e conclui | `test_conexao_recusada_e_repetida_ate_o_sistema_voltar` |
| `espera` | tentativas 1 a 7 | nenhum | 0,5, 1, 2, 4, 4, 4, 4; padrões 8 tentativas e 10 s | `test_espera_dobra_a_partir_de_meio_segundo_ate_quatro` |
| `garantir` | um acesso de cada sistema | idem | a operação do sistema | `test_garantir_escolhe_a_operacao_pelo_sistema_do_acesso` |

### Notas

- Arquivo de linguagem: `references/languages/python.md`. Os sistemas (HTTP) são a fronteira:
  `httpx.MockTransport` (I2, I6), como o `GATES.md` declara. A espera entra pelo ponto de troca
  `dormir`. A política roda de verdade dentro dos testes do cliente quando cria `Acesso` (I7).
- A leitura do arquivo real da política é I/O de disco: coberta na integração
  (`test_carregar_politica_le_o_arquivo_da_raiz_do_projeto`).
- Valores esperados escritos à mão a partir de `dados/politica.json`, do enunciado e da spec (V5).

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| política + cliente (28) | `uv run python -m pytest tests/unit/test_politica.py tests/unit/test_sistemas.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 28 | 28 passaram (0,27 s de sessão; nenhum teste acima de 5 ms) |
| idem — vermelho (E4) | expectativas invertidas | 28 | 28 falharam na própria asserção |
| idem — restaurado | mesmo comando | 28 | 28 passaram |
