# Checklist de testes de unidade — F02 Leitura do pedido

Escrito no protocolo do `unit-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/pessoas.py — `tests/unit/test_pessoas.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `derivar_email` | "Carla Mendes" | nenhum | `carla.mendes@nimbus.dev` | `test_derivar_email_usa_primeiro_nome_e_ultimo_sobrenome[simples]` |
| `derivar_email` | "Otávio Lins" | nenhum | `otavio.lins@nimbus.dev` | `…[acentos]` |
| `derivar_email` | "Maria da Silva Souza" | nenhum | `maria.souza@nimbus.dev` | `…[nomes-do-meio]` |
| `derivar_email` | espaços extras | nenhum | `rodrigo.salles@nimbus.dev` | `…[espacos-extras]` |
| `derivar_email` | "Ana D'Ávila" | nenhum | `ana.davila@nimbus.dev` | `…[apostrofo]` |
| `derivar_email` | "TIAGO PRADO" | nenhum | `tiago.prado@nimbus.dev` | `…[maiusculas]` |
| `derivar_email` | "Carla" (sem sobrenome) | nenhum | `ValueError` "não tem sobrenome" | `test_derivar_email_recusa_nome_sem_sobrenome` |
| `tem_sobrenome` | com sobrenome, só o nome, só o nome com espaços, vazio | nenhum | `True`, `False`, `False`, `False` | `test_tem_sobrenome_diz_se_ha_nome_e_sobrenome[…]` (4 casos) |

## esteira/leitura.py — `tests/unit/test_leitura.py`

### Comportamentos

| Unidade | Cenário | Dublês | Resultado esperado | Teste |
|---|---|---|---|---|
| `conferir` | Carla completa | `DiretorioFalso` (ponto de troca `ClienteDiretorio`) | conferido com e-mail e gestor Otávio Lins | `test_conferir_pedido_completo_devolve_o_conferido_com_email_e_gestor` |
| `conferir` | Rodrigo sem time | idem | falta `time`; "Qual é o time de Rodrigo Salles? Times do diretório: …" | `test_conferir_sem_time_pergunta_qual_e_o_time` |
| `conferir` | Rodrigo sem time | idem | pedido parcial com `time` nulo | `test_conferir_sem_time_mantem_o_pedido_parcial_com_time_nulo` |
| `conferir` | time citado "Jurídico" | idem | "O time Jurídico não existe no diretório. …" | `test_conferir_time_inexistente_diz_que_ele_nao_existe` |
| `conferir` | id nulo, citado "Dados" | idem | conferido `dados`, gestor Caio Ferraz | `test_conferir_acha_o_time_pelo_termo_citado_quando_o_id_veio_nulo` |
| `conferir` | cargo "gerente" | idem | pergunta do cargo com as opções | `test_conferir_cargo_inexistente_pergunta_o_cargo_com_as_opcoes` |
| `conferir` | nível citado "Sênior" | idem | `senior` | `test_conferir_reconhece_o_nivel_citado_com_acento` |
| `conferir` | nível "estagiário" | idem | pergunta do nível com as opções | `test_conferir_nivel_inexistente_pergunta_o_nivel` |
| `conferir` | sem time e sem nível | idem | uma pergunta pelos dois, com as opções | `test_conferir_pergunta_todos_os_dados_que_faltam_de_uma_vez` |
| `conferir` | sem tipo | idem | "O pedido é uma admissão ou um desligamento?" | `test_conferir_sem_tipo_pergunta_se_e_admissao_ou_desligamento` |
| `conferir` | sem tipo e sem pessoa | idem | pergunta pelos dois | `test_conferir_sem_tipo_e_sem_pessoa_pergunta_os_dois` |
| `conferir` | admissão de "Carla" | idem | pede o nome completo | `test_conferir_admissao_com_nome_sem_sobrenome_pede_o_nome_completo` |
| `conferir` | desligamento de Marcos | idem | e-mail do diretório; time, cargo e nível nulos | `test_conferir_desligamento_usa_o_email_do_diretorio` |
| `conferir` | desligamento de pessoa fora do diretório | idem | "Não encontrei … Qual é o nome completo ou o e-mail da pessoa?" | `test_conferir_desligamento_de_pessoa_fora_do_diretorio_pergunta_quem_e` |
| `conferir` | desligamento sem pessoa | idem | "Qual é o nome completo da pessoa?" | `test_conferir_desligamento_sem_pessoa_pergunta_o_nome` |
| `instrucao_para` | catálogo | nenhum | todas as linhas de ids presentes | `test_instrucao_para_lista_os_ids_validos_do_diretorio` |
| `instrucao_do_leitor` | catálogo na sessão | contexto falso com `state` | a instrução contém `- dados (Dados)` | `test_instrucao_do_leitor_le_o_catalogo_guardado_na_sessao` |

### Notas

- Arquivo de linguagem: `references/languages/python.md`. O diretório é fronteira (MCP): entra pelo
  ponto de troca `ClienteDiretorio`, com um falso que responde como o servidor (I2, I6).
  `derivar_email`, `tem_sobrenome` e `montar_pergunta` rodam de verdade dentro de `conferir` (I7).
- `criar_leitor` só monta o `Agent` (configuração, sem lógica própria): sem teste de unidade (F4); o
  agente é exercitado na integração com o modelo falso e na checagem com o modelo real.
- Valores esperados escritos à mão a partir do enunciado e da spec (V5).
- Ajuste do harness (`tests/unit/conftest.py`): a proteção `sem_rede` passou a bloquear
  `socket.create_connection` e `create_connection` do laço do asyncio, em vez de `socket.connect`,
  que impedia o asyncio de criar o próprio laço no Windows. Sondas: httpx síncrono e assíncrono
  continuam recusados.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| pessoas (11) | `uv run python -m pytest tests/unit/test_pessoas.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 11 | 11 passaram (0,04 s) |
| pessoas — vermelho (E4) | mesmo comando, expectativas invertidas | 11 | 11 falharam na asserção |
| pessoas — restaurado | mesmo comando | 11 | 11 passaram |
| leitura (17) | `… tests/unit/test_leitura.py …` | 17 | 17 passaram (1,3 s de sessão) |
| leitura — vermelho (E4) | mesmo comando, expectativas invertidas | 17 | 17 falharam na asserção |
| leitura — restaurado | mesmo comando | 17 | 17 passaram |
| suíte | `uv run python scripts/run_gate.py unit` | 55 | 55 passaram |

## Correção (revisão final)

Testes novos ou alterados pela onda de correções da revisão final; cada um foi invertido (vermelho na própria asserção), restaurado e rodado de novo (verde).

| Teste | Correção | Vermelho (inversão) | Restaurado |
|---|---|---|---|
| `test_conferir_id_de_time_que_nao_bate_com_o_termo_citado_vira_pergunta` | I1 | falta esperada com `citado="X"`: falhou | verde |
| `test_conferir_termo_citado_manda_sobre_o_id_escolhido_pelo_modelo` | I1 | `risco` no lugar de `dados`: falhou | verde |
| `test_conferir_id_do_modelo_vale_quando_o_termo_citado_o_contem_como_palavra` | I1 | `risco` no lugar de `dados`: falhou | verde |
| `test_conferir_id_de_nivel_que_nao_bate_com_o_termo_citado_vira_pergunta` | I1 | `citado="Y"`: falhou | verde |
| `test_conferir_reconhece_o_nivel_pelo_termo_citado_sem_o_id (4 casos)` | I1 | `esperado + "x"`: 4 falharam | verde |
