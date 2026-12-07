# Spec — F07. Entrega e validação ponta a ponta

Complexidade: **medium** (documento da entrega conferido por gate, roteiro dos 12 passos com controle
do processo da API, validação em clone limpo no Windows e no Linux).

## 1. Visão técnica

**O quê.** Três entregas:
- o `README.md` da raiz, que substitui o enunciado (preservado em `docs/ENUNCIADO.md`), com as seções
  **Arquitetura** (o grafo do workflow, cada nó e o agente, com o motivo de cada escolha),
  **Garantias** (para cada uma das cinco, o arquivo e o trecho de código que a implementam e por que
  não depende do modelo) e **Como rodar** (pré-requisitos, variáveis do `.env`, comandos);
- o gate `readme` na lista padrão;
- `scripts/validar_fluxo.py`, o roteiro que executa os 12 passos do fluxo do avaliador, na ordem,
  conferindo cada verificação, e que sobe, para com Ctrl+C e sobe de novo o processo da API.

**Por quê.** "Entregável" e "Fluxo do avaliador" do enunciado: o README com as três seções, apontando
arquivos e trechos que existem (passo 12), e as cinco garantias de pé do ambiente limpo ao último
desligamento.

## 2. Impacto na arquitetura

| Componente | Arquivo |
|---|---|
| Documento da entrega | `README.md` (substitui o enunciado) |
| Gate `readme` na lista padrão | `scripts/run_gate.py`, `GATES.md` (alterados) |
| Roteiro dos 12 passos | `scripts/validar_fluxo.py` (novo) |

## 3. Decisões técnicas

| Decisão | Escolha | Alternativa | Motivo |
|---|---|---|---|
| Quem sobe os serviços da Nimbus no roteiro | o avaliador (dois terminais, como no README); o roteiro confere que estão no ar | o roteiro sobe tudo | é o que o passo 1 descreve; o roteiro só controla a API, porque o passo 7 a reinicia |
| Ctrl+C no roteiro | Linux: `SIGINT` ao grupo do processo; Windows: `CTRL_BREAK_EVENT` ao grupo (o uvicorn trata `SIGBREAK` como Ctrl+C); sem saída em 20 s, encerra à força e avisa | matar o processo | reproduz o Ctrl+C do passo 7, com o encerramento normal da aplicação |
| Verificador | o executável `nimbus-verificar` do ambiente do projeto | `uv run` a cada chamada | o mesmo programa, sem o custo de subir o uv a cada conferência |
| Falha de uma verificação | o roteiro para, diz o passo e a verificação, e sai com código 1 | seguir | "se qualquer verificação falhar, a entrega está incompleta" |
| Cota esgotada (429/`RESOURCE_EXHAUSTED` no log da API) | sai com código 3 e diz que é ambiente | contar como defeito | regra do projeto |
| Modelo | o do `.env` (padrão `gemini-3.1-flash-lite`) | forçar | o avaliador usa o `.env`; a validação final roda com o padrão da entrega |
| Passo 12 | `scripts/run_gate.py protegidos segredos adk-fixado lock fronteiras readme` | conferências próprias | os gates já conferem exatamente isso |
| README: trechos | blocos copiados do código, precedidos do link com as linhas (`arquivo.py#Lx-Ly`) | descrição sem trecho | o passo 12 confere que o README aponta "arquivos e trechos que existem"; o gate `readme` reprova trecho inventado |

## 4. Componentes

| Arquivo | Novo/alterado | Conteúdo |
|---|---|---|
| `README.md` | Substituído | Arquitetura (grafo em Mermaid, nós, agente, motivos, limitações do framework e contornos), Garantias 1 a 5 (link + trecho + por que não depende do modelo), Como rodar (pré-requisitos, `.env`, `uv sync`, os três comandos, consultas úteis, roteiro de validação, testes) |
| `scripts/run_gate.py` | Alterado | `readme` com `padrao=True` |
| `GATES.md` | Alterado | o `readme` na lista padrão |
| `scripts/validar_fluxo.py` | Novo | `python scripts/validar_fluxo.py`: confere os serviços, sobe a API, executa os passos 1 a 12, para a API; código 0 (tudo passou), 1 (uma verificação falhou), 3 (ambiente) |

## 5. Contratos

Sem rota nova. Saída do roteiro: uma linha por verificação (`[passo N] ok — …` ou
`[passo N] FALHOU — …`) e o resumo.

## 6. Modelo de dados

Nenhum.

## 7. Estratégia de testes

| Alvo | Como |
|---|---|
| `README.md` | gate `readme` (estrutura, links, linhas e trechos) |
| `scripts/validar_fluxo.py` | executado de ponta a ponta com o modelo real, num clone limpo, no Windows e no Linux (WSL) — runtime-only |
| Regressão | os 9 gates anteriores |
