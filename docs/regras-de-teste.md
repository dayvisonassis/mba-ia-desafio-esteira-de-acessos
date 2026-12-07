# Regras de teste do projeto

Regras próprias desta esteira, apontadas pelo perfil de testes do [GATES.md](../GATES.md). Valem
para as suítes `unit` e `integration` e, onde forem mais rígidas que as regras genéricas das skills de
teste, prevalecem. Elas existem porque o enunciado ([ENUNCIADO.md](ENUNCIADO.md)) restringe o
repositório inteiro, testes inclusive.

## Fronteiras do enunciado

1. **Nunca importar `nimbus`**, de nenhum jeito: o pacote é o mundo externo, não biblioteca. Para
   conferir o resultado da política, rode o verificador como comando externo pela fixture
   `verificador` (integração) ou compare com valores esperados escritos no próprio teste (unidade).
2. **Nunca ler `dados/diretorio.json`.** O diretório é consultado só pelo servidor MCP; na unidade,
   ele é substituído por um dublê no ponto de troca do cliente de diretório.
3. **Nunca escrever em `dados/`, `nimbus/` ou `testes/`**, nem criar arquivos nessas pastas. O gate
   `protegidos` reprova qualquer diferença.
4. O valor esperado de um acesso vem da regra do enunciado aplicada à mão no teste (por exemplo,
   `risco` + `pleno` dá `deploy-homolog`), nunca do código sob teste nem de `nimbus/`.

## O modelo Gemini

5. **Nenhum teste chama o Gemini.** O modelo é substituído por um dublê no ponto de troca que a
   aplicação oferece (o modelo do agente é injetável). A suíte de unidade recusa qualquer conexão de
   rede, e a de integração recusa resolver `googleapis.com`; as duas proteções são do harness e não
   podem ser desligadas por um teste.
6. Nenhum teste depende de `GOOGLE_API_KEY`.

## Os sistemas simulados

7. Na unidade, as chamadas HTTP aos sistemas usam `httpx.MockTransport`, reproduzindo o
   comportamento documentado de cada sistema (409 do e-mail, `ja_era_membro` do GitHub,
   `Idempotency-Key` do chat, a nuvem que grava e responde 504).
8. Na integração, os sistemas são os reais, descartáveis: use a fixture `nimbus`, que faz
   `POST /admin/reset` antes e depois do teste e desliga as falhas no fim. Um teste que liga falhas
   com `POST /admin/falhas` não precisa desligá-las.
9. Cada escrita nos sistemas leva cerca de 800 ms: prefira poucos cenários de integração, cada um
   cobrindo um comportamento completo, a muitos cenários pequenos.
10. Para provar idempotência, confira `GET /admin/registro` (nenhum efeito `duplicado`) e
    `GET /admin/estado` (um registro por canal, uma atribuição por papel), não só a resposta da API.

## Dados da aplicação

11. Os bancos da aplicação (pedidos, trilha, sessões do ADK) ficam numa pasta temporária do teste
    (`tmp_path`), nunca em `var/` da raiz.
12. Teste de reinício: feche a aplicação e abra outra instância sobre a mesma pasta temporária; não
    reaproveite objetos da primeira.
