# Checklist de testes de unidade — F06 Desligamento

Escrito no protocolo do `unit-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/politica.py — `tests/unit/test_politica.py` (acréscimo)

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `alvos_de_revogacao` | a política da Nimbus | política em memória | os 5 times (com `infraestrutura`) e os 6 canais, na ordem | `test_alvos_de_revogacao_trazem_todos_os_times_e_canais_da_politica` |
| `alvos_de_revogacao` | times e canais em níveis e em sensíveis, repetidos | política montada | todos, sem repetir | `test_alvos_de_revogacao_incluem_os_sensiveis_e_os_niveis_sem_repetir` |

## esteira/sistemas.py — `tests/unit/test_sistemas.py` (acréscimo)

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `revogar_email` | `204`; `404` | `httpx.MockTransport`; `dormir` que anota | removido; não existia; chamadas relatadas | `test_revogar_email_204_remove_e_404_ja_nao_existia` |
| `revogar_email` | `503` ×2 e `204` | idem | removido; esperas 0,5 e 1 | `test_revogar_email_indisponivel_duas_vezes_repete_ate_remover` |
| `revogar_email` | `504` e `404` | idem | removido | `test_revogar_email_504_e_depois_404_conta_como_removido` |
| `revogar_github` | a pessoa não é membro | idem | não existia, nenhum `DELETE` | `test_revogar_github_de_quem_nao_e_membro_nao_escreve` |
| `revogar_github` | membro; `503` e `204` | idem | lê antes de cada remoção; remove só a pessoa | `test_revogar_github_de_membro_le_antes_e_remove_so_a_pessoa` |
| `revogar_chat` | `504` e a leitura sem a pessoa | idem | removido, um `DELETE` | `test_revogar_chat_depois_de_504_ve_o_canal_sem_a_pessoa_e_para` |
| `revogar_chat` | sem registro da pessoa | idem | não existia, nenhum `DELETE` | `test_revogar_chat_sem_registro_da_pessoa_nao_escreve` |
| `revogar_nuvem` | duas atribuições da pessoa e uma de outra; `504`+`404` numa | idem | as duas da pessoa removidas pelo id; a da outra intocada | `test_revogar_nuvem_remove_cada_atribuicao_da_pessoa_pelo_id` |
| `revogar_nuvem` | nenhuma atribuição | idem | lista vazia, só a leitura | `test_revogar_nuvem_de_quem_nao_tem_atribuicao_nao_escreve` |
| repetição | `503` sempre | idem | 15 tentativas; espera total 47,5 s anotada | `test_revogacao_insiste_quinze_vezes_por_padrao` |

### Notas

- Os sistemas (HTTP) entram por `httpx.MockTransport`, como no resto do arquivo; valores esperados da
  spec da F06 e do enunciado (V5).

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| política + cliente (40; 12 novos) | `uv run python -m pytest tests/unit/test_politica.py tests/unit/test_sistemas.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 40 | 40 passaram (0,3 s) |
| idem + integração do cliente — vermelho (E4/E5) | expectativas invertidas | 50 | 50 falharam na própria asserção |
| idem — restaurado | mesmo comando | 50 | 50 passaram |

## Correção (revisão final)

Testes novos ou alterados pela onda de correções da revisão final; cada um foi invertido (vermelho na própria asserção), restaurado e rodado de novo (verde).

| Teste | Correção | Vermelho (inversão) | Restaurado |
|---|---|---|---|
| `test_revogar_nuvem_tenta_todas_e_leva_as_removidas_na_falha` | M1; `FalhaDeSistema.parciais` | `nao_existia` no lugar de `removido`: falhou | verde |
