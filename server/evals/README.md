# `evals/` — avaliação do planejador

Mede o que a spec § Testes pede para o planejador: **a taxa de planos válidos na
primeira tentativa**, com o validador em 3 camadas como oráculo (T-027). A
avaliação só mede; melhorar o prompt ou o planejador é outro ticket.

## Como rodar

```bash
COACH_TESTES_REDE=1 uv run python evals/planner_eval.py                 # 10 planejamentos
COACH_TESTES_REDE=1 uv run python evals/planner_eval.py --n 5           # rodada curta
COACH_TESTES_REDE=1 uv run python evals/planner_eval.py --sem-bloqueio  # sem região proibida
COACH_TESTES_REDE=1 uv run python evals/planner_eval.py --versao v5     # prompt v5 (T-073)
COACH_TESTES_REDE=1 uv run python evals/planner_eval.py --versao v5 --progresso-ficticio
COACH_TESTES_REDE=1 uv run python evals/planner_eval.py --minutos 60    # sessões de 60 min
```

**`--config ARQUIVO`** (T-136) troca o YAML de aliases da rodada — e com ele a
chave exigida pela guarda e o modo de saída estruturada:

```bash
# A rodada do YAML da medida (T-136): o planner no Claude Opus 5.5, SEM
# reserva — falha do provedor conta como falha. Exige a ANTHROPIC_API_KEY no
# ambiente ou no .env.
COACH_TESTES_REDE=1 uv run python evals/planner_eval.py --config config/litellm-claude.yaml --n 10 --versao v8 --sem-bloqueio
```

Sem `--config`, a rodada usa o `config/litellm.yaml` de produção — que desde o
T-188 planeja com o Claude Opus 5.5 (API da Anthropic, crédito) e cai no
GLM-5.4 e no GLM-5.3-Flash da Z.ai se o Claude falhar: **a rodada padrão passou
a gastar crédito real da Anthropic**, e a guarda exige a `ANTHROPIC_API_KEY`
junto com a `ZAI_API_KEY` (que as reservas pedem). Para medir sem reserva, use
o `--config` acima. Um `--config` que aponta para arquivo que não existe para o
eval na hora, com o caminho na mensagem e sem chamar a rede (T-184).

**`--versao`** escolhe a versão do prompt (padrão: a do planejador). **`--progresso-ficticio`**
leva ao prompt o progresso fictício de 3 semanas (um exercício estagnado, o agachamento livre
com barra, e a quarta sempre feita na versão curta), montado pelo mesmo `to_llm_text` do T-071;
só o `v5` o lê. O perfil fictício treina **5 dias por semana** (segunda a sexta), como o real: o
plano de 3 dias escondeu o corte de 16 mil tokens (T-069). Cada sessão tem **50 minutos por
padrão**, espelhando o perfil real (T-085): com 60 a medida ficava otimista — o plano cabia com
folga e `regra.duracao` não aparecia. **`--minutos N`** (inteiro positivo) troca os minutos por
sessão naquela rodada, e o relatório diz os minutos usados. No Windows, rode com
`PYTHONUTF8=1` para o resumo caber no terminal.

A rodada chama o **LLM real** do alias `planner` (`config/litellm.yaml`: desde
o T-188, o Claude Opus 5.5 pela API da Anthropic, com o GLM-5.4 e o
GLM-5.3-Flash da Z.ai de reserva) com o **catálogo real**
(`catalog/exercises.yaml`) e um
**perfil fictício**, o de `profile.example.yaml` de hoje, sem nome nem e-mail (o
LLM só vê faixa etária e perfil de treino): ombro com `bloqueia: true`, joelho com
`bloqueia: false`. A opção **`--sem-bloqueio`** roda o mesmo perfil com todas as
restrições em `bloqueia: false` — mede o planejador sem nenhuma região proibida
(T-053 compara as duas variantes). A rodada diz qual perfil rodou: a chave
`perfil` do JSON e a linha do perfil no resumo trazem «fictício» ou «fictício sem
bloqueio». Cada planejamento é independente e leva até 3 tentativas, como em
produção.

Exigências (sem elas o script explica qual falta e sai, sem chamar o LLM):

- `COACH_TESTES_REDE=1` — rede é sempre explícita nos testes deste repo;
- as chaves que o YAML indicado pede — desde o T-188, a `ANTHROPIC_API_KEY` e a
  `ZAI_API_KEY` no padrão (`config/litellm.yaml`: o Claude no planner e as
  reservas na Z.ai), e só a `ANTHROPIC_API_KEY` com
  `--config config/litellm-claude.yaml` — no ambiente ou no `.env` da raiz do
  repo (o script também as lê de lá).

## Quanto custa uma rodada

A conta conservadora da spec (§ Camada de IA › Provedor) é **~30 mil tokens de
entrada + 8 mil de saída por tentativa**. Uma rodada de 10 planejamentos:

| Cenário | Tentativas | Tokens (ordem de grandeza) |
| --- | --- | --- |
| Otimista (tudo válido na 1ª) | 10 | ~400 mil |
| Típico (média de ~1,5) | ~15 | ~600 mil |
| Pior caso (3 falhas em tudo) | 30 | ~1,2 milhão |

Desde o T-188, a rodada padrão (sem `--config`) gasta **crédito real** da
Anthropic: o YAML de produção traz o preço do Opus 5.5 (US$ 4/M de entrada,
US$ 20/M de saída, com o raciocínio contando como saída) e a medida do T-136
deu US$ 0,69 por plano aceito — a estimativa do arquiteto para as 10 medições é
de US$ 5 a 15. Só quando o Claude falha e a resposta vem da Z.ai é que o uso é
coberto pelo plano (P-05) e o custo fica só de referência. Para baratear uma
conferência rápida, use `--n 3`.

O resumo diz «custo real» e o custo médio por planejamento em qualquer rodada;
o detalhe por planejamento (modelo, tokens de entrada e de saída, custo) está
no `.json`.

## Como ler o resultado

Cada rodada grava dois arquivos com o mesmo carimbo de data/hora em
`evals/resultados/` (diretório de **processo**: fica no repo de trabalho e nunca
é publicado):

- `<data>.md` — o resumo;
- `<data>.json` — o detalhe: qual perfil rodou (`perfil`: «fictício» ou
  «fictício sem bloqueio»), os minutos por sessão usados (`minutos_por_sessao`,
  T-085), o YAML de aliases da rodada (`config`, caminho relativo à raiz do
  repo, T-184) e, por planejamento, as violações de cada tentativa
  (código, caminho, mensagem), tokens, latência, as UUIDs do exemplo copiadas e
  se terminou por falha do provedor (`ended_by_provider_error`).

O resumo traz, nesta ordem:

- **Válidos na 1ª tentativa** — a métrica da spec: quanto maior, menos confiança
  no retry e menos gasto;
- **Tentativas médias por planejamento** — perto de 1 é o ideal; 3 é o teto;
- **Desistência após 3 falhas** — o plano não saiu de jeito nenhum;
- **Parada por falha do provedor** — problema de rede/API, não do prompt
  (reenxergue a rodada se aparecer). A distinção vem da causa do encerramento —
  o registro da última chamada ao LLM — e não do número da tentativa: um
  provedor que cai na 3ª chamada conta aqui, não como desistência;
- **Violações mais frequentes (por código)** — onde o prompt `planner_v1` está
  fraco; os códigos vêm do validador (`schema.*`, `catalogo.*`, `regra.*`);
- **Válidos ao fim das 3 tentativas** e o **tempo médio** por planejamento (T-073): a taxa que
  decide a troca da versão padrão do prompt;
- **Tokens médios por planejamento** — o custo de cada planejamento real;
- **UUIDs do exemplo** — o prompt proíbe reutilizar as UUIDs fictícias do plano
  de exemplo; «Sim» indica que o modelo copiou (as respostas com cópia estão no
  JSON).

Leitura de exemplo: 70% na 1ª tentativa com média 1,4 e zero desistências diz
que o prompt v1 e o modelo dão conta; violações concentradas em um código só
apontam o próximo ajuste de prompt (ticket `planner_v2`, fora do escopo daqui).

## Contagens à mão (T-073)

O JSON guarda, por planejamento, a `rationale` e o bloco de força do plano aceito («Nome
(min–max)» por exercício e dia). Com eles se conta à mão: quantos planos têm exercício limitado
pela pegada (o agachamento taça) na faixa de 3–6 repetições (o resumo traz a contagem do taça), e
quantas `rationale` citam o exercício estagnado do progresso fictício.
