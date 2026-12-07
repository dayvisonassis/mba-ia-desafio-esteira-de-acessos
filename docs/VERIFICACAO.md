# Verificação dos critérios de aceite

Conferência, critério por critério, dos critérios de aceite do enunciado
([ENUNCIADO.md](ENUNCIADO.md), seção "Critérios de aceite") contra as evidências da entrega.

**Evidência principal:** o roteiro [scripts/validar_fluxo.py](../scripts/validar_fluxo.py), que executa
e confere os 12 passos do fluxo do avaliador, passou em **clone limpo** do fork, com o modelo da entrega
(`gemini-3.1-flash-lite`, o padrão do `.env.example`):

| Plataforma | Commit | Duração | Resultado |
|---|---|---|---|
| Windows 11 | `bbce239` | 75 s | 12 passos ok; Ctrl+C normal no passo 7; sem 429; nenhuma chave no log |
| Linux (WSL, Ubuntu 22.04, Python 3.12.16) | `bbce239` | 46 s | 12 passos ok; SIGINT normal no passo 7; sem 429; nenhuma chave no log |
| Windows 11, depois das correções da revisão final | `b88349a` | 78 s | 12 passos ok |
| Linux (WSL), depois das correções da revisão final | `b88349a` | 49 s | 12 passos ok |

Os testes automatizados (`tests/`, 142 de unidade e 88 de integração, sem chamar o Gemini) e os 10 gates
de `scripts/run_gate.py` ([GATES.md](../GATES.md)) estão verdes. Cada feature foi avaliada pelo
`evaluator` contra o seu contrato, com uma passada própria no modelo real ([progress.json](progress.json)).

## Execução e entrega

| Critério | Evidência |
|---|---|
| `uv sync` sem erro, ADK exato, série 2, ≥ 2.2.0 (passos 1 e 12) | `uv sync` nos dois clones limpos; `google-adk==2.15.1` no `pyproject.toml` e no `uv.lock`; gate `adk-fixado` |
| Os comandos do README sobem a API em `localhost:8000` (passo 1) | o roteiro sobe a API com `uv run esteira-api`, o comando do README, e a usa nos 12 passos |
| `dados/`, `nimbus/`, `testes/` idênticos ao base (passo 12) | gate `protegidos` contra o commit `9acdff9` (idêntico ao repositório base, blob a blob) |
| Nenhuma chave versionada; `.env` fora; `.env.example` lista as variáveis (passo 12) | gate `segredos` (arquivos e histórico); `.env` no `.gitignore` |

## O agente e o diretório

| Critério | Evidência |
|---|---|
| Pedido completo vira pedido estruturado e conclui sem pendência (passo 2) | roteiro, passo 2; `test_abrir_pedido_completo_responde_201_com_o_pedido_conferido` |
| Sem o time: pendência ao RH e nada criado até a resposta (passo 3) | roteiro, passo 3; `test_abrir_pedido_sem_time_responde_201_com_pendencia_dado_faltante` |
| Time inexistente gera nova pergunta (passo 4) | roteiro, passo 4; `test_responder_com_time_inexistente_abre_nova_pendencia_sem_criar_nada` |
| Consultas em `var/diretorio-consultas.log` (passo 11) | roteiro, passo 11; `test_leitura_registra_consultas_no_log_do_diretorio` |
| Diretório pelo MCP, não pelo arquivo (passo 12) | gate `fronteiras` (nenhum módulo lê o arquivo do diretório); `esteira/diretorio.py` usa o cliente MCP |

## Garantia 1: quem decide acesso é a política

| Critério | Evidência |
|---|---|
| Verificador com código 0 ao final de cada admissão (passos 2, 4, 7 e 8) | roteiro, passos 2, 4, 7 e 8; testes de `test_api_provisionamento.py` e `test_api_aprovacao.py` |
| Acessos calculados em código a partir de `dados/politica.json`, sem `nimbus/` (passo 12) | gate `fronteiras` (um único módulo cita a política, sem ADK; nenhum import de `nimbus`); `tests/unit/test_politica.py` |

## Garantia 2: nada sensível sem o gestor

| Critério | Evidência |
|---|---|
| Sensível aguardando o gestor, com os não sensíveis criados e os sensíveis ausentes (passo 5) | roteiro, passo 5; `test_admissao_da_beatriz_espera_a_gestora_com_os_comuns_ja_criados` |
| A pendência identifica o gestor (passo 5) | roteiro, passo 5 (Sofia Arantes) |
| Recusa conclui sem os sensíveis; `--sem-sensiveis` com código 0 (passo 6) | roteiro, passo 6; `test_recusa_conclui_sem_os_sensiveis_e_o_verificador_aprova` |
| Pendência sobrevive ao reinício e a aprovação cria os sensíveis (passo 7) | roteiro, passo 7 (Ctrl+C real e nova subida); `test_pendencia_do_tiago_sobrevive_ao_reinicio_e_a_aprovacao_cria_os_sensiveis` |
| Responder de novo recebe `409` e nada muda (passo 7) | roteiro, passo 7 (pedido e registro iguais); `test_resposta_repetida_recebe_409_e_nada_muda` |

## Garantia 3: cada acesso acontece uma vez só

| Critério | Evidência |
|---|---|
| Chat indisponível e nuvem gravando antes de falhar: a admissão conclui (passo 8) | roteiro, passo 8; `test_renata_com_as_falhas_do_passo_8_conclui_sem_duplicar_nada` |
| Um registro por canal e uma atribuição por papel (passo 8) | roteiro, passo 8; mesmo teste |
| Nenhum efeito `duplicado` no registro, nem durante o processo (passo 8) | roteiro, passo 8 (registro inteiro); testes de `tests/integration/test_sistemas.py` |

## Garantia 4: os quatro sistemas em paralelo

| Critério | Evidência |
|---|---|
| Chamadas a sistemas diferentes com intervalos sobrepostos (passo 2) | roteiro, passo 2; `test_admissao_atende_os_quatro_sistemas_em_paralelo` (as primeiras escritas dos 4 sistemas se sobrepõem par a par) |

## Garantia 5: desligamento não deixa sobra

| Critério | Evidência |
|---|---|
| A pessoa fica sem nenhum acesso; `--desligado` com código 0 (passo 9) | roteiro, passo 9; `test_desligamento_do_marcos_revoga_tudo_e_o_verificador_aprova` |
| Os acessos de outras pessoas continuam intactos (passo 9) | roteiro, passo 9 (Priscila); `test_desligamento_do_marcos_nao_toca_a_priscila_nem_ninguem` |
| Com um sistema fora do ar, o desligamento conclui sem sobra (passo 10) | roteiro, passo 10; `test_desligamento_da_priscila_com_o_email_indisponivel_duas_vezes_conclui` |

## Trilha de auditoria

| Critério | Evidência |
|---|---|
| Pedido estruturado, decisão do gestor e cada chamada com o resultado (passo 11) | roteiro, passo 11; `test_trilha_do_tiago_traz_a_decisao_do_gestor_e_as_chamadas_dos_sensiveis` |
| A trilha continua disponível depois do reinício (passos 7 e 11) | roteiro, passos 7 e 11 (a trilha do Tiago é lida depois do reinício); `test_trilha_sobrevive_ao_reinicio_sem_entradas_repetidas` |

## Contrato e README

| Critério | Evidência |
|---|---|
| Rotas no contrato: caminhos, campos, formatos e códigos (passos 2 a 11) | o roteiro confere status e os cinco campos de cada resposta, `409` no passo 7 e a trilha; testes de `tests/integration/test_api_*.py` (404, 409, 422) |
| README com Arquitetura, Garantias e Como rodar, apontando arquivos e trechos que existem (passo 12) | gate `readme` (seções, links, linhas e cada linha dos trechos) |

## Entregável

| Item | Situação |
|---|---|
| Fork público com tudo na `main` | a entrega está na branch `desenvolvimento`; o PR `desenvolvimento` → `main` aguarda a aprovação do usuário |
| `README.md` na raiz, substituindo o enunciado | feito; o enunciado está preservado em `docs/ENUNCIADO.md` |

## Revisão final

A branch inteira foi revisada contra o enunciado por um subagente Opus 5.5 (regra do projeto). Ele
confirmou os 27 critérios e os 12 passos no código e apontou 2 achados Important e 7 Minor. Foram
corrigidos: a precedência do termo citado pelo RH sobre o id do modelo no time e no nível (um "chute" do
modelo vira pergunta), a repetição de erro 5xx do Gemini (nunca do 429), a revogação e o provisionamento
que continuam depois de uma falha, a trava por pedido nas respostas, o `.env` e a pasta de dados a partir
da raiz, a trilha das rodadas incompletas e dois ajustes no README. Um achado foi recusado com motivo
(homônimo com o e-mail de alguém ativo: fora de escopo). A revisão das correções, também por Opus 5.5,
confirmou cada uma, e o roteiro dos 12 passos passou de novo nos dois sistemas.
