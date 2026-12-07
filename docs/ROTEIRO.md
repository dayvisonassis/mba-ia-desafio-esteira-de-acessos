# Roteiro de implementação — esteira de acessos da Nimbus

Checklist do trabalho, atualizado a cada etapa concluída (commit e push na branch
`desenvolvimento`). A fonte dos critérios é o enunciado, preservado em
[ENUNCIADO.md](ENUNCIADO.md). Cada feature passa por `spec-writer` → `implement-feature` →
`evaluator` até sair CLEAN.

## Estado atual

- **Etapa:** Fase 0 — preparação.
- **Próximo passo:** pesquisa do ADK 2.x (Fase 1).
- **Atualizado em:** 2026-12-06 22:20 (-03:00).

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

- [ ] Escolher e fixar a versão exata do `google-adk` (série 2, ≥ 2.2.0)
- [ ] Ler no código-fonte e na documentação: workflow em grafo, nós de código, ramos paralelos e
      junção, `RequestInput` e retomada fora do `adk web`, plugins e callbacks, `Runner`/`App`,
      sessões persistentes, `McpToolset` com HTTP, `output_schema`
- [ ] Protótipo mínimo: pausa por `RequestInput`, reinício do processo, retomada pela API
- [ ] Agente com MCP nos modelos candidatos: latência, acerto de cargo e nível, resposta vazia
      depois de ferramenta; escolha do modelo de desenvolvimento e do de validação
- [ ] Notas em `docs/pesquisa-adk.md`

## Fase 2 — PRD

- [ ] `prd-writer` no modo de fonte normativa → `docs/PRD.md`, com cada critério de aceite e cada
      passo do fluxo do avaliador rastreado (`[source: …]`)

## Fase 3 — Gates de qualidade

- [ ] `gate-builder` → `GATES.md` e `scripts/run_gate.py`
- [ ] Gates de conformidade do passo 12: pastas protegidas idênticas à base, nenhum `import nimbus`,
      nenhuma leitura de `dados/diretorio.json`, ADK fixado, nenhuma chave versionada e
      `.env.example` completo, README com as seções e referências que existem
- [ ] Lint (`ruff`) e testes próprios (`pytest`, fora de `testes/`)

## Fase 4 — Features

A lista final sai do PRD; esta é a divisão prevista.

- [ ] F01 Fundação: projeto, dependências fixadas, configuração, `.env.example`, API de pé
- [ ] F02 Leitura do pedido: agente com `output_schema`, diretório pelo MCP, pendência
      `dado_faltante` e nova pergunta para dado inexistente
- [ ] F03 Política e provisionamento: acessos calculados em código, quatro sistemas em paralelo,
      idempotência por sistema e repetição diante de falhas
- [ ] F04 Aprovação do gestor: pendência `aprovacao` com o gestor, sensíveis só após aprovar,
      recusa sem erro, sobrevivência ao reinício, `409` na resposta repetida
- [ ] F05 Desligamento: revogação completa nos quatro sistemas, sem tocar em outras pessoas,
      insistindo diante de falhas
- [ ] F06 Trilha de auditoria: pedido estruturado, perguntas e respostas, decisão do gestor e cada
      chamada aos sistemas, persistente
- [ ] F07 Entrega: `README.md` (Arquitetura, Garantias, Como rodar) e o fluxo completo do avaliador
      num clone limpo

## Fase 5 — Conclusão

- [ ] Fluxo do avaliador, os 12 passos, num clone limpo, com o modelo de validação
- [ ] O mesmo fluxo num clone limpo no Linux (WSL), porque o avaliador pode não usar Windows
- [ ] Conferência de todos os critérios de aceite, item a item
- [ ] Revisão por subagente Opus 5.5 e correção do que ele apontar
- [ ] Push e PR `desenvolvimento` → `main` no fork
- [ ] Relatório final
- [ ] Limpeza: cancelar os agendamentos de retomada

## Registro de decisões

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-06 | Trabalho na branch `desenvolvimento`, entrega na `main` por PR | o enunciado exige tudo na `main`; a branch protege a `main` durante o desenvolvimento |
| 2026-12-06 | Artefatos do processo versionados; skills e `CLAUDE.md` só locais | decisão do usuário |
| 2026-12-06 | Modelos Gemini da linha 3.x | os modelos 2.5 respondem 404 para contas novas |
| 2026-12-06 | Validação final também no Linux (WSL) | o avaliador pode rodar fora do Windows; o usuário liberou WSL e Docker |
