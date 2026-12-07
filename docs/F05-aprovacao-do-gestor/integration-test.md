# Checklist de testes de integração — F05 Aprovação do gestor

Escrito no protocolo do `integration-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## Aprovação pela API — `tests/integration/test_api_aprovacao.py`

O fluxo inteiro em processo: `abrir_api` com o modelo falso (leituras da F04 mais o Tiago), o MCP real
e os sistemas reais; `abrir_api` depende de `nimbus` (reset antes e depois). O reinício é a aplicação
fechada e outra aberta sobre a mesma pasta de dados.

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_admissao_da_beatriz_espera_a_gestora_com_os_comuns_ja_criados` | passo 5 (F05-C01 a C03) | texto da Beatriz | 201 `aguardando_resposta`; pendência exata (mensagem, Sofia Arantes, os dois sensíveis); os 8 comuns em `acessos.criados` e nos sistemas; `infraestrutura` e `deploy-producao` ausentes |
| `test_recusa_conclui_sem_os_sensiveis_e_o_verificador_aprova` | passo 6 (F05-C04) | `{"aprovado": false}` | 200 `concluido` com os comuns; verificador `--sem-sensiveis` 0; trilha com `aprovacao_solicitada` e `decisao_gestor` `false` |
| `test_pendencia_do_tiago_sobrevive_ao_reinicio_e_a_aprovacao_cria_os_sensiveis` | passo 7 (F05-C05, C06) | texto do Tiago; reinício; `{"aprovado": true}` | o `GET` depois do reinício igual ao de antes; 200 `concluido` com comuns e sensíveis; verificador 0 |
| `test_resposta_repetida_recebe_409_e_nada_muda` | passo 7 (F05-C07) | a mesma aprovação duas vezes | 409 com a mensagem do contrato; o pedido e o registro dos sistemas iguais |
| `test_trilha_do_tiago_traz_a_decisao_do_gestor_e_as_chamadas_dos_sensiveis` | passo 11 (F05-C08) | Tiago aprovado | etapas em ordem com `aprovacao_solicitada` e `decisao_gestor` `true`; depois da decisão, as chamadas que criaram os sensíveis |
| `test_resposta_de_aprovacao_sem_booleano_recebe_422_e_a_pendencia_continua` | validação (F05-C09) | `"sim"`, `{}`, `{"texto"}` | 422 nas três; o pedido igual |
| `test_perfil_sem_sensivel_nao_gera_pendencia` | sem sensível (F05-C09) | texto da Carla | `concluido`, sem pendência, sem `aprovacao_solicitada` |
| `test_sensivel_aprovado_que_falha_alem_do_limite_leva_a_falhou` | falha depois de aprovado | GitHub indisponível 10 vezes; 3 tentativas | 200 `falhou` com os comuns e `nuvem:deploy-producao`; `pedido_falhou` com `FalhaDeSistema` |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- O enunciado põe a autenticação fora de escopo: a resposta do gestor chega pela mesma rota do RH.
- A falha do GitHub é ligada depois da pausa, para atingir só os sensíveis.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| aprovação (8) | `uv run python -m pytest tests/integration/test_api_aprovacao.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 8 | 8 passaram (35 s) |
| idem — vermelho (E5) | expectativas invertidas, menos os auxiliares e a ligação das falhas | 8 | 8 falharam na própria asserção |
| idem — restaurado | mesmo comando | 8 | 8 passaram |
| suíte | `uv run python scripts/run_gate.py integration` | 76 | 76 passaram (130 s) |

## Correção (revisão final)

Testes novos ou alterados pela onda de correções da revisão final; cada um foi invertido (vermelho na própria asserção), restaurado e rodado de novo (verde).

| Teste | Correção | Vermelho (inversão) | Restaurado |
|---|---|---|---|
| `test_duas_respostas_simultaneas_a_mesma_pendencia_dao_200_e_409_sem_duplicar` | M3; trava por pedido em `Esteira.responder` | `[200, 200]` esperado: falhou (veio 409) | verde |
