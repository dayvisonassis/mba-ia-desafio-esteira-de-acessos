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
- Avisos: o `DeprecationWarning` de `streamablehttp_client` sumiu com a troca por
  `streamable_http_client` (depois da avaliação da F02); restam só avisos do Starlette e do anyio.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| diretório (9) | `uv run python -m pytest tests/integration/test_diretorio.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 9 | 9 passaram |
| diretório — vermelho (E5) | mesmo comando, expectativas invertidas | 9 | 9 falharam na asserção, sem erro de fixture |
| diretório — restaurado | mesmo comando | 9 | 9 passaram |
| suíte | `uv run python scripts/run_gate.py integration` | 22 | 22 passaram (3,2 s) |

## POST /pedidos e POST /pedidos/{pedido_id}/respostas — `tests/integration/test_api_leitura.py`

A aplicação entra por `abrir_api` com o modelo falso do harness (`ModeloFalso`, leituras por trecho
do texto) e o servidor MCP real. Os valores esperados vêm do enunciado (passos 2, 3, 4 e 9) e da
spec da F02 (mensagens de erro, pergunta do time, `falhou`).

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_abrir_pedido_completo_responde_201_com_o_pedido_conferido` | sucesso (F02-C01) | texto da Carla | 201, `concluido`, pedido exato, nada criado; o `GET` devolve o mesmo |
| `test_abrir_pedido_sem_time_responde_201_com_pendencia_dado_faltante` | dado ausente (F02-C02, C03) | texto do Rodrigo | 201, `aguardando_resposta`, `dado_faltante` com a pergunta da spec; `/admin/estado` do Rodrigo vazio |
| `test_responder_com_time_inexistente_abre_nova_pendencia_sem_criar_nada` | dado inexistente (F02-C04) | "É do time Jurídico" | 200, nova pendência com outro id, "O time Jurídico não existe no diretório…", nada criado |
| `test_responder_com_time_valido_conclui_o_pedido_com_o_time_dados` | sucesso da resposta (F02-C05) | "É do time de Dados" | 200, `concluido`, `time` `dados`; o `GET` devolve o mesmo |
| `test_responder_com_pendencia_de_outro_id_responde_409_e_nada_muda` | conflito (F02-C09) | `pendencia_id` errado | 409 com a mensagem da spec; o pedido não muda |
| `test_responder_pedido_sem_pendencia_responde_409` | conflito | pedido concluído | 409; o pedido não muda |
| `test_responder_pendencia_ja_respondida_responde_409` | repetição | a mesma resposta duas vezes | 200, depois 409 |
| `test_responder_com_texto_vazio_responde_422_e_a_pendencia_continua` | validação (F02-C12) | `texto` só com espaços | 422 `requisição inválida` com `detalhes`; o pedido não muda |
| `test_responder_pedido_inexistente_responde_404` | não encontrado (F02-C12) | id inexistente | 404 `pedido não encontrado` |
| `test_abrir_pedido_sem_texto_responde_422` | validação | `texto` vazio e ausente | 422 `requisição inválida` |
| `test_diretorio_fora_do_ar_leva_o_pedido_a_falhou_sem_criar_nada` | ambiente indisponível (F02-C11) | MCP em `127.0.0.1:9` | 201, `falhou`, sem pendência; nada criado para a Carla |
| `test_falha_do_modelo_leva_o_pedido_a_falhou` | falha do modelo | modelo falso sem resposta | 201, `falhou`, gravado assim |
| `test_pendencia_sobrevive_ao_reinicio_e_a_resposta_conclui_o_pedido` | reinício (F02-C13) | aplicação fechada e reaberta na mesma pasta | o `GET` devolve a mesma pendência; a resposta conclui com `dados` |
| `test_abrir_desligamento_confere_a_pessoa_no_diretorio` | sucesso (F02-C06) | texto do Marcos | 201, `concluido`, `desligamento`, "Marcos Vieira"; `consultar_colaborador` no log do diretório |
| `test_leitura_registra_consultas_no_log_do_diretorio` | efeito verificado (F02-C07) | texto da Carla | o log ganha `listar_times` e `consultar_time` de `risco` |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- Dados: os pedidos ficam no banco privado do teste (pasta temporária, removida pelo pytest); nos
  sistemas simulados nada é criado nesta feature, e a fixture `nimbus` reseta antes e depois.
- Autenticação não se aplica: a API do enunciado não tem autenticação.
- A pendência de `dado_faltante` não é pedida pelo enunciado em formato exato além de `id`, `tipo` e
  `mensagem`; a mensagem do Rodrigo é a da spec, e a do "Jurídico" é conferida pelo começo.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| API (15) | `uv run python -m pytest tests/integration/test_api_leitura.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 15 | 15 passaram (7,2 s) |
| API — vermelho (E5) | mesmo comando, expectativas invertidas | 15 | 15 falharam na asserção, sem erro de fixture |
| API — restaurado | mesmo comando | 15 | 15 passaram |
| suíte | `uv run python scripts/run_gate.py integration` | 37 | 37 passaram (9,7 s) |

### Correção (F04)

A F04 troca o fim do fluxo pela política e pelo provisionamento: uma admissão concluída passa a criar
os acessos. Dois testes foram corrigidos para o novo contrato (modo de correção do
`integration-test-writer`):

| Teste | Antes | Agora |
|---|---|---|
| `test_abrir_pedido_completo_responde_201_com_o_pedido_conferido` | `acessos.criados` `[]` | os 8 rótulos da Carla (`CRIADOS_CARLA`) |
| `test_responder_com_time_valido_conclui_o_pedido_com_o_time_dados` | `acessos.criados` `[]` | os 8 rótulos do Rodrigo em `dados`/`pleno` (`CRIADOS_RODRIGO`) |

`abrir_api` passou a depender da fixture `nimbus`: os sistemas são resetados antes e depois de cada
teste da API.

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| correção — vermelho (E5) | `test_api_leitura.py` com as expectativas invertidas | 15 | 15 falharam na própria asserção |
| correção — restaurado | mesmo arquivo | 15 | 15 passaram |

## Correção (revisão final)

Testes novos ou alterados pela onda de correções da revisão final; cada um foi invertido (vermelho na própria asserção), restaurado e rodado de novo (verde).

| Teste | Correção | Vermelho (inversão) | Restaurado |
|---|---|---|---|
| `test_erro_5xx_do_gemini_e_repetido_e_a_admissao_da_carla_conclui (test_api_provisionamento.py)` | I2; `ModeloFalso(erros=[ServerError(503)])`, 2 chamadas ao modelo | 2 chamadas esperadas como 3: falhou | verde |
| `test_erro_429_do_gemini_nao_e_repetido_e_o_pedido_falha (test_api_provisionamento.py)` | I2; `ClientError(429)` não é repetido, 1 chamada | 1 chamada esperada como 2: falhou | verde |
