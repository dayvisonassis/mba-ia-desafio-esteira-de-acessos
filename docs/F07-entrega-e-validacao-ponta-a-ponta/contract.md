# Contrato — F07 Entrega e validação ponta a ponta

> Contrato operacional desta feature, gerado pelo `spec-writer` a partir do PRD e da spec.
> Consumido pelo `implement-feature` e pelo `evaluator`. Fonte normativa: `docs/ENUNCIADO.md`.

## Environment Contract

- Python 3.12 pelo uv 0.13; Git; um clone limpo do fork (`git clone`), com `.env` copiado de
  `.env.example` e a chave preenchida, e `uv sync`.
- Serviços da Nimbus no ar, em terminais separados, a partir da raiz do clone: `uv run nimbus-sistemas`
  e `uv run nimbus-diretorio`.
- Porta 8000 livre (o roteiro sobe a API).
- Linux: WSL com Ubuntu, uv instalado, o mesmo procedimento num clone limpo dentro do WSL.
- **Serviço com cota (Gemini):** a validação usa o modelo da entrega, `GEMINI_MODELO=gemini-3.1-flash-lite`
  (o padrão), **uma execução do roteiro por sistema operacional por passada**; o fluxo completo faz
  cerca de 9 chamadas ao modelo (Carla 1, Rodrigo 3, Beatriz 1, Tiago 1, Renata 1, Marcos 1,
  Priscila 1). **Orçamento por passada: até 30 chamadas** (duas execuções e folga para uma saída
  inválida repetida). Resposta 429/`RESOURCE_EXHAUSTED` é ambiente (PENDING).

## Quality Gates

- [ ] `protegidos`
- [ ] `segredos`
- [ ] `adk-fixado`
- [ ] `lock`
- [ ] `fronteiras`
- [ ] `lint`
- [ ] `typecheck`
- [ ] `unit`
- [ ] `integration`
- [ ] `readme` — a partir desta feature, na lista padrão

## Security review

required: no — a feature acrescenta documentação e um roteiro de validação que só chama a API e os
sistemas locais; nenhuma rota nem dado novo.

## Coverage Manifest

- Superfície `DOC-01` (README) → seções, garantias, links, linhas e trechos
- Superfície `VAL-01` (roteiro, modelo real, clone limpo, Windows) → os 12 passos
- Superfície `VAL-02` (roteiro, modelo real, clone limpo, WSL) → os 12 passos

## Surfaces & Behaviors

### Surface: `DOC-01` — `README.md`
- Estado inicial: o repositório na branch.
- Comportamentos:
  - [ ] seções Arquitetura, Garantias (1 a 5) e Como rodar
  - [ ] cada garantia aponta um arquivo `.py` e linhas que existem, com o trecho copiado do código

### Surface: `VAL-01` / `VAL-02` — `scripts/validar_fluxo.py`
- Estado inicial: clone limpo; `.env` com a chave; `uv sync`; os serviços da Nimbus no ar.
- Comportamentos:
  - [ ] passos 1 a 12 passam, com o Ctrl+C e a nova subida da API no passo 7

## Observable Criteria

- [ ] `F07-C01` — O `README.md` substitui o enunciado e tem as seções Arquitetura, Garantias e Como
      rodar; a seção Garantias aponta arquivos e trechos que existem no repositório (gate `readme`).
      `[source: Critério "O README tem as seções Arquitetura, Garantias e Como rodar…" (passo 12); Entregável]`
- [ ] `F07-C02` — A Arquitetura descreve o grafo do workflow, cada nó e o agente, com o motivo de cada
      escolha; cada garantia diz por que não depende do que o modelo decide. `[source: Entregável]`
- [ ] `F07-C03` — O Como rodar traz os pré-requisitos, as variáveis do `.env`, `uv sync`, os dois
      serviços da Nimbus em terminais separados a partir da raiz, o endereço do diretório terminando em
      `/mcp`, e o comando da API. `[source: Entregável; Dicas finais]`
- [ ] `F07-C04` — O roteiro de validação passa os passos 1 a 12 num clone limpo no Windows, com
      `gemini-3.1-flash-lite`. `[source: Fluxo do avaliador]`; Decisão.
- [ ] `F07-C05` — O roteiro de validação passa os passos 1 a 12 num clone limpo no Linux (WSL), com
      `gemini-3.1-flash-lite`. `[source: Fluxo do avaliador]`; Decisão.
- [ ] `F07-C06` — Passo 12: versão exata do ADK fixada; `dados/`, `nimbus/` e `testes/` idênticos aos do
      repositório base; nenhuma chave versionada; acessos calculados em código a partir de
      `dados/politica.json`, sem o modelo e sem `nimbus/`; diretório pelo MCP; README conferido (gates
      `adk-fixado`, `protegidos`, `segredos`, `fronteiras`, `readme`). `[source: Passo 12]`
- [ ] `F07-C07` — Tudo está na branch `main` do fork público (depois do PR). `[source: Entregável]`

## Test-suite hint

| Superfície / comportamento | Suíte |
|---|---|
| `DOC-01` | gate `readme` |
| `VAL-01`, `VAL-02` | runtime-only (modelo real, clone limpo) |
