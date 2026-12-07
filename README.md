# Esteira de acessos da Nimbus

API que recebe pedidos de admissão e desligamento escritos pelo RH em português, entende o pedido com
um agente Gemini (Google ADK 2.x) e aplica a política de acessos da Nimbus nos quatro sistemas da
empresa (e-mail, GitHub, chat e nuvem). O modelo só lê o pedido: quem decide o que cada pessoa
recebe é a política, aplicada em código, e quem decide os acessos sensíveis é o gestor do time.

O enunciado do desafio está preservado, sem alteração, em [docs/ENUNCIADO.md](docs/ENUNCIADO.md).

## Arquitetura

### Visão geral

```mermaid
graph TD
    RH["RH e gestor: POST /pedidos, POST /pedidos/{id}/respostas"] --> API["esteira/api.py (FastAPI, porta 8000)"]
    SEG["Segurança: GET /pedidos/{id}, GET /pedidos/{id}/trilha"] --> API
    API --> EX["esteira/execucao.py: Esteira (um pedido = uma sessão do ADK)"]
    EX --> RUN["Runner + App (plugins=[PluginTrilha], ResumabilityConfig)"]
    RUN --> SES["var/adk-sessoes.db (SqliteSessionService)"]
    RUN --> WF["esteira/fluxo.py: Workflow"]
    WF --> MCP["Diretório: servidor MCP :8765/mcp"]
    WF --> LLM["Gemini (agente leitor_pedido)"]
    WF --> SIS["Sistemas da Nimbus :8100"]
    EX --> DB["var/esteira.db (pedidos e trilha)"]
```

A API é uma aplicação FastAPI ([esteira/api.py](esteira/api.py)). Cada pedido é uma sessão do ADK
com o mesmo id, executada pelo `Runner` sobre um único `Workflow` em grafo
([esteira/fluxo.py](esteira/fluxo.py)). As sessões ficam em SQLite (`var/adk-sessoes.db`), o que
permite retomar um pedido pausado mesmo depois de a API ser parada e subir de novo. O estado que a API
devolve (o objeto de cinco campos) e a trilha de auditoria ficam em outro banco SQLite
(`var/esteira.db`), escrito pela esteira, não pelo ADK.

### O grafo do workflow

```mermaid
graph TD
    START --> receber
    receber --> consultar_diretorio
    consultar_diretorio --> leitor_pedido["leitor_pedido (agente Gemini)"]
    leitor_pedido --> conferir_pedido
    conferir_pedido -- faltando --> perguntar_rh["perguntar_rh (RequestInput)"]
    perguntar_rh -- resposta do RH --> leitor_pedido
    conferir_pedido -- completo --> calcular_acessos
    calcular_acessos -- admissao --> provisionar_email
    calcular_acessos -- admissao --> provisionar_github
    calcular_acessos -- admissao --> provisionar_chat
    calcular_acessos -- admissao --> provisionar_nuvem
    calcular_acessos -- admissao --> aprovar_sensiveis["aprovar_sensiveis (RequestInput)"]
    provisionar_email --> juncao_sistemas["juncao_sistemas (JoinNode)"]
    provisionar_github --> juncao_sistemas
    provisionar_chat --> juncao_sistemas
    provisionar_nuvem --> juncao_sistemas
    aprovar_sensiveis -- decisão do gestor --> juncao_sistemas
    calcular_acessos -- desligamento --> revogar_email
    calcular_acessos -- desligamento --> revogar_github
    calcular_acessos -- desligamento --> revogar_chat
    calcular_acessos -- desligamento --> revogar_nuvem
    revogar_email --> juncao_revogacao["juncao_revogacao (JoinNode)"]
    revogar_github --> juncao_revogacao
    revogar_chat --> juncao_revogacao
    revogar_nuvem --> juncao_revogacao
    juncao_sistemas --> concluir
    juncao_revogacao --> concluir
```

| Nó | Tipo | O que faz | Por que assim |
|---|---|---|---|
| `receber` | código | guarda o texto original e abre a conversa com o RH | o texto volta ao agente a cada resposta do RH |
| `consultar_diretorio` | código | lê pelo servidor MCP os times (com o gestor), cargos e níveis válidos (`listar_times`, `listar_cargos`) | o diretório só é consultado pelo MCP; os ids válidos vão para a instrução do agente |
| `leitor_pedido` | **agente** (`LlmAgent` com `output_schema`) | transforma o texto em `tipo`, `pessoa`, `time`, `cargo`, `nivel` (ids do diretório ou `null`) | é a única parte que precisa de linguagem natural; o esquema de saída não tem campo de acesso, então o modelo não tem como escolher acesso |
| `conferir_pedido` | código | confere cada campo no diretório pelo MCP (`consultar_time`, `consultar_colaborador` no desligamento), deriva o e-mail pela regra 3 e decide: completo ou faltando. No time e no nível, o termo citado pelo RH tem precedência sobre o id do modelo: um id que não bate com o termo citado vira pergunta (o cargo não muda acesso) | o modelo pode errar ou inventar; a conferência é determinística e diz ao RH o que não existe ("O time Jurídico não existe no diretório…") |
| `perguntar_rh` | código com `RequestInput` | pausa o pedido com a pergunta; retomado, junta a resposta à conversa e volta ao agente | o pedido para sem criar nada até a resposta, e a pausa sobrevive ao reinício |
| `calcular_acessos` | código | aplica `dados/politica.json` ao time e ao nível (admissão) ou lista onde procurar a pessoa (desligamento) e roteia | a garantia 1: a lista de acessos sai da política, em código |
| `provisionar_email`, `_github`, `_chat`, `_nuvem` | código | cada um garante os acessos comuns do seu sistema com operações idempotentes e repetição | a garantia 4: os quatro em paralelo; a garantia 3: cada sistema trata repetição do seu jeito |
| `aprovar_sensiveis` | código com `RequestInput` | sem sensíveis, termina na hora; com eles, pausa à espera do gestor; aprovado, cria os sensíveis; recusado, termina sem eles | a garantia 2: só esse ramo pausa, os comuns são criados durante a espera |
| `juncao_sistemas`, `juncao_revogacao` | `JoinNode` do ADK | esperam todos os ramos | o pedido só conclui quando todos os sistemas terminam |
| `revogar_email`, `_github`, `_chat`, `_nuvem` | código | removem os acessos da pessoa em cada sistema, só pelo e-mail dela | a garantia 5 |
| `concluir` | código | junta os acessos criados ou revogados e marca o pedido como concluído ou falho | um ramo que esgota as tentativas devolve a falha como dado, sem cancelar os irmãos |

**O agente.** Há um agente só, o `leitor_pedido`
([esteira/leitura.py](esteira/leitura.py)), com o modelo da variável `GEMINI_MODELO` (padrão
`gemini-3.1-flash-lite`, o mais barato que passou no fluxo do avaliador). Ele recebe na instrução os
ids válidos do diretório e devolve um `PedidoLido` (pydantic). O diretório não é uma ferramenta do
agente: é consultado por código, pelo servidor MCP, antes e depois do agente (o enunciado permite:
"essa conferência pode ser feita pelo agente ou por código, desde que passe pelo servidor MCP").
Motivo: modelos pequenos costumam devolver resposta vazia quando combinam ferramenta e saída
estruturada, e a conferência por código é determinística.

**A trilha de auditoria** ([esteira/trilha.py](esteira/trilha.py)) tem duas entradas: um plugin do ADK
(`PluginTrilha`, `BasePlugin`) registra o texto recebido, cada pausa (pergunta ao RH ou pedido de
aprovação) e cada resposta humana (resposta do RH ou decisão do gestor); os nós de código registram o
que só eles sabem — o diretório consultado, o pedido estruturado já conferido, os acessos calculados,
cada chamada aos sistemas com o resultado e o fim do pedido. `GET /pedidos/{id}/trilha` devolve a lista
em ordem, com horário, etapa e detalhe, e ela continua disponível depois de reiniciar a API.

### Limitações do framework encontradas e como foram contornadas

| O que encontramos | Como contornamos |
|---|---|
| A saída de um agente não chega ao plugin como saída de nó (dica do enunciado) | o pedido estruturado entra na trilha pelo nó de código `conferir_pedido`, não pelo evento do agente |
| Ao retomar um pedido, o ADK reapresenta ao plugin os eventos já ocorridos | cada entrada do plugin tem uma chave estável (`recebido`, `pausa:<id>`, `resposta:<id>`) e a tabela da trilha ignora chave repetida (`UNIQUE` + `INSERT OR IGNORE`) |
| Fora do `adk web`, não há tela para responder a uma pausa | a API envia à mesma sessão uma `FunctionResponse` de nome `adk_request_input` com o id da pausa, que é o `id` da pendência ([esteira/execucao.py](esteira/execucao.py)) |
| Um nó com `rerun_on_resume` roda de novo na retomada | o id da pausa de aprovação é gerado antes, em `calcular_acessos`, cuja saída fica gravada na sessão; o ramo encontra o mesmo id ao rodar de novo |
| Uma exceção num ramo paralelo derruba o workflow e os ramos irmãos no meio | os ramos de provisionamento e revogação devolvem a falha como dado; `concluir` marca o pedido como `falhou` com o que chegou a ser criado |
| Modelos pequenos devolvem resposta vazia com ferramenta + saída estruturada | o diretório é consultado por código, pelo MCP; o agente só interpreta o texto |
| Os modelos Gemini 2.5 respondem 404 para contas novas do AI Studio | a esteira usa a linha 3.x (`gemini-3.1-flash-lite` por padrão) |
| No Windows, `localhost` custa ~1,3 s por conexão (tentativa em IPv6 recusada antes do IPv4) | os endereços padrão dos serviços são `127.0.0.1`; o `.env.example` traz os mesmos |

## Garantias

Cada garantia abaixo aponta o arquivo e as linhas que a implementam, com o trecho do código.

### Garantia 1: quem decide acesso é a política

A lista de acessos sai de `dados/politica.json`, aplicada em código ao time e ao nível conferidos no
diretório. [esteira/politica.py](esteira/politica.py#L96-L124) soma os três blocos e separa os
sensíveis:

```python
def calcular_acessos(politica: Politica, *, email: str, time: str, nivel: str) -> AcessosCalculados:
    ...
    blocos = (politica.todos, politica.por_time[time], politica.por_nivel[nivel])
    sensiveis = politica.sensiveis
    todos: list[Acesso] = []
    if any(bloco.email for bloco in blocos):
        todos.append(Acesso(sistema="email", recurso=email))
    for sistema, campo in CAMPOS_DA_POLITICA.items():
        recursos = _sem_repetir([r for bloco in blocos for r in getattr(bloco, campo)])
        todos.extend(Acesso(sistema=sistema, recurso=recurso) for recurso in recursos)
    ...
    return AcessosCalculados(
        email=email,
        comuns=[acesso for acesso in todos if not sensivel(acesso)],
        sensiveis=[acesso for acesso in todos if sensivel(acesso)],
    )
```

O nó `calcular_acessos` ([esteira/fluxo.py](esteira/fluxo.py#L183-L188)) chama essa função com o
pedido já conferido:

```python
        calculo = aplicar_politica(
            politica,
            email=str(node_input["email"]),
            time=str(node_input["time"]),
            nivel=str(node_input["nivel"]),
        )
```

**Por que não depende do modelo.** O agente devolve só os campos do pedido
([esteira/leitura.py](esteira/leitura.py#L27-L43)) — não existe campo de acesso no esquema de saída:

```python
class PedidoLido(BaseModel):
    """O que o agente leitor devolve: só os campos do pedido, nunca acessos."""
    ...
    time: str | None = Field(default=None, description="Id de um time válido, ou null.")
    ...
    nivel: str | None = Field(default=None, description="Id de um nível válido, ou null.")
```

E o time e o nível só chegam à política depois de conferidos no diretório pelo MCP. `politica.py` é o
único módulo que lê o arquivo da política e não importa o ADK nem o SDK do Gemini (o gate
`fronteiras` confere isso).

### Garantia 2: nada sensível sem o gestor

Os sensíveis ficam num quinto ramo, paralelo aos quatro sistemas, que pausa com `RequestInput` e só
cria os acessos depois de `{"aprovado": true}` ([esteira/fluxo.py](esteira/fluxo.py#L237-L271)):

```python
    @node(rerun_on_resume=True)
    async def aprovar_sensiveis(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Any]:
        ...
        resposta = ctx.resume_inputs.get(pausa)
        rotulos = [acesso.rotulo for acesso in calculo.sensiveis]
        if resposta is None:
            gestor = Gestor.model_validate(node_input["gestor"])
            yield RequestInput(
                interrupt_id=pausa,
                message=mensagem_de_aprovacao(gestor, str(node_input["pessoa"]), rotulos),
                payload=payload_de_aprovacao(gestor, rotulos),
                response_schema=None,
            )
            return
        aprovado = isinstance(resposta, dict) and resposta.get("aprovado") is True
        if not aprovado:
            ...
        resultados = await asyncio.gather(*(garantir(acesso) for acesso in calculo.sensiveis))
```

A resposta do gestor volta à mesma sessão como `FunctionResponse`, só para a pendência aberta
([esteira/execucao.py](esteira/execucao.py#L186-L214)); uma resposta repetida ou de outra pendência
recebe `409`:

```python
            pendencia = registro.pendencia
            if pendencia is None or pendencia.id != pendencia_id:
                raise PendenciaInexistente(pendencia_id)
            ...
            parte = types.Part(
                function_response=types.FunctionResponse(
                    id=pendencia_id, name=FUNCAO_PAUSA, response=conteudo
                )
            )
```

A espera sobrevive ao reinício porque as sessões ficam em SQLite e a aplicação é retomável
([esteira/api.py](esteira/api.py#L68-L82)):

```python
        sessoes = SqliteSessionService(str(configuracao.caminho_sessoes))
        ...
            plugins=[PluginTrilha(trilha)],
            resumability_config=ResumabilityConfig(is_resumable=True),
```

**Por que não depende do modelo.** Quais acessos são sensíveis vem do bloco `sensiveis` da política;
quem é o gestor vem do diretório (MCP); a decisão vem da API. O modelo não participa de nenhuma das
três coisas, e um sensível só é criado no caminho em que `aprovado` é o booleano `true`.

### Garantia 3: cada acesso acontece uma vez só

Cada sistema trata a chamada repetida de um jeito, e cada operação respeita o seu. No chat, a cada
tentativa a esteira lê o canal e só escreve se a pessoa não está lá, com uma chave de idempotência
determinística ([esteira/sistemas.py](esteira/sistemas.py#L186-L219)):

```python
            registros = leitura.corpo.get("registros") or []
            if any(registro.get("email") == email for registro in registros):
                return Provisionamento(acesso=rotulo, efeito="criado" if aplicou else "ja_existia")
            ...
                headers={"Idempotency-Key": f"esteira:{email}:{canal}"},
```

Na nuvem, que não tem chave de idempotência e no modo `grava_e_falha` já gravou quando responde `504`,
a esteira lê as atribuições antes de **cada** tentativa ([esteira/sistemas.py](esteira/sistemas.py#L221-L254)):

```python
            atribuicoes = leitura.corpo.get("atribuicoes") or []
            if any(
                atribuicao.get("email") == email and atribuicao.get("papel") == papel
                for atribuicao in atribuicoes
            ):
                return Provisionamento(acesso=rotulo, efeito="criado" if aplicou else "ja_existia")
```

No e-mail, `201` e `409` (a conta já existe) contam como sucesso; no GitHub, o `PUT` é idempotente por
natureza. A repetição diante de `5xx`, tempo esgotado ou conexão recusada tem espera exponencial
(0,5 s dobrando até 4 s; até 8 tentativas na admissão, 15 no desligamento). No chat e na nuvem, uma
escrita só se repete depois de a leitura confirmar que o efeito não existe; e-mail e GitHub repetem a
própria escrita, que é segura pela semântica deles (`409` e `PUT`)
([esteira/sistemas.py](esteira/sistemas.py#L394-L410)):

```python
            for tentativa in range(1, limite + 1):
                feito = await passo(cliente, tentativa)
                if feito is not None:
                    return feito
                if tentativa < limite:
                    await self._dormir(self.espera(tentativa))
        raise FalhaDeSistema(rotulo, f"sem sucesso depois de {limite} tentativas")
```

**Por que não depende do modelo.** As operações são código determinístico sobre a resposta HTTP de
cada sistema; o modelo não chama os sistemas. Nenhuma chamada do registro da Nimbus tem efeito
`duplicado`, nem durante o processo: o repetido nunca é criado, então não há nada a limpar.

### Garantia 4: os quatro sistemas em paralelo

A rota `admissao` abre uma tupla de ramos — um por sistema, mais o da aprovação — unidos por um
`JoinNode` ([esteira/fluxo.py](esteira/fluxo.py#L368-L388)):

```python
    ramos = (
        provisionar_email,
        provisionar_github,
        provisionar_chat,
        provisionar_nuvem,
        aprovar_sensiveis,
    )
    juncao = JoinNode(name="juncao_sistemas")
    ...
            (calcular_acessos, {"admissao": ramos, "desligamento": revogacao}),
            (ramos, juncao, concluir),
```

O ADK roda os ramos da tupla ao mesmo tempo; o `JoinNode` espera todos, e só então `concluir` dá o
pedido como concluído. No `GET /admin/registro`, as primeiras escritas dos quatro sistemas aparecem com
intervalos que se sobrepõem par a par.

**Por que não depende do modelo.** O paralelismo é a forma do grafo, declarada em código; o modelo
roda antes, só para ler o pedido.

### Garantia 5: desligamento não deixa sobra

O desligamento abre quatro ramos de revogação, um por sistema, sobre o e-mail conferido no diretório.
Como o GitHub e o chat não listam os times e canais de uma pessoa, a esteira procura em todos os times
e canais que aparecem na política, inclusive os sensíveis ([esteira/politica.py](esteira/politica.py#L134-L149)):

```python
    blocos = [
        politica.todos,
        *politica.por_time.values(),
        *politica.por_nivel.values(),
        politica.sensiveis,
    ]
    return AlvosDeRevogacao(
        times_github=_sem_repetir([time for bloco in blocos for time in bloco.times_github]),
        canais=_sem_repetir([canal for bloco in blocos for canal in bloco.canais]),
    )
```

Na nuvem, lê as atribuições **da pessoa** e remove cada uma pelo id
([esteira/sistemas.py](esteira/sistemas.py#L339-L369)):

```python
            atribuicoes = leitura.corpo.get("atribuicoes") or []
            return [a for a in atribuicoes if a.get("email") == email and a.get("id")]
```

E cada remoção insiste enquanto o sistema estiver fora do ar, contando `404` como sucesso
([esteira/sistemas.py](esteira/sistemas.py#L256-L276)):

```python
            if resposta.status == 204:
                return Revogacao(acesso=rotulo, efeito="removido")
            if resposta.status == 404:
                return Revogacao(acesso=rotulo, efeito="removido" if aplicou else "nao_existia")
            ...
        return await self._com_repeticao(rotulo, passo, self.tentativas_revogacao)
```

**Por que não depende do modelo.** A pessoa é conferida no diretório pelo MCP (`consultar_colaborador`)
e o e-mail usado nas remoções é o do diretório. Onde procurar vem da política; o que remover vem da
leitura de cada sistema. As rotas de remoção do e-mail, do GitHub e do chat levam o e-mail da pessoa,
e na nuvem só são removidos os ids que a leitura por e-mail devolveu — os acessos de outra pessoa não
são tocados.

## Como rodar

### Pré-requisitos

- Python 3.12 ou mais novo e o [uv](https://docs.astral.sh/uv/) (o uv instala o Python, se faltar).
- Git.
- Uma chave do Google AI Studio (Gemini).

### Configuração

Na raiz do clone:

```bash
cp .env.example .env          # no Windows (cmd): copy .env.example .env
# edite o .env e preencha GOOGLE_API_KEY
uv sync
```

| Variável | Obrigatória | Padrão | Para quê |
|---|---|---|---|
| `GOOGLE_API_KEY` | sim | — | chave do Google AI Studio |
| `GOOGLE_GENAI_USE_VERTEXAI` | não | `FALSE` | usa o AI Studio, não o Vertex AI |
| `GEMINI_MODELO` | não | `gemini-3.1-flash-lite` | modelo do agente leitor |
| `NIMBUS_SISTEMAS_URL` | não | `http://127.0.0.1:8100` | sistemas simulados da Nimbus |
| `NIMBUS_DIRETORIO_URL` | não | `http://127.0.0.1:8765/mcp` | servidor MCP do diretório (termina em `/mcp`) |
| `ESTEIRA_DIR_DADOS` | não | `var` | pasta dos bancos da esteira (`esteira.db`, `adk-sessoes.db`) |

O `.env` não é versionado; o `.env.example` traz as mesmas variáveis, sem valores secretos. Sem
`GOOGLE_API_KEY`, a API não sobe e diz o que falta.

### Subir os serviços e a API

Cada um num terminal separado, **a partir da raiz do projeto**:

```bash
uv run nimbus-sistemas     # terminal 1: sistemas da Nimbus em http://localhost:8100
uv run nimbus-diretorio    # terminal 2: diretório (MCP) em http://localhost:8765/mcp
uv run esteira-api         # terminal 3: a esteira em http://localhost:8000
```

Para parar a API, Ctrl+C. Ao subir de novo com o mesmo comando, os pedidos que esperavam resposta
continuam de onde pararam.

Um pedido que termina em `falhou` (um sistema ficou fora do ar além do limite de tentativas) se
resolve abrindo o mesmo pedido de novo. É seguro, porque as operações são idempotentes: o que já
existe não é criado de novo e o que já saiu não é removido de novo.

### Usar a API

```bash
curl -s -X POST localhost:8000/pedidos -H "Content-Type: application/json" \
  -d '{"texto": "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."}'

curl -s -X POST localhost:8000/pedidos/<pedido_id>/respostas -H "Content-Type: application/json" \
  -d '{"pendencia_id": "<id da pendência>", "resposta": {"texto": "É do time de Dados"}}'

curl -s -X POST localhost:8000/pedidos/<pedido_id>/respostas -H "Content-Type: application/json" \
  -d '{"pendencia_id": "<id da pendência>", "resposta": {"aprovado": true}}'

curl -s localhost:8000/pedidos/<pedido_id>
curl -s localhost:8000/pedidos/<pedido_id>/trilha
```

`POST /pedidos` responde `201`; as respostas a pendências, `200` (`404` para pedido inexistente, `409`
para pendência que não é a atual, `422` para corpo fora do formato). O corpo é sempre o objeto
`pedido_id`, `situacao`, `pendencia`, `pedido`, `acessos`, como no contrato do enunciado.

### Roteiro de validação

O roteiro [scripts/validar_fluxo.py](scripts/validar_fluxo.py) executa e confere, na ordem, os 12
passos do fluxo do avaliador. Com o `.env` preenchido, `uv sync` feito, os dois serviços da Nimbus no
ar e a porta 8000 livre:

```bash
uv run python scripts/validar_fluxo.py
```

Ele sobe a API com `uv run esteira-api`, para a API com Ctrl+C no passo 7 e a sobe de novo com o mesmo
comando, e imprime uma linha por verificação. Sai com código 0 quando os 12 passos passam, 1 quando
uma verificação falha (dizendo o passo e qual) e 3 quando o problema é de ambiente (serviço fora do
ar, cota do modelo esgotada). O log da API fica em `var/validacao-api.log`. O fluxo completo faz cerca
de 9 chamadas ao modelo.

### Testes e gates de qualidade

```bash
uv run python scripts/run_gate.py           # todos os gates (os serviços da Nimbus precisam estar no ar)
uv run python scripts/run_gate.py --lista   # o que cada gate confere
```

Os testes próprios ficam em `tests/` (unidade e integração) e nunca chamam o Gemini: o modelo é
trocado por um dublê. A pasta `testes/` do repositório base não é alterada. A documentação dos gates
está em [GATES.md](GATES.md), e o processo de desenvolvimento (PRD, specs, contratos, checklists e o
roteiro) em [docs/](docs/ROTEIRO.md).
