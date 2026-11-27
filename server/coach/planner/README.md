# `coach.planner` — planejar o mesociclo

A IA propõe, o código valida. `plan` monta o contexto mínimo, chama o alias `planner`, passa a
resposta pelo validador em 3 camadas e, se ela não passar, tenta de novo com os erros no prompt,
até 3 tentativas no total. Nunca devolve um plano que não passou no validador.

```python
from coach.planner.planner import plan

result = plan(profile, catalog, previous=plano_em_vigor)
if result.ok:
    ...  # result.plan é o plano novo, validado
else:
    print(result.warning)  # result.plan é o plano anterior, intacto (ou None)
```

## Contrato de `plan`

`plan(profile, catalog, previous=None, *, llm=None, progress=None, prompt_version=None) -> PlanResult`

- `profile`: o `AthleteProfile` carregado do `profile.yaml`.
- `catalog`: o `Catalog` inteiro. O planejador filtra o que o perfil consegue fazer.
- `previous`: o plano em vigor. É devolvido intacto quando o novo não sai.
- `progress`: o texto pronto do progresso no plano em vigor (T-071, `to_llm_text`). `None`
  vira «Sem histórico de treino neste plano.». Só o prompt com `$progresso` (do `v5` em diante; o `v8` é o padrão) o lê.
- `prompt_version`: a versão do prompt (padrão: `PROMPT_VERSION`, hoje `v8`; o `v7`, o `v6`, o
  `v5` e o `v4` seguem disponíveis). O `v7` (T-096) manda ler o feedback do aluno que o resumo do
  progresso traz desde o T-094: é o `v6` mais o item «Feedback do aluno» na seção «Seu progresso no
  plano em vigor». O `v8` (T-171) é o `v7` com o plano em sequência de treinos, sem dia da semana,
  e é o padrão desde a decisão do arquiteto de 23/11/2026: o plano novo tem de sair em sequência. A que foi usada é a que o
  `PlanResult.prompt_version` e a `plan_version` registram.
- `llm`: qualquer objeto com `complete(alias, messages, schema) -> LlmResponse`. O padrão é o
  `LlmClient` com `config/litellm.yaml`. Nos testes, o `ReplayLlm` com respostas gravadas.

O caminho:

1. **Perfil incompleto** (`missing_fields(profile)` não vazio): recusa **sem chamar o LLM**
   (RF-14). Devolve `ok=False`, `attempts=0`, os campos em `missing_fields` e um aviso. Não levanta
   exceção.
2. **Contexto.** `$perfil` é só `to_llm_context(profile)`: faixa etária e perfil de treino. Nunca
   vão nome, e-mail, idade exata, altura ou exclusões. Cada restrição leva região, nota e a flag
   `bloqueia` (T-050). `$catalogo` traz uma linha JSON enxuta por exercício de
   `catalog.available(...)`. O catálogo já sai filtrado, então o LLM não fica sabendo qual
   equipamento falta nem o que foi excluído; das restrições, só saem as regiões **bloqueantes**
   (`bloqueia: true`) — a que só avisa deixa os exercícios da região no prompt, para treinar com
   cuidado e prevenir.
   O `planner_v6` (o padrão do T-088 ao T-171; o T-073 o introduziu no `v5` e o T-083 o herdou) recebe
   `$conhecimento` (o `conhecimento_treino_v1` inteiro; o `planner_v8` recebe o
   `conhecimento_treino_v2`, pela tabela `KNOWLEDGE_VERSION_BY_PROMPT`),
   `$progresso` (o `progress`, ou a frase de sem histórico) e `$limite_rationale`
   (`RATIONALE_MAX_LENGTH`). `reads_progress(versão)` diz se o prompt lê o progresso.
3. **Chamada.** O prompt (`planner_v8` por padrão, ou o `planner_v7`/`planner_v6`/`planner_v5`) vai renderizado na mensagem `system`. A mensagem `user` é
   «Gere o MesocyclePlan completo.». A chamada vai ao alias `planner` com o schema estrito do
   `MesocyclePlan`.
4. **Validação** com `coach.validation.pipeline.validate_with_warnings` (abaixo). Só as
   `violations` reprovam: aviso (`aviso.*`, T-058) não entra no laço de nova tentativa e, numa
   tentativa reprovada, acompanha as violações em `$erros_anteriores`, para a IA entender a regra
   dispensada. O prompt é renderizado de novo com `$erros_anteriores` e o LLM tenta outra vez.
   `$erros_anteriores` leva as violações da tentativa imediatamente anterior, uma por linha, no
   formato `- caminho: mensagem [código]`.
   Exceção (T-072): resposta com `finish_reason="length"` nem entra no validador — virou
   `schema.resposta_cortada` (código e mensagem vivem em `schema_check`). O JSON veio aberto
   porque a resposta parou no limite de tokens, então o `$erros_anteriores` da tentativa seguinte
   pede o plano inteiro de forma mais enxuta (`notes` e `rationale` curtas), e não «confira
   vírgulas». Com qualquer outro `finish_reason` (ou `None`), o caminho é o de sempre.
5. **Desistência.** Depois de 3 tentativas inválidas: `ok=False`, o plano anterior, as violações
   de cada tentativa e um aviso em PT-BR. Quando as 3 foram cortadas no limite, o aviso diz que o
   plano não coube no limite de resposta do modelo, com os tokens de saída da última tentativa e
   onde o limite mora: o `max_tokens` do alias `planner` em `config/litellm.yaml`.
6. **Falha do provedor.** Se o `complete` levantar exceção depois de o `LlmClient` já ter tentado
   o fallback, o laço para na hora. O desfecho é o mesmo da desistência, e o registro dessa chamada
   sai com `ok=False`, o erro do transporte original e `model` = o modelo real da última tentativa
   (o do fallback, quando foi ele o último a falhar), que o `LlmClient` entrega na própria exceção
   (`LlmProviderError.model`). O aviso cita o tipo do erro original; exceção de outro cliente
   (que não carrega modelo) registra `model=None`.

## Nova tentativa: dois caminhos (T-083)

O caminho depende do template do prompt:

| Template | Versões | Nova tentativa |
| --- | --- | --- |
| **com** `$erros_anteriores` | `v1` a `v5` (o padrão até o T-088) | Refaz do zero: o `system` é renderizado de novo com as violações da tentativa anterior e o `user` é sempre «Gere o MesocyclePlan completo.». O plano recusado não volta. |
| **sem** `$erros_anteriores` | `v6` e as seguintes | Corrige: o `system` é **idêntico** em toda tentativa. |

No caminho que corrige (do `v6` em diante; o `v8` é o padrão desde o T-171):

- 1ª tentativa: `[system, user(USER_MESSAGE)]`.
- Depois de uma resposta que o validador leu como JSON e recusou: `[system, user(USER_MESSAGE),
  assistant(<texto exato da resposta recusada>), user(<CORRECTION_REQUEST + violações>)]`. A lista
  segue o formato de `errors_for_prompt` e leva **só o que reprova**: aviso (`aviso.*`) não entra.
  Só a **última** resposta recusada volta; a 3ª tentativa leva a resposta e os erros da 2ª.
- Depois de uma resposta **cortada** (`finish_reason == "length"`) ou que **não é JSON**
  (`schema.json_invalido`): o texto quebrado não volta. A tentativa seguinte é
  `[system, user]`, e o `user` é `USER_MESSAGE` seguido de `UNREADABLE_NOTE` («a resposta anterior
  não pôde ser lida») e da violação.

O `PlanResult` é o mesmo nos dois caminhos (`violations` por tentativa, avisos junto). O
`PROMPT_VERSION` é o `v8` desde o T-171 (o plano novo tem de sair em sequência); antes, o `v6`, do
T-088 (medida de 13/11/2026: 9 de 10 planos válidos com 50 minutos) ao T-171; o `v5` se escolhe com `plan(..., prompt_version="v5")` ou
`evals/planner_eval.py --versao v5`. A nova tentativa do `v6` leva o texto do plano (uns 13 mil
tokens) também na entrada.

## `PlanResult`

| Campo | O que traz |
| --- | --- |
| `plan` | O plano novo se `ok`; senão, `previous` intacto (ou `None`). |
| `ok` | O plano novo passou nas 3 camadas. |
| `attempts` | Chamadas ao LLM feitas: de 0 (perfil recusado) a 3. |
| `violations` | Uma lista de violações por tentativa, na ordem. A tentativa aceita traz `[]`. |
| `warnings` | Avisos (`aviso.*`) da tentativa aceita: a regra que foi dispensada (ex.: R2 sem nenhum dominante de joelho no catálogo disponível). Vazio quando não há aviso ou quando o plano não saiu (T-064). |
| `prompt_version` | Versão do prompt usada (`v8`, o padrão desde o T-171; o `v6` foi o padrão do T-088 ao T-171, o `v5` do T-073 ao T-088 e o `v4`, do T-065 ao T-073). |
| `alias` | Alias de tarefa chamado (`planner`). |
| `model` | Modelo real da última resposta recebida. Pode ser o do fallback. |
| `calls` | Um `LlmCallRecord` por chamada, na ordem, com tokens, custo, latência e texto. O de falha traz `ok=False`, o erro do transporte e o modelo real da última tentativa. |
| `warning` | Aviso em PT-BR quando `ok` é falso. |
| `missing_fields` | Campos do perfil que faltam. Vazio quando o perfil está completo. |

## Validador: `coach.validation.pipeline`

`validate(texto, ctx) -> MesocyclePlan | list[Violation]` roda as camadas em ordem:

1. **schema** (`schema_check.parse_plan`): JSON e `MesocyclePlan`. Se falhar, devolve só essas
   violações, e as outras camadas não rodam. A resposta cortada no limite de tokens
   (`finish_reason="length"`) é detectada antes, pelo planejador, como `schema.resposta_cortada`
   (`schema_check.truncated_violation`).
2. **catálogo** (`catalog_check.check`): o exercício existe, bate com o catálogo e cabe no
   equipamento, nas restrições e nas exclusões do perfil.
3. **regras do motor** (`balance.check`): equilíbrio, estrutura do mesociclo e ordem dos blocos.

As violações das camadas 2 e 3 saem juntas, numa lista só. Texto do LLM nunca faz o `validate`
levantar exceção: lixo vira violação da camada 1, pronta para a nova tentativa.
O planejador valida com `validate_with_warnings`, que devolve o outcome completo — plano,
`violations` (o que barra) e `warnings` (os `aviso.*`) separados: os avisos da tentativa aceita
vão ao `PlanResult.warnings` e, numa tentativa reprovada, acompanham as violações no prompt da
correção.
`ValidationContext` traz o catálogo e o que vem do perfil: minutos por sessão, equipamentos,
regiões restritas, exclusões e limites com as sobrescritas do perfil. Desde o T-171 o plano é uma
sequência de treinos, sem dia da semana, e o validador não confere mais os dias disponíveis: os
`treinos_por_semana` do perfil só estimam o calendário. `validation_context(profile,
catalog)` monta esse contexto a partir de um perfil completo.

## Para a composição (T-026)

- O `PlanResult` traz o que `plan_version` e `llm_call` pedem. Persista a partir dele.
- Os `LlmCallRecord` já saem do planejador, um por chamada. **Não pendure também o `recorder` no
  `LlmClient`** que vai para `plan`: cada chamada sairia registrada duas vezes.
- Só um `PlanResult` com `ok=True` vai ao mapeamento e ao wger.

## Progresso no `coach plano gerar` (T-073)

`generate_plan(..., wger=None, prompt_version=None)` monta o `progress` quando o prompt o lê:
com um plano aprovado em vigor, é o `active_progress_text` do T-071 (o leitor do wger padrão é o
`WgerClient` das variáveis `COACH_WGER_*`); sem plano aprovado, a frase de sem histórico, sem
abrir o wger. **Ler o progresso nunca impede gerar:** se a leitura falhar, a geração segue com
«Progresso indisponível nesta geração.» e um aviso no terminal (`stderr`).
