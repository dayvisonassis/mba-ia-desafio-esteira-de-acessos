# Gates de qualidade

Verificações determinísticas, de passa ou não passa, que protegem a esteira de acessos. Construídas
pelo `gate-builder` em 2026-12-06 (plano em
[docs/architecture/gate-plan-2026-12-06.md](docs/architecture/gate-plan-2026-12-06.md)); cada
feature declara no seu `contract.md` os `id`s que valem para ela.

## Como rodar

```
uv run python scripts/run_gate.py              # gates padrão, na ordem abaixo; para na 1ª falha
uv run python scripts/run_gate.py <id> [<id>…] # só os gates pedidos, inclusive os opcionais
uv run python scripts/run_gate.py --lista      # lista os gates
```

Saída: `0` passou; `1` um gate reprovou; `3` o ambiente não permitiu verificar (por exemplo, os
serviços da Nimbus fora do ar para o gate `integration`). Saída `3` é problema de ambiente, nunca
defeito do código.

## Lista de gates

| Ordem | `id` | Comando | Padrão | Verifica |
|---|---|---|---|---|
| 1 | `protegidos` | `scripts/gates/protegidos.py` | sim | `dados/`, `nimbus/` e `testes/` idênticas ao commit base |
| 2 | `segredos` | `scripts/gates/segredos.py` | sim | nenhuma chave versionada; `.env` ignorado; `.env.example` completo e sem segredo |
| 3 | `adk-fixado` | `scripts/gates/adk_fixado.py` | sim | `google-adk==X.Y.Z`, série 2, ≥ 2.2.0, igual no `uv.lock` |
| 4 | `lock` | `uv lock --check` | sim | `uv.lock` coerente com o `pyproject.toml` |
| 5 | `fronteiras` | `scripts/gates/fronteiras.py` | sim | sem `nimbus`, sem leitura direta do diretório, ambiente só em `esteira/config.py`, política num módulo sem modelo |
| 6 | `lint` | `ruff check` + `ruff format --check` em `esteira/`, `scripts/`, `tests/` | sim | estilo e erros comuns, zero avisos |
| 7 | `typecheck` | `mypy esteira` | sim | tipos do pacote da solução |
| 8 | `unit` | `pytest tests/unit` | sim | suíte de unidade |
| 9 | `integration` | `pytest tests/integration` | sim | suíte de integração, com os serviços da Nimbus no ar |
| 10 | `readme` | `scripts/gates/readme.py` | sim (desde a F07) | README com as seções e as referências que existem |

O `readme` ficou fora da lista padrão até a feature F07 substituir o enunciado pelo README da
entrega; desde a F07 ele está na lista padrão.

### `protegidos`
- **Reprova:** qualquer diferença entre o commit base e o HEAD, ou entre o commit base e a cópia de
  trabalho, sob `dados/`, `nimbus/` e `testes/`, e arquivo novo não ignorado nessas pastas.
- **Padrão aceito:** não tocar nessas pastas. Para restaurar: `git checkout 9acdff9 -- <pasta>`.

### `segredos`
- **Reprova:** `.env` versionado ou não ignorado; `.env.example` ausente, sem `GOOGLE_API_KEY` ou sem
  uma variável que `esteira/` lê, ou com valor numa variável secreta (nome com KEY, SECRET, TOKEN,
  PASSWORD, SENHA ou CHAVE); chave do Google (`AIza` + 35, ou `AQ.` + 40 ou mais caracteres) ou o valor
  de uma variável secreta do `.env` local em arquivo versionado, arquivo novo não ignorado ou commit
  do histórico. Nunca imprime o valor.
- **Padrão aceito:** segredos só no `.env` local; o `.env.example` lista todas as variáveis, as
  secretas vazias. Uma chave que chegou a um commit tem de ser **revogada** no Google AI Studio, além
  de sair do histórico.
- **Exceções:** nenhuma. Este gate substitui os gates de segurança por ferramenta, recusados no
  plano.

### `adk-fixado`
- **Reprova:** `google-adk` ausente das dependências do projeto, sem `==X.Y.Z`, fora da série 2,
  abaixo de 2.2.0, ou com outra versão no `uv.lock`.
- **Padrão aceito:** `"google-adk==2.15.1"` em `[project].dependencies` (decisão em
  [docs/pesquisa-adk.md](docs/pesquisa-adk.md)).

### `lock`
- **Reprova:** `uv.lock` desatualizado em relação ao `pyproject.toml`.
- **Padrão aceito:** depois de mudar dependências, `uv lock` (com os serviços parados no Windows; ver
  "Ambiente de desenvolvimento").

### `fronteiras`
- **Reprova** (análise da árvore sintática, em todo `.py` fora das pastas protegidas):
  - F1, import de `nimbus` (import, from-import, `__import__`, `importlib.import_module`), inclusive
    em testes e scripts;
  - F2, qualquer referência ao arquivo do diretório da empresa em string;
  - F3, `os.getenv`/`os.environ` em `esteira/` fora de `esteira/config.py`;
  - F4, mais de um módulo de `esteira/` citando o arquivo da política, ou esse módulo importando
    `google.adk` ou `google.genai`.
- **Padrão aceito:** o diretório só pelo cliente MCP; a configuração lida só em `esteira/config.py`;
  a política lida e aplicada num único módulo de código puro, que o workflow chama.

### `lint`
- **Reprova:** qualquer achado do ruff (regras `E`, `F`, `W`, `I`, `B`, `UP`, `SIM`, `RUF`; linha de
  100 colunas) ou arquivo fora da formatação do ruff, em `esteira/`, `scripts/` e `tests/`.
- **Padrão aceito:** `uv run ruff format esteira scripts tests` e `uv run ruff check --fix …` antes
  de commitar. Sem `# noqa` para calar um achado, salvo `E402` em script que ajusta `sys.path`.

### `typecheck`
- **Reprova:** erro do mypy em `esteira/` (funções sem anotação de tipo inclusive:
  `disallow_untyped_defs`).
- **Padrão aceito:** tipos explícitos; `# type: ignore` só com o código do erro e o motivo ao lado.

### `unit` e `integration`
- **Reprova:** teste vermelho. Pasta sem testes passa com aviso (o gate cobra quando houver).
- **Padrão aceito:** ver "Perfil de testes".

### `readme`
- **Reprova:** README sem as seções "Arquitetura", "Garantias" e "Como rodar"; sem as subseções
  "Garantia 1" a "Garantia 5" com link para um `.py` que existe; link para arquivo inexistente ou para
  linha além do fim; caminho entre crases que não existe; linha de um bloco de código da seção
  Garantias que não existe no arquivo do link que o precede.
- **Padrão aceito:** cada garantia com `[arquivo](caminho.py#Lx-Ly)` seguido do trecho copiado do
  arquivo (linhas inteiras; `...` para omitir).

## Pastas protegidas (Protected paths)

- **Commit base:** `9acdff9`, idêntico, blob a blob, ao repositório base
  `devfullcycle/mba-ia-desafio-esteira-de-acessos` (conferido em 2026-12-06).
- **Pastas que não podem mudar:** `dados/`, `nimbus/`, `testes/`. Ficam fora do escopo de `lint` e
  `typecheck`, e nenhuma skill escreve nelas — a restauração exata ao commit base é a única exceção.
- **Pacote proibido à solução:** `nimbus` (o mundo externo, não biblioteca), em produção e em testes.
- **Arquivo alcançado só por serviço:** `dados/diretorio.json`, só pelo servidor MCP em
  `http://localhost:8765/mcp`.
- **Arquivo da política:** `dados/politica.json`, lido por um único módulo de `esteira/`.

## Perfil de testes (test profile)

### Suítes

| Suíte | Tipo | Fontes cobertas | Onde ficam e como se chamam | Gate |
|---|---|---|---|---|
| `unit` | unit | `esteira/` (política, e-mail, montagem de pedidos e pendências, operações idempotentes com transporte HTTP simulado, nós de código do workflow) | `tests/unit/test_<assunto>.py`, funções `test_<comportamento>` | `unit` |
| `integration` | integration | `esteira/` pela API e pelo workflow, contra os serviços reais da Nimbus | `tests/integration/test_<assunto>.py`, funções `test_<comportamento>` | `integration` |

`testes/test_sistemas.py` é do repositório base, testa os sistemas simulados e **não** é suíte da
solução: nenhuma skill escreve ali, e nenhum gate o roda.

### Runner, linguagem e comandos

- Runner: `pytest` 9.1 com `pytest-asyncio` 1.5 (`asyncio_mode=auto`: funções `async def test_…`
  rodam sem marcador); Python 3.12; arquivos `.py`; import da solução por `from esteira… import …`.
- Opções comuns (o gate as passa): `-q --import-mode=importlib -o asyncio_mode=auto -o pythonpath=.
  -p no:cacheprovider`. Com `importlib`, um teste não importa outro módulo de teste nem o
  `conftest.py`: o que é compartilhado vem por fixture.
- Uma seleção: `uv run python -m pytest tests/unit/test_politica.py::test_soma_os_tres_blocos -q
  --import-mode=importlib -o asyncio_mode=auto -o pythonpath=. -p no:cacheprovider`
- Suíte inteira: `uv run python scripts/run_gate.py unit` ou `uv run python scripts/run_gate.py
  integration`.
- Idioma do código de teste e dos checklists: português.
- Tempo: até 1 s por teste de unidade; na integração, cada escrita nos sistemas leva ~800 ms.
- Cobertura mínima: nenhuma além do que o contrato de cada feature pede.

### Ambiente

- `unit`: nenhum. A fixture automática `sem_rede` (`tests/unit/conftest.py`) recusa qualquer conexão.
- `integration`: os serviços da Nimbus no ar (`uv run nimbus-sistemas`, porta 8100;
  `uv run nimbus-diretorio`, porta 8765, endereço terminado em `/mcp`), a partir da raiz. O gate
  confere as portas antes e sai com `3` se estiverem fechadas. Fixtures (`tests/integration/conftest.py`):
  - `nimbus`: cliente HTTP dos sistemas, com `POST /admin/reset` antes e depois, falhas desligadas no
    fim;
  - `url_diretorio`: endereço do servidor MCP;
  - `verificador`: roda `nimbus-verificar` como comando externo e devolve o processo (código 0 =
    conforme);
  - `sem_gemini` (automática): recusa resolver `googleapis.com`;
  - `abrir_api` e `api` (acrescentadas pela F01): a aplicação de `criar_app` em processo, com o
    ciclo de vida executado pelo `TestClient` do FastAPI, sobre uma pasta de dados temporária.
    Devolvem um `ApiDeTeste` com `.cliente` (o `TestClient`), `.armazenamento` (para preparar e
    conferir dados) e `.fechar()` (encerra como o Ctrl+C). `abrir_api(**ajustes)` aceita campos
    da `Configuracao` e pode ser chamada de novo sobre a mesma pasta para simular o reinício; tudo o
    que abriu é fechado no fim do teste. Pontos de troca (F02): `abrir_api(modelo=..., diretorio=...)`;
    sem `modelo`, entra um `ModeloFalso` vazio, que leva o pedido a `falhou` se for chamado. A partir
    da F04, `abrir_api` depende de `nimbus` (os sistemas são resetados antes e depois do teste, porque
    uma admissão cria acessos de verdade) e aceita `sistemas=ClienteSistemas(...)`; o padrão é o
    cliente real com a espera da repetição reduzida (`sistemas_de_teste()`: 0,01 s, teto 0,05 s);
  - `ModeloFalso` (classe do `conftest.py`, F02): dublê do Gemini. `ModeloFalso(respostas=[(trecho,
    saída)])` devolve, em JSON, a saída da última entrada cujo trecho aparece no texto enviado ao
    modelo; `.chamadas` guarda cada texto recebido; `erros=[exceção, ...]` (opcional) faz as
    primeiras chamadas lançarem essas exceções, uma por chamada (por exemplo, um `ServerError`
    503 do google-genai, para provar a repetição do leitor). Importado por
    `from tests.integration.conftest import ModeloFalso`.
- Autenticação: não há (fora de escopo no enunciado).

### Política de dados

- Os sistemas simulados são descartáveis: estado inicial por `POST /admin/reset` (fixture `nimbus`).
- Os bancos da aplicação ficam em `tmp_path`, nunca em `var/` da raiz.
- Nunca tocar `dados/`, `nimbus/`, `testes/`; nunca importar `nimbus`; nunca ler o diretório direto.

### Regras do projeto

[docs/regras-de-teste.md](docs/regras-de-teste.md) — obrigatórias; prevalecem sobre as genéricas
onde forem mais rígidas.

### Contador de consultas

O projeto não tem verificação de crescimento de consultas (não há banco relacional consultado por
endpoint de listagem).

## E2E e design system

Não se aplicam: a entrega é só API, sem interface. Não há gate `e2e` nem `design-system`.

## O que estes gates NÃO verificam (What these gates do NOT check)

- **O modelo real.** Nenhum gate chama o Gemini: a qualidade da extração com o modelo de verdade (cargo
  e nível trocados, resposta vazia, latência, cota) só aparece nas execuções roteirizadas com o modelo
  real, na avaliação de cada feature e no roteiro de validação da F07.
- **O fluxo do avaliador de ponta a ponta**, inclusive o reinício da API por Ctrl+C num processo de
  verdade e a subida pelos comandos do README num clone limpo: só o roteiro de validação da F07.
- **Outros sistemas operacionais.** Os gates rodam onde forem chamados; a execução no Linux (WSL) é
  parte da F07.
- **A qualidade do texto do README** (se a Arquitetura explica o motivo de cada escolha): o gate
  `readme` confere estrutura e referências, não a explicação.
- **Segurança além dos segredos.** Os gates de segurança por ferramenta (dependências com CVE, SAST,
  IaC) foram recusados no plano; não há varredura dessas classes.
- **Tipos fora de `esteira/`**: `scripts/` e `tests/` passam pelo `lint`, não pelo `typecheck`.
- **O modo de falha `lento`** dos sistemas e a concorrência entre dois pedidos (fora de escopo).

## Ambiente de desenvolvimento

- **Windows:** com `nimbus-sistemas`, `nimbus-diretorio` ou a API rodando, o `uv` não consegue
  reinstalar o projeto (os executáveis de `.venv\Scripts` ficam presos). Pare os serviços antes de
  `uv add`/`uv sync`/`uv lock` com mudança de dependência.
- Os gates rodam com o Python do projeto: sempre por `uv run`.
