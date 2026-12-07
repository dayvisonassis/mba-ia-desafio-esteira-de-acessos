# Spec — F01. Fundação da esteira

Complexidade: **simple** (poucos componentes, 1 rota, um esquema SQLite pequeno, sem integração
externa nesta feature).

## 1. Visão técnica

**O quê.** O esqueleto executável da esteira: o pacote `esteira/` instalado junto com `nimbus/` pelo
`uv sync`, as dependências fixadas (com `google-adk==2.15.1` exato), a configuração lida de `.env`
num único módulo, o armazenamento SQLite dos pedidos em `var/`, a aplicação FastAPI com a rota
`GET /pedidos/{pedido_id}` e o objeto de resposta de cinco campos do contrato, e o comando
`uv run esteira-api`, que sobe a API em `http://localhost:8000`.

**Por quê.** Todas as features seguintes precisam de um lugar para o código, de configuração, de
persistência que sobreviva ao reinício (garantia 2 e trilha) e do formato de resposta do contrato
da API. Fixar isso primeiro deixa os gates `segredos` e `adk-fixado` verdes desde o início.

**Escopo.**

Incluído:
- pacote `esteira/` e o empacotamento ao lado de `nimbus` (`module-name` em lista);
- dependências: `google-adk==2.15.1`, `python-dotenv`; `[project.scripts] esteira-api`;
- `esteira/config.py` (único leitor de variáveis de ambiente), `.env.example`;
- `esteira/armazenamento.py` (tabela `pedidos`) e `esteira/modelos.py` (objeto de resposta);
- `esteira/api.py` (fábrica `criar_app`, `GET /pedidos/{pedido_id}`, erros em JSON);
- `esteira/principal.py` (`main`, falha imediata sem `GOOGLE_API_KEY`);
- fixture `api` no harness de integração (`tests/integration/conftest.py`).

Fora (features seguintes): abrir pedido e responder pendência (F02), trilha (F03), workflow e
sistemas (F04–F06), README (F07).

Entrada (Consome): nada de outra feature. Saída (Fornece, PRD): configuração, aplicação HTTP e
armazenamento de pedidos para F02 e F03; comando de subida e lista de variáveis para F07.

## 2. Impacto na arquitetura

| Componente | Arquivo |
|---|---|
| Manifesto e empacotamento | `pyproject.toml`, `uv.lock` |
| Configuração | `esteira/config.py`, `.env.example` |
| Armazenamento | `esteira/armazenamento.py` |
| Contrato de resposta | `esteira/modelos.py` |
| Aplicação HTTP | `esteira/api.py` |
| Ponto de entrada | `esteira/principal.py` |

```mermaid
graph TD
    OP["Operador: uv run esteira-api"] --> PR["esteira/principal.py main"]
    PR --> CF["esteira/config.py carregar_configuracao"]
    CF --> ENV[".env e variáveis de ambiente"]
    PR --> AP["esteira/api.py criar_app"]
    AP --> AR["esteira/armazenamento.py"]
    AR --> DB["var/esteira.db (SQLite)"]
    RH["Cliente HTTP"] --> RT["GET /pedidos/{pedido_id}"]
    RT --> AR
    RT --> MD["esteira/modelos.py PedidoResposta"]
```

## 3. Decisões técnicas

| Decisão | Escolha | Alternativa considerada | Custo aceito |
|---|---|---|---|
| Onde fica o código | pacote `esteira/` na raiz; `[tool.uv.build-backend] module-name = ["nimbus", "esteira"]` | workspace com dois pacotes | estrutura "não recomendada" pela documentação do uv, mas suportada; evita mexer na organização do repositório base |
| Comando da API | `[project.scripts] esteira-api = "esteira.principal:main"` → `uv run esteira-api` | `uv run uvicorn esteira.api:app` | um passo de empacotamento a mais; em troca, o comando é curto e independente de pasta atual |
| Leitura do `.env` | `python-dotenv` (`load_dotenv(override=False)`) em `esteira/config.py`, declarado explicitamente | ler o arquivo à mão | dependência a mais (já transitiva do ADK) |
| Configuração | `@dataclass(frozen=True) Configuracao`, construída por `carregar_configuracao()` ou à mão nos testes | variáveis globais | — |
| Falta de chave | `main` recusa subir (saída 2) com "Defina GOOGLE_API_KEY no arquivo .env (veja o README, seção Como rodar)" | subir e falhar cada pedido | rotas de consulta indisponíveis sem chave |
| Persistência | `sqlite3` da biblioteca padrão, WAL, um arquivo `var/esteira.db`, acesso serializado por `threading.Lock` | ORM; `aiosqlite` | chamadas síncronas curtas dentro de rotas assíncronas (arquivo local, um pedido por vez) |
| Formato de resposta | modelos Pydantic; `pendencia` como união de `PendenciaDadoFaltante` e `PendenciaAprovacao` | um modelo com campos opcionais e `exclude_none` | dois modelos, mas o JSON de cada tipo traz só os seus campos e `pedido` mantém as chaves com `null` |
| Erros | 404 `{"erro": "pedido não encontrado"}`; 422 `{"erro": "requisição inválida", "detalhes": [...]}` | o padrão do FastAPI (`{"detail": ...}`) | manipuladores próprios; segue o estilo do `nimbus/` |
| Endereço | `127.0.0.1:8000` fixos em `esteira/config.py` | variáveis de ambiente | menos variáveis no `.env` |

**Decisões registradas da entrevista (autorização do usuário para seguir a recomendação):**
- Decisão: a pasta dos bancos vem de `ESTEIRA_DIR_DADOS` (padrão `var`, relativo à pasta atual,
  que é a raiz quando o README é seguido); os testes passam a pasta direto na `Configuracao`.
- Decisão: `GOOGLE_GENAI_USE_VERTEXAI=FALSE` entra no `.env.example` para o ADK usar a chave do
  AI Studio mesmo que o ambiente do avaliador tenha a variável global.
- Decisão: a sessão do ADK de cada pedido terá o id do pedido; o arquivo `var/adk-sessoes.db` é
  reservado aqui e criado pela F02.

## 4. Componentes

| Arquivo | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `pyproject.toml` | Alterado | manifesto | `google-adk==2.15.1` e `python-dotenv` em `dependencies`; `esteira-api` em `[project.scripts]`; `module-name = ["nimbus", "esteira"]` |
| `uv.lock` | Alterado | trava | resolvido de novo com as dependências novas |
| `.env.example` | Novo | modelo do `.env` | `GOOGLE_API_KEY=` (vazia), `GEMINI_MODELO=gemini-3.1-flash-lite`, `NIMBUS_SISTEMAS_URL=http://localhost:8100`, `NIMBUS_DIRETORIO_URL=http://localhost:8765/mcp`, `ESTEIRA_DIR_DADOS=var`, `GOOGLE_GENAI_USE_VERTEXAI=FALSE`, cada uma com um comentário |
| `esteira/__init__.py` | Novo | pacote | docstring do pacote |
| `esteira/config.py` | Novo | configuração | `Configuracao` (chave_api, modelo, url_sistemas, url_diretorio, dir_dados, host, porta); `carregar_configuracao()` carrega `.env` e valida; `ConfiguracaoInvalida`; constantes dos padrões |
| `esteira/armazenamento.py` | Novo | persistência | `Armazenamento(dir_dados)`: cria a pasta e o banco, `criar_pedido`, `obter_pedido`, `atualizar_pedido`, `fechar`; JSON nas colunas de objeto |
| `esteira/modelos.py` | Novo | contrato | `Situacao`, `PedidoEstruturado`, `Gestor`, `PendenciaDadoFaltante`, `PendenciaAprovacao`, `Acessos`, `PedidoResposta`, `RegistroPedido` (forma armazenada) e a conversão para resposta |
| `esteira/api.py` | Novo | HTTP | `criar_app(configuracao)` com ciclo de vida que abre e fecha o `Armazenamento`; `GET /pedidos/{pedido_id}`; manipuladores de 404 e 422 em JSON |
| `esteira/principal.py` | Novo | ponto de entrada | `main()`: carrega a configuração (saída 2 com a mensagem se inválida), configura o log, registra endereço, modelo e URLs (nunca a chave), roda o uvicorn |
| `tests/integration/conftest.py` | Alterado | harness | fixture `api`: aplicação de `criar_app` sobre `tmp_path`, cliente `httpx.AsyncClient` com `ASGITransport`, e o `Armazenamento` acessível ao teste |

## 5. Contratos de API

### `GET /pedidos/{pedido_id}`

- **Autenticação:** nenhuma (fora de escopo).
- **Parâmetro de caminho:** `pedido_id` (texto).

**Resposta 200 — o objeto de cinco campos (o mesmo das três rotas do contrato):**

| Campo | Tipo | Descrição |
|---|---|---|
| `pedido_id` | texto | id do pedido |
| `situacao` | texto | `aguardando_resposta`, `concluido` ou `falhou` |
| `pendencia` | objeto ou `null` | `{"id", "tipo": "dado_faltante", "mensagem"}` ou `{"id", "tipo": "aprovacao", "mensagem", "gestor": {"id", "nome", "email"}, "acessos": [...]}` |
| `pedido` | objeto | `tipo`, `pessoa`, `time`, `cargo`, `nivel` — chaves sempre presentes, `null` quando desconhecido ou não aplicável |
| `acessos` | objeto | `criados` e `revogados`, listas de textos `"<sistema>:<recurso>"` |

```json
{
  "pedido_id": "7b3e2c1a-0d4f-4c1e-9a52-6f0b8d2e4a11",
  "situacao": "concluido",
  "pendencia": null,
  "pedido": {"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco", "cargo": "engenheiro-de-software", "nivel": "pleno"},
  "acessos": {"criados": ["email:carla.mendes@nimbus.dev", "github:risco"], "revogados": []}
}
```

**Erros:**

| Situação | HTTP | Corpo |
|---|---|---|
| pedido inexistente | 404 | `{"erro": "pedido não encontrado"}` |
| requisição fora do formato (qualquer rota) | 422 | `{"erro": "requisição inválida", "detalhes": [...]}` |

## 6. Modelo de dados

**Arquivo:** `<ESTEIRA_DIR_DADOS>/esteira.db` (padrão `var/esteira.db`). `journal_mode=WAL`.

**Tabela `pedidos`:**

| Coluna | Tipo | Nulo | Padrão | Descrição |
|---|---|---|---|---|
| `id` | TEXT | não | — | chave primária, UUID4 |
| `criado_em` | TEXT | não | — | ISO 8601 com fuso e milissegundos |
| `atualizado_em` | TEXT | não | — | idem |
| `texto` | TEXT | não | — | texto original do RH |
| `situacao` | TEXT | não | — | `aguardando_resposta`, `concluido` ou `falhou` |
| `pedido` | TEXT | não | `'{}'` | JSON do pedido estruturado |
| `pendencia` | TEXT | sim | NULL | JSON da pendência atual |
| `criados` | TEXT | não | `'[]'` | JSON da lista de acessos criados |
| `revogados` | TEXT | não | `'[]'` | JSON da lista de acessos revogados |

**Restrições:**

| Restrição | Tipo | Definição | Propósito |
|---|---|---|---|
| `pk_pedidos` | PRIMARY KEY | `id` | identidade |
| `ck_pedidos_situacao` | CHECK | `situacao IN ('aguardando_resposta','concluido','falhou')` | só os valores do contrato |

```sql
CREATE TABLE IF NOT EXISTS pedidos (
    id TEXT PRIMARY KEY,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    texto TEXT NOT NULL,
    situacao TEXT NOT NULL CHECK (situacao IN ('aguardando_resposta','concluido','falhou')),
    pedido TEXT NOT NULL DEFAULT '{}',
    pendencia TEXT,
    criados TEXT NOT NULL DEFAULT '[]',
    revogados TEXT NOT NULL DEFAULT '[]'
);
```

## 7. Estratégia de testes

| Arquivo | Tipo | Alvo | Meta |
|---|---|---|---|
| `tests/unit/test_config.py` | unit | `esteira/config.py` | padrões, leitura das variáveis, falta de chave |
| `tests/integration/test_armazenamento.py` | integration | `esteira/armazenamento.py` | gravar, ler, atualizar, reabrir (SQLite real em pasta temporária; o banco é fronteira) |
| `tests/unit/test_modelos.py` | unit | `esteira/modelos.py` | forma do JSON de resposta |
| `tests/integration/test_api_fundacao.py` | integration | `esteira/api.py` | rota, erros, reinício |

| Função | Descrição | Afirmações |
|---|---|---|
| `test_padroes_quando_so_a_chave_existe` | só `GOOGLE_API_KEY` definida | modelo `gemini-3.1-flash-lite`, URLs da Nimbus padrão, pasta `var`, porta 8000 |
| `test_variaveis_sobrescrevem_os_padroes` | todas definidas | cada campo com o valor da variável |
| `test_sem_chave_recusa_com_mensagem` | chave ausente ou vazia | `ConfiguracaoInvalida` com a mensagem que cita `GOOGLE_API_KEY` e o README |
| `test_cria_e_le_pedido` | `criar_pedido` + `obter_pedido` | mesmos campos, listas vazias, pendência `None` |
| `test_obter_inexistente_devolve_none` | id desconhecido | `None` |
| `test_atualiza_situacao_e_acessos` | `atualizar_pedido` | nova situação, listas e `atualizado_em` |
| `test_reabre_e_preserva` | fecha e abre outro `Armazenamento` na mesma pasta | o pedido continua lá |
| `test_resposta_tem_os_cinco_campos` | conversão do registro | chaves exatas `pedido_id`, `situacao`, `pendencia`, `pedido`, `acessos` |
| `test_pedido_mantem_chaves_nulas` | pedido parcial | `time`, `cargo`, `nivel` presentes com `null` |
| `test_pendencia_de_aprovacao_traz_gestor_e_acessos` | pendência `aprovacao` | `gestor` e `acessos` no JSON; `dado_faltante` sem eles |
| `test_pedido_inexistente_responde_404_em_json` | `GET /pedidos/x` | 404, `{"erro": "pedido não encontrado"}` |
| `test_pedido_existente_responde_200_com_cinco_campos` | pedido gravado | 200 e os cinco campos |
| `test_pedido_sobrevive_a_nova_instancia_da_aplicacao` | segunda aplicação sobre a mesma pasta | 200 com o mesmo conteúdo |

Checagem em ambiente (não é teste automatizado): `uv run esteira-api` sobe em `:8000` com a chave;
sem a chave sai com 2 e a mensagem; Ctrl+C encerra e o mesmo comando sobe de novo.
