# Checklist de testes de integração — F01 Fundação da esteira

Escrito pelo `integration-test-writer` (modo autônomo), despachado pelo `implement-feature`.

## esteira/armazenamento.py — `tests/integration/test_armazenamento.py`

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_armazenamento_cria_a_pasta_e_o_banco_na_primeira_abertura` | sucesso (criação do ambiente) | pasta que não existe | `esteira.db` criado nela |
| `test_criar_pedido_grava_um_pedido_que_obter_pedido_le_de_volta` | sucesso; efeito verificado por releitura (V3) | texto "Admissão da Carla Mendes", relógio 23:00:00.123 | registro lido igual ao enviado: `aguardando_resposta`, pedido com as cinco chaves nulas, sem pendência, listas vazias, horários ISO com fuso |
| `test_criar_pedido_usa_o_id_e_a_situacao_informados` | sucesso com parâmetros opcionais | `pedido_id` "pedido-fixo", situação `falhou` | lido com esse id e essa situação |
| `test_obter_pedido_devolve_none_para_id_inexistente` | não encontrado | id desconhecido | `None` |
| `test_atualizar_pedido_grava_situacao_pedido_pendencia_acessos_e_horario` | sucesso da atualização; releitura (V3) | pedido, pendência de aprovação, criados e revogados; relógio 23:05:30.456 | releitura igual ao enviado; `atualizado_em` novo; `criado_em` e texto preservados |
| `test_atualizar_pedido_lanca_pedido_inexistente_para_id_desconhecido` | não encontrado na escrita | registro com id que não existe | `PedidoInexistente` com o id |
| `test_nova_instancia_sobre_a_mesma_pasta_le_o_que_a_anterior_gravou` | persistência entre instâncias (reinício) | grava, fecha, abre outra instância na mesma pasta | mesmo texto, acessos e `atualizado_em` |
| `test_criar_pedido_guarda_texto_com_aspas_e_comandos_sql_como_veio` | entrada hostil | texto com aspas, `DROP TABLE` e `<script>` | guardado e lido como veio; a tabela segue gravando |

### Crescimento de consultas

O projeto não declara contador de consultas (`GATES.md`): nenhum teste de crescimento e nenhum
desfecho.

### Notas

- Arquivo de linguagem aplicado: `references/languages/python.md` (integração).
- O alvo é um módulo de persistência, não um endpoint: autenticação, autorização e códigos de
  status não se aplicam (não há rota nem principal); validação de tipo fica com o `typecheck` e o
  pydantic, testados na unidade (`test_modelos.py`).
- Ambiente: banco SQLite real, privado de cada teste, em `tmp_path`, como a política de dados do
  `GATES.md` pede para os bancos da aplicação. A fixture `abrir` (escopo de função) fecha toda
  conexão aberta no fim do teste, inclusive quando ele falha; a pasta é descartada pelo pytest.
  Default aplicado: com um banco privado por teste, não há remoção registro a registro (D7).
- O relógio é injetado (`relogio`), para os horários serem determinísticos; os valores esperados
  são literais do que o teste enviou (V5).
- Regras do projeto (`docs/regras-de-teste.md`) seguidas: nenhum import de `nimbus`, nenhum banco
  em `var/` da raiz.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| 1 (8 testes) | `uv run python -m pytest tests/integration/test_armazenamento.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 8 | 8 passaram (0,44 s) |
| 1 — vermelho (E5) | mesmo comando, com cada expectativa invertida | 8 | 8 falharam na asserção, nenhum erro de fixture (o fechamento das conexões rodou) |
| 1 — restaurado | mesmo comando, arquivo restaurado da cópia fora do repositório | 8 | 8 passaram (0,40 s) |

## GET /pedidos/{pedido_id} — `tests/integration/test_api_fundacao.py`

### Testes

| Teste | Objetivo | Entrada | Esperado |
|---|---|---|---|
| `test_consultar_pedido_responde_404_em_json_para_id_inexistente` | não encontrado | `GET /pedidos/id-que-nao-existe` | 404, `{"erro": "pedido não encontrado"}` |
| `test_consultar_pedido_responde_200_com_os_cinco_campos_do_pedido_gravado` | sucesso | pedido da Beatriz gravado com pendência de aprovação e acessos | 200 e exatamente os cinco campos, com os valores gravados |
| `test_consultar_pedido_mostra_as_cinco_chaves_do_pedido_mesmo_sem_dados` | fronteira (pedido ainda vazio) | pedido recém-criado | 200; `pedido` com as cinco chaves nulas |
| `test_consultar_pedido_devolve_o_mesmo_pedido_depois_do_reinicio_da_aplicacao` | persistência no reinício | grava, encerra a aplicação, abre outra na mesma pasta | 200 nas duas, corpos idênticos |
| `test_consultar_pedido_responde_404_para_id_com_aspas_e_sql` | entrada hostil | `GET /pedidos/x' OR '1'='1` | 404, `{"erro": "pedido não encontrado"}` |

### Crescimento de consultas

O projeto não declara contador de consultas: nenhum teste de crescimento.

### Notas

- Autenticação e autorização: não se aplicam (fora de escopo no enunciado; a rota não exige
  principal). Validação: o único parâmetro é texto livre no caminho, sem regra; o segmento vazio
  leva a outra rota, então o caso não se aplica.
- Os pedidos são gravados pelo armazenamento que a própria aplicação abriu (`api.armazenamento`),
  num banco privado do teste; a fixture fecha a aplicação no fim, inclusive quando o teste falha.
- Aviso da biblioteca (não do código): `StarletteDeprecationWarning` do `TestClient` sobre o httpx.

### Execução

| Lote | Comando | Executados | Resultado |
|---|---|---|---|
| 1 (5 testes) | `uv run python -m pytest tests/integration/test_api_fundacao.py -q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider` | 5 | 5 passaram (0,30 s) |
| 1 — vermelho (E5) | mesmo comando, com cada expectativa invertida | 5 | 5 falharam na asserção, nenhum erro de fixture |
| 1 — restaurado | mesmo comando, arquivo restaurado da cópia fora do repositório | 5 | 5 passaram (0,25 s) |
| suíte | `uv run python scripts/run_gate.py integration` | 13 | 13 passaram |
