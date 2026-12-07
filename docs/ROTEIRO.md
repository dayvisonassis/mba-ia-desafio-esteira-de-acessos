# Roteiro de implementação — esteira de acessos da Nimbus

Checklist do trabalho, atualizado a cada etapa concluída (commit e push na branch
`desenvolvimento`). A fonte dos critérios é o enunciado, preservado em
[ENUNCIADO.md](ENUNCIADO.md). Cada feature passa por `spec-writer` → `implement-feature` →
`evaluator` até sair CLEAN.

## Estado atual

- **Etapa:** CONCLUÍDO — PR [#1](https://github.com/dayvisonassis/mba-ia-desafio-esteira-de-acessos/pull/1) aberto e relatório final em [RELATORIO-FINAL.md](RELATORIO-FINAL.md).
- **Próximo passo:** aprovação e merge do PR pelo usuário.
- **Atualizado em:** 2026-12-07 07:51 (-03:00).

## Fase 0 — Preparação

- [x] Branch `desenvolvimento` criada a partir da `main`
- [x] Skills SDD copiadas e adaptadas (locais, fora do Git)
- [x] Teste do context7 e da chave do Gemini (modelos 2.5 recusam contas novas; 3.x funcionam)
- [x] Regras do projeto em `CLAUDE.md` (local, no `.gitignore`)
- [x] Enunciado preservado em `docs/ENUNCIADO.md`
- [x] Este roteiro
- [x] Retomada automática agendada: crons na sessão às HH:21 (reset + 2 min) e de segurança a cada
      20 min; tarefa de contingência `EsteiraAcessos-Retomada` no Windows (reset + 40 min)
- [x] Primeiro push da branch

## Fase 1 — Pesquisa técnica do ADK 2.x

- [x] Escolher e fixar a versão exata do `google-adk` (série 2, ≥ 2.2.0): **2.15.1**
- [x] Ler no código-fonte e na documentação: workflow em grafo, nós de código, ramos paralelos e
      junção, `RequestInput` e retomada fora do `adk web`, plugins e callbacks, `Runner`/`App`,
      sessões persistentes, cliente MCP com HTTP, `output_schema`
- [x] Protótipo: ramos paralelos com intervalos sobrepostos no registro da Nimbus, pausa só do ramo
      de aprovação, retomada num processo novo com a sessão em SQLite
- [x] Protótipo: laço de dado faltante (pergunta → "Jurídico" → nova pergunta → "Dados") em três
      processos, `RetryConfig` e plugin
- [x] Agente nos modelos candidatos: 9/9 nos dois "flash-lite"; padrão `gemini-3.1-flash-lite`
      (mais barato), desenvolvimento com `gemini-3.5-flash-lite`
- [x] Notas em [pesquisa-adk.md](pesquisa-adk.md)

## Fase 2 — PRD

- [x] `prd-writer` no modo de fonte normativa → [PRD.md](PRD.md): 7 features, os 27 critérios de
      aceite e os 12 passos do fluxo do avaliador rastreados (`[source: …]`)

## Fase 3 — Gates de qualidade

- [x] `gate-builder` → [GATES.md](../GATES.md) e `scripts/run_gate.py` (10 gates)
- [x] Gates de conformidade do passo 12: `protegidos`, `segredos`, `adk-fixado`, `lock`,
      `fronteiras`, `readme` — 37 sondas de violação plantada numa cópia descartável, todas como
      esperado
- [x] `lint` (ruff), `typecheck` (mypy), `unit` e `integration` (pytest em `tests/`, fora de
      `testes/`), com o harness: sem rede na unidade, sem Gemini na integração, sistemas resetados
- [x] Regras de teste do projeto em [regras-de-teste.md](regras-de-teste.md)

## Fase 4 — Features

Divisão final do [PRD](PRD.md), seção 8 (ondas: F01 → F02 → F03 → F04 → F05, F06 → F07).

- [x] F01 Fundação: projeto, dependências fixadas, configuração, `.env.example`, API de pé —
      **CLEAN** (40 testes; processo real conferido: sem chave sai com 2, 404/200, reinício)
- [x] F02 Leitura do pedido: agente com `output_schema`, diretório pelo MCP, pendência
      `dado_faltante` e nova pergunta para dado inexistente — **CLEAN** (92 testes; modelo real
      `gemini-3.5-flash-lite` com reinício real da API: ids exatos em 5 chamadas)
- [x] F03 Trilha de auditoria: plugin do ADK e nós de código gravando o pedido estruturado, as
      perguntas e respostas, a decisão do gestor e cada chamada aos sistemas; `GET .../trilha` —
      **CLEAN** (129 testes; modelo real com reinício real: trilha igual e sem repetição)
- [x] F04 Política e provisionamento: acessos calculados em código, quatro sistemas em paralelo,
      idempotência por sistema e repetição diante de falhas — **CLEAN** (171 testes; modelo real:
      passos 2, 4 e 8 com verificadores 0, sobreposição entre os 4 sistemas, nenhum `duplicado`)
- [x] F05 Aprovação do gestor: pendência `aprovacao` com o gestor, sensíveis só após aprovar,
      recusa sem erro, sobrevivência ao reinício, `409` na resposta repetida — **CLEAN** (193 testes;
      modelo real com reinício real: passos 5, 6, 7 e 11)
- [x] F06 Desligamento: revogação completa nos quatro sistemas, sem tocar em outras pessoas,
      insistindo diante de falhas — **CLEAN** (214 testes; modelo real: passos 9 e 10)
- [x] F07 Entrega: `README.md` (Arquitetura, Garantias, Como rodar) e o fluxo completo do avaliador
      num clone limpo — gates 10/10; `scripts/validar_fluxo.py` passa os 12 passos em clone limpo no
      Windows (75 s) e no WSL Ubuntu 22.04 (46 s) com `gemini-3.1-flash-lite`; **PENDING** só por
      F07-C07 (tudo na `main`), que depende do merge do PR pelo usuário

## Fase 5 — Conclusão

- [x] Fluxo do avaliador, os 12 passos, num clone limpo, com o modelo de validação — Windows, 75 s,
      `gemini-3.1-flash-lite` (`scripts/validar_fluxo.py`)
- [x] O mesmo fluxo num clone limpo no Linux (WSL), porque o avaliador pode não usar Windows — Ubuntu
      22.04, 46 s
- [x] Conferência de todos os critérios de aceite, item a item — [VERIFICACAO.md](VERIFICACAO.md)
- [x] Revisão por subagente Opus 5.5 e correção do que ele apontar — 2 Important e 7 Minor; 8 corrigidos
      e reverificados por outra revisão Opus 5.5, 1 recusado com motivo
- [x] Push e PR `desenvolvimento` → `main` no fork — [PR #1](https://github.com/dayvisonassis/mba-ia-desafio-esteira-de-acessos/pull/1)
- [x] Relatório final — [RELATORIO-FINAL.md](RELATORIO-FINAL.md)
- [x] Limpeza: cancelar os agendamentos de retomada

## Registro de decisões

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-06 | Trabalho na branch `desenvolvimento`, entrega na `main` por PR | o enunciado exige tudo na `main`; a branch protege a `main` durante o desenvolvimento |
| 2026-12-06 | Artefatos do processo versionados; skills e `CLAUDE.md` só locais | decisão do usuário |
| 2026-12-06 | Modelos Gemini da linha 3.x | os modelos 2.5 respondem 404 para contas novas |
| 2026-12-06 | Validação final também no Linux (WSL) | o avaliador pode rodar fora do Windows; o usuário liberou WSL e Docker |
| 2026-12-06 | Modelo Gemini: o mais barato que cumpra o fluxo do avaliador (candidatos "flash-lite" 3.x) | pedido do usuário |
| 2026-12-06 | Navegador, se necessário: Chromium sem interface, nunca o plugin claude-in-chrome | pedido do usuário; o plugin pede permissões |
| 2026-12-06 | `google-adk==2.15.1` | versão de correção madura; a 2.16.0 tinha 3 dias; detalhes em pesquisa-adk.md |
| 2026-12-06 | Padrão `gemini-3.1-flash-lite`; desenvolvimento com `gemini-3.5-flash-lite` | mais barato que cumpre a tarefa (9/9); preserva a cota do modelo da entrega |
| 2026-12-06 | Diretório consultado por código via MCP; o agente só interpreta o texto, com os ids válidos na instrução | evita a resposta vazia de modelo pequeno depois de ferramenta; o enunciado permite conferência por código |
| 2026-12-06 | Sessões do ADK em SQLite com `ResumabilityConfig` | retomada num processo novo comprovada no protótipo |
| 2026-12-07 | Trilha numa tabela própria de `var/esteira.db`, alimentada pelo plugin (mensagens e pausas, chaves estáveis) e pelos nós de código; `INSERT OR IGNORE` por chave | o ADK reapresenta eventos ao plugin na retomada; a saída do agente não chega ao plugin (dica do enunciado) |
| 2026-12-07 | A trilha mascara a chave da API (segredos com 8+ caracteres) e trechos em formato de chave do Google; `pedido_falhou` registra a primeira exceção da esteira na cadeia de causas | nenhuma entrada pode expor a chave; uma chave curta de teste destruiria o texto; a causa útil é a da esteira |
| 2026-12-07 | Paralelismo por quatro nós `provisionar_*` abertos por rota com tupla e unidos por `JoinNode`; repetição por operação dentro do cliente (8 tentativas, 0,5 s dobrando até 4 s, 10 s por chamada) | o enunciado pede ramos paralelos e junção; repetir o nó inteiro refaria operações concluídas |
| 2026-12-07 | Chat e nuvem leem antes de cada escrita; chat com `Idempotency-Key` `esteira:<email>:<canal>`; e-mail e GitHub repetem a própria escrita | cada sistema trata repetição de um jeito; nenhuma chamada pode ter efeito `duplicado` |
| 2026-12-07 | Falha definitiva de um sistema não lança no ramo: o ramo devolve o que criou e o motivo, e `concluir` marca `falhou` | uma exceção cancelaria os ramos irmãos no meio; `acessos.criados` deve listar o que chegou a ser criado |
| 2026-12-07 | Aprovação como quinto ramo paralelo (`aprovar_sensiveis`, `rerun_on_resume`), com o id da pausa gerado em `calcular_acessos` | só o ramo pausa e os comuns são criados durante a espera; o id precisa ser o mesmo quando o ramo roda de novo na retomada |
| 2026-12-07 | `acessos.criados` mostra, durante a espera, os comuns já criados (cada ramo grava `criados_<sistema>` no estado) | os acessos já existem nos sistemas; a resposta diz o que o pedido criou |
| 2026-12-07 | Desligamento em quatro ramos paralelos de revogação, só pelo e-mail conferido: e-mail `DELETE` (404 conta), GitHub e chat lendo os times e canais da política, nuvem lendo as atribuições da pessoa e apagando por id; 15 tentativas | "insistir até concluir"; "ninguém mais é afetado"; GitHub e chat não listam os acessos de uma pessoa |
| 2026-12-07 | Roteiro `scripts/validar_fluxo.py`: o avaliador sobe os serviços da Nimbus; o roteiro controla só a API, parando com Ctrl+C real (SIGINT no Linux, Ctrl+Break no Windows, que o uvicorn trata como Ctrl+C) | o passo 7 exige parar e subir a API com o mesmo comando |
| 2026-12-07 | F07 fica PENDING até o merge do PR (critério F07-C07, tudo na `main`) | o merge é decisão do usuário; todos os outros critérios da F07 foram verificados |
| 2026-12-07 | Revisão final: o termo citado pelo RH tem precedência sobre o id do modelo no time e no nível; um id incoerente vira pergunta | o modelo não pode "chutar" um time ou nível que decide acesso (critério do passo 4) |
| 2026-12-07 | O agente leitor repete erro 5xx do Gemini (até 3 tentativas), nunca o 429 | um soluço do provedor não pode matar um pedido; cota esgotada é ambiente |
| 2026-12-07 | Recusado: conferir homônimo com e-mail de colaborador ativo | "admitir quem já está ativo" está fora de escopo e a regra do e-mail é fixa; perguntar ao RH seria um beco sem saída |
