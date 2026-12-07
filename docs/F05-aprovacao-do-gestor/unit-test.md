# Checklist de testes de unidade — F05 Aprovação do gestor

Escrito no protocolo do `unit-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/aprovacao.py — `tests/unit/test_aprovacao.py`

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `mensagem_de_aprovacao` | Sofia, Beatriz, dois sensíveis | nenhum | "Sofia Arantes, aprova os acessos sensíveis de Beatriz Nunes: github:infraestrutura, nuvem:deploy-producao?" | `test_mensagem_de_aprovacao_diz_o_gestor_a_pessoa_e_os_acessos` |
| `mensagem_de_aprovacao` | um acesso só | nenhum | a mesma forma com um acesso | `test_mensagem_de_aprovacao_com_um_acesso_so` |
| `payload_de_aprovacao` | Sofia, dois sensíveis | nenhum | `{"tipo": "aprovacao", "gestor": {...}, "acessos": [...]}`, lista copiada | `test_payload_de_aprovacao_traz_tipo_gestor_e_acessos` |

## esteira/modelos.py — `tests/unit/test_modelos.py` (acréscimo)

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `RespostaAprovacao` | `true`, `false` | nenhum | aceitos | `test_resposta_aprovacao_aceita_aprovado_booleano[True/False]` |
| `RespostaAprovacao` | `"true"`, `1`, `null`, vazia, outro formato | nenhum | `ValidationError` citando `aprovado` | `test_resposta_aprovacao_recusa_aprovado_que_nao_e_booleano[…]` (5 casos) |

## esteira/execucao.py — `tests/unit/test_execucao.py` (acréscimo)

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `acessos_criados` | estado com `acessos_criados` | nenhum | a lista da conclusão | `test_acessos_criados_no_fim_do_fluxo_sao_os_gravados_pela_conclusao` |
| `acessos_criados` | quatro ramos concluídos, fora de ordem | nenhum | a ordem do cálculo | `test_acessos_criados_durante_a_espera_juntam_os_ramos_na_ordem_do_calculo` |
| `acessos_criados` | sensíveis criados | nenhum | depois dos comuns | `test_acessos_criados_poem_os_sensiveis_depois_dos_comuns` |
| `acessos_criados` | nenhum ramo com criados | nenhum | os anteriores | `test_acessos_criados_sem_ramo_concluido_mantem_os_anteriores` |

### Notas

- Arquivo de linguagem: `references/languages/python.md`. As três unidades são puras: nenhum dublê.
- O ramo `aprovar_sensiveis` (workflow do ADK) não tem teste de unidade: é coberto pela integração.
- Valores esperados do enunciado, da spec da F05 e de `dados/politica.json` (V5).

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| aprovação, modelos e execução (27; 14 novos) | `uv run python -m pytest tests/unit/test_aprovacao.py tests/unit/test_modelos.py tests/unit/test_execucao.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 27 | 27 passaram (1,3 s de sessão) |
| idem — vermelho (E4) | expectativas invertidas (`is` → `is not` também) | 27 | 25 falharam na asserção, os 14 novos entre eles; 2 passaram: testes da F01 que o inversor não altera |
| idem — restaurado | mesmo comando | 27 | 27 passaram |
