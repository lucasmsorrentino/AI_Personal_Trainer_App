# Camada de LLM (`coach.llm`)

O Coach fala com o LLM só por aqui. O código pede o **alias da tarefa** —
`planner`, `chat`, `report` — e nunca o nome do modelo: nomes, endpoint e
referência de chave vivem só no `config/litellm.yaml` (regra da spec
«Camada de IA»). O `planner` vai à API da Anthropic (Claude Opus 5.5), com a
chave em `ANTHROPIC_API_KEY` e a Z.ai de reserva; `chat` e `report` vão à API
da Z.ai, com a chave do plano (P-05) em `ZAI_API_KEY`. As chaves são lidas na
hora da chamada, via LiteLLM.

## Cliente

```python
from coach.llm import LlmClient, LlmCallRecord

registros: list[LlmCallRecord] = []
client = LlmClient(recorder=registros.append)  # recorder: protocolo simples

resposta = client.complete(
    "planner",
    [{"role": "user", "content": "..."}],
    schema=plano_json_schema,  # opcional: saída estruturada estrita
)
resposta.text          # conteúdo devolvido
resposta.model         # modelo real que atendeu (pode ser o do fallback)
resposta.tokens_input  # / tokens_output, latency_s
resposta.cost_usd      # custo de referência, ou None sem preço no YAML
resposta.finish_reason # "length" = cortado no limite de tokens; None = veio sem (fim natural)
```

- **Registro:** toda chamada gera um `LlmCallRecord` (sucesso ou erro:
  timeout, erro do provedor, limite) entregue ao `recorder` injetado. Gravar
  na tabela `llm_call` é papel da composição (T-026). Alias desconhecido é
  erro de programação e não gera registro.
- **Saída estruturada:** com `schema`, o caminho é o que o YAML do alias
  declara em `structured_output` (T-136): o padrão,
  `extra_body.response_format` estrito, é o modo medido pelo spike T-010
  (10/10 válidos contra 2/10 do modo JSON); `output_config` manda o schema
  estrito em `output_config.format`, como pede a API de provedores que a
  suportam nativamente — e nesse modo o cliente nunca manda `thinking:
  disabled`, parâmetro que essa API recusa (o raciocínio não desliga). A
  validação em 3 camadas continua obrigatória e é de outro ticket.
- **Fallback:** configurado no YAML (hoje: `planner` → `planner-fallback-glm54` → `planner-fallback`;
  o YAML da medida com o Claude não tem, de propósito). O registro aponta o
  modelo que atendeu de fato.
- **Parâmetro que o LiteLLM recusa:** antes de qualquer chamada à rede, o
  LiteLLM valida os parâmetros do alias contra o que a tabela de modelos dele
  prevê para o provedor e o modelo. Modelo que ainda não está na tabela — o
  GLM-5.4 em 26/11/2026 (T-194) — derrubava o alias com `UnsupportedParamsError`,
  e a primeira reserva do planner caía direto no Flash. A entrada do YAML
  declara então `allowed_openai_params: [thinking]`, e o parâmetro passa.
  `tests/llm/test_litellm_params.py` passa cada alias do YAML por essa validação,
  sem rede: modelo novo que a tabela ainda não conhece derruba o teste, que
  aponta o parâmetro. A validação roda contra a tabela que veio no LiteLLM do
  lock, nunca contra a que ele baixa da rede por padrão: o módulo de teste
  força `LITELLM_LOCAL_MODEL_COST_MAP=True` antes do primeiro `import` (a suíte
  não vai à rede nem na coleta) e põe essa tabela no lugar antes de cada
  chamada. A tabela da rede muda sem passar pelo lock; no dia em que ela
  reconhecer o modelo novo, o teste ficaria verde sem o conserto.
- **Limite de resposta e tempo:** `max_tokens` e `timeout` no YAML do alias
  chegam ao transporte via `extra_params` e vencem os padrões do cliente
  (`timeout_s=300`). O `planner` pede 64000 tokens e 900 s, e as reservas
  dele 32000 tokens e 600 s: o plano real (5 dias × 3 versões) passou de 16 mil tokens e o JSON
  voltava cortado (T-069). Quando isso acontece de novo, a resposta chega com
  `finish_reason="length"` (T-072) — o cliente expõe o campo e o planejador
  vira `schema.resposta_cortada`, em vez do enganoso `schema.json_invalido`.
  Resposta gravada antiga (sem o campo) fica `None`: nada muda para ela.
- **Custo:** opcional no YAML (`input_cost_per_token` /
  `output_cost_per_token`, USD por token); sem preço, `cost_usd` é `None`,
  porque o uso real é coberto pelo plano (P-05).

## Testes sem rede e sem custo

- `ReplayLlm` devolve respostas gravadas em `tests/fixtures/llm/<nome>.json`
  (mesma assinatura de `complete`):

  ```python
  from coach.llm import ReplayLlm

  replay = ReplayLlm("planner-1", "planner-2")  # um nome por chamada, em ordem
  resposta = replay.complete("planner", mensagens)
  ```

  Sem nomes, o próprio alias é o nome da fixture. A fixture sabe de qual
  alias é; pedir outro é erro. Toda a suíte de `tests/llm/` roda com o
  socket bloqueado (`conftest.py`).

- **Modo de gravação:** com `COACH_LLM_GRAVAR=1`, o `LlmClient` salva cada
  resposta bem-sucedida como `tests/fixtures/llm/<alias>.json`. A fixture
  carrega só `LlmResponse` (texto, tokens, latência, custo, modelo) — sem
  chave, sem cabeçalho de autenticação e sem dado pessoal. Fixture vira
  documento do repo e vai ao GitHub.

## Segurança e privacidade

- A chave nunca fica no git: o YAML referencia `os.environ/ANTHROPIC_API_KEY` e
  `os.environ/ZAI_API_KEY`, e o
  loader recusa `api_key` literal.
- A fixture gravada não carrega prompt nem `messages`, apenas a resposta —
  o que vai ao prompt é assunto do T-022, que segue a regra da spec: faixa
  etária, perfil de treino e agregados, nunca nome, e-mail ou id.
