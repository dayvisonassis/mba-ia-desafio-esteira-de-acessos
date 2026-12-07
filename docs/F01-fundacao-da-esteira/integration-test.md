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
