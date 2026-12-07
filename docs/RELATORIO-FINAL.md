# Relatório final — desafio "esteira de acessos da Nimbus"

**Situação:** implementação concluída, revisada e validada. A entrega está no PR
[#1](https://github.com/dayvisonassis/mba-ia-desafio-esteira-de-acessos/pull/1)
(`desenvolvimento` → `main`, no fork), aguardando a sua aprovação. Depois do merge, o último item do
"Entregável" — tudo na branch `main` do fork público — fica cumprido.

## O que foi entregue

- **A API** (FastAPI + Google ADK `2.15.1` + Gemini), em `http://localhost:8000`, com as rotas do
  contrato: `POST /pedidos`, `POST /pedidos/{id}/respostas`, `GET /pedidos/{id}` e
  `GET /pedidos/{id}/trilha`.
- **As cinco garantias, por construção, sem depender do modelo:**
  - a política decide os acessos, em código: `esteira/politica.py`, o único módulo que lê a política,
    sem ADK;
  - nada sensível sem o gestor: um ramo paralelo pausa com `RequestInput` e sobrevive ao reinício;
  - cada acesso acontece uma vez só: operações idempotentes por sistema e repetição com leitura antes
    da escrita;
  - os quatro sistemas são atendidos em paralelo: ramos do workflow e `JoinNode`;
  - o desligamento não deixa sobra: quatro ramos de revogação, só pelo e-mail conferido no diretório.
- **A trilha de auditoria** persistente: plugin do ADK mais nós de código, com chaves estáveis contra os
  eventos que o ADK reapresenta, e sem segredos.
- **O README** substitui o enunciado (preservado em `docs/ENUNCIADO.md`). Tem as seções Arquitetura,
  Garantias (arquivo, linhas e trecho de cada uma) e Como rodar.
- **O roteiro `scripts/validar_fluxo.py`**, que executa e confere os 12 passos do fluxo do avaliador, com
  Ctrl+C real no passo 7.

## Evidências

| Conferência | Resultado |
|---|---|
| Roteiro dos 12 passos, clone limpo, Windows, `gemini-3.1-flash-lite` | ok (75 s; 78 s depois das correções) |
| O mesmo no Linux (WSL, Ubuntu 22.04) | ok (46 s; 49 s depois das correções) |
| Gates de qualidade (`scripts/run_gate.py`) | 10/10 verdes |
| Testes próprios (sem chamar o Gemini) | 142 de unidade e 88 de integração |
| Critérios de aceite do enunciado | 27/27, cada um com a evidência em `docs/VERIFICACAO.md` |
| Revisão final por subagente Opus 5.5 | 2 Important e 7 Minor; 8 corrigidos e reverificados por outra revisão Opus 5.5; 1 recusado com motivo (relatórios em `docs/revisao-final/`) |

Cada feature (F01 a F07) passou pelo ciclo `spec-writer` → `implement-feature` → `evaluator` das
skills SDD adaptadas. Cada avaliação teve uma passada própria no modelo real. O estado de cada feature
está em `docs/progress.json`: F01 a F06 estão CLEAN. A F07 está PENDING só pelo critério "tudo na
`main`", que depende do merge.

## Decisões que tomei em seu nome

As decisões estão registradas com o motivo em `docs/ROTEIRO.md`, seção "Registro de decisões". As
principais:

- **Modelo.**
  - `gemini-3.1-flash-lite` é o padrão da entrega: o mais barato que cumpriu o fluxo nos testes.
  - `gemini-3.5-flash-lite` foi usado no desenvolvimento, para preservar a cota do modelo da entrega.
  - Os modelos 2.5 respondem 404 para contas novas.
- **Diretório.** É consultado por código, pelo MCP; o agente só interpreta o texto, com os ids válidos
  na instrução. Motivo: modelos pequenos devolvem resposta vazia com ferramenta e saída estruturada.
- **Revisão final, achado recusado.** O achado do homônimo com o e-mail de alguém ativo ficou de fora.
  O enunciado põe "admitir quem já está ativo" fora de escopo e fixa a regra do e-mail; perguntar ao RH
  seria um beco sem saída. Se eu estiver errado, um homônimo real receberia acessos na conta de outra
  pessoa.
- **Revisão final, pontos que ficaram como estão:**
  - o dicionário de travas por pedido não é podado. Custo se errado: memória que cresce devagar num
    processo muito longo;
  - um sistema fora do ar além do limite agora consome o orçamento de repetição de cada acesso. Custo se
    errado: um pedido falho demora mais a responder;
  - os 15 itens que o revisor deixou de julgar estão todos fora de escopo pelo enunciado.
- **Correções que fiz sem subagente** (só documentação):
  - normalizei os fins de linha de três checklists;
  - fiz dois ajustes de texto no README.

## O que você precisa saber

- **No seu WSL (Ubuntu)**, instalei o `uv` em `~/.local/bin` para a validação no Linux. Os clones de
  validação e os `.env` temporários (com a chave) foram apagados no fim de cada execução.
- **A chave do Gemini** nunca foi versionada. O gate `segredos` confere os arquivos e o histórico.
- **Ficaram fora de escopo**, conforme o enunciado:
  - autenticação: qualquer um pode responder a uma pendência pela API;
  - concorrência entre pedidos;
  - reinício da API no meio do provisionamento;
  - readmissão.
- **Para rodar ou revalidar:** README, seção "Como rodar"; a validação é
  `uv run python scripts/validar_fluxo.py`, com os serviços da Nimbus no ar.

## Próximo passo seu

Aprovar e fazer o merge do PR #1. Opcionalmente, rodar o roteiro de validação na `main` depois do merge.
