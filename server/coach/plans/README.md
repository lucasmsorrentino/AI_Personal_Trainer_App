# `coach.plans` — o caso de uso do plano: gerar, mostrar, aprovar e rejeitar

A CLI (`coach plano …`) só liga a linha de comando a estes casos de uso; a F4
reaproveita os mesmos para os cartões de aprovação do app. Nada aqui fala de
interface: entram perfil, catálogo, `PlanStore` e (na aprovação) o gateway do
wger; saem resultados e exceções com mensagem pronta em PT-BR.

```python
from datetime import date
from uuid import UUID

from coach.plans import (
    ApprovalFailed, PlanError, approve_plan, generate_plan, reject_plan, render_markdown,
)
from coach.plans.store import SqlPlanStore
from coach.wger import SqlSnapshotRepository, WgerClient

result = generate_plan(profile, catalog, store=store, yaml_text=yaml)   # → proposto|falhou
version = store.get_version(result.version_id)
if version.plan is not None:
    saida = show_version(version, catalog, store=store)                 # plano + «Avisos»
    with wger as client:
        approved = approve_plan(
            result.version_id, wger=client, store=store, catalog=catalog
        )                                                                 # → rotina no wger
```

## gerar

`generate_plan(profile, catalog, *, store, llm=None, yaml_text="", litellm_config=None)`
carrega o `LlmClient` padrão (`Settings().litellm_config`, `config/litellm.yaml`)
**antes** de gravar no banco — se a configuração estiver ausente ou
inválida, levanta `PlanError` sem deixar perfil órfão. Em seguida roda o
planejador (T-023) e grava, nesta ordem: o snapshot do perfil em
`athlete_profile` (o `AthleteProfile` já saneado — sem nome, e-mail ou id — e
do YAML só o `sha256`), a `plan_version` e um `llm_call` por chamada.

- Plano válido → versão `proposto`, com plano, justificativa, modelo, versão do
  prompt e tentativas.
- Plano válido **com avisos** (`aviso.*` do validador: conserto do T-082, folga
  de duração e joelho × quadril do T-084, padrão indisponível do T-058) → o
  resumo ganha, depois, a seção «Avisos», com uma linha por aviso na ordem em
  que o validador os devolveu (T-087). Sem avisos, o resumo é o de sempre.
- Plano recusado (3 camadas) ou perfil incompleto → versão `falhou`, sem plano,
  com o motivo em `reason` (o aviso do planejador com cada violação numerada
  pela tentativa).
- `llm_model` fica vazio quando nenhuma chamada respondeu (perfil incompleto ou
  provedor fora) — a coluna é `NOT NULL`.

## mostrar

`render_markdown(plan, catalog, *, limits=None)` é puro e determinístico (sem
datas, sem id): visão geral, justificativa, as semanas de progressão com cada
dia por bloco (exercício, séries, faixa, RIR e descanso) e a semana de
recalibração. Os nomes vêm do catálogo; a linguagem é a do glossário da spec
(P-10). O golden é `tests/plans/golden_show.md`. Exercício citado pelo plano
que não está mais no catálogo não derruba a leitura (T-090): a linha mostra a
UUID com a marca «(fora do catálogo)» no lugar do nome — na tabela e na
recalibração — e o resto do plano sai normal.

T-092 (RF-17, RF-18) acrescentou à saída:

- **coluna «Entra na»** em cada tabela de exercício, logo depois de
  «Descanso»: a versão do treino em que o exercício entra — «curta», «média»
  ou «completa»;
- **coluna «Se estiver ocupado»**, entre «Entra na» e «Observação»: os nomes
  das alternativas do catálogo separados por «; », na ordem do plano; sem
  alternativa, «—»; alternativa que saiu do catálogo sai como o exercício
  principal (UUID com «(fora do catálogo)») e o comando não falha;
- **linha das versões** logo depois do título de cada dia, antes do primeiro
  bloco: a duração estimada das três versões com uma casa decimal e vírgula
  («Versões: curta 22,6 min · média 33,2 min · completa 64,3 min»). A conta é a
  do validador (`coach.validation.duration.estimate`), nunca outra, e o
  arredondamento é **para cima** na primeira casa
  (`coach.validation.duration.format_minutes_up`), o mesmo do aviso de duração
  da sessão — a mesma sessão não mostra dois números (T-093);
- **legenda** na abertura das semanas de progressão, explicando as três
  versões e a coluna «Se estiver ocupado» em linguagem simples.

T-093: em toda linha de tabela, cada célula sai segura para o Markdown — uma
quebra de linha (`\n`, `\r\n`, `\r`) vira um espaço e `|` sai escapada como
`\|`. Vale para o nome do exercício, para cada alternativa e para a observação;
a lista da recalibração e a seção «Avisos» não são tabela e ficam como estão.

`limits` são os parâmetros da duração da linha das versões; chamado sem ele,
os padrões de `PlanLimits()`.

`show_version(version, catalog, *, store)` monta a saída de `coach plano
mostrar <id>`: o Markdown acima e, quando há algo a avisar, a seção
«Avisos» — a mesma do `gerar` — calculada **na hora** (T-087): o plano guardado
é validado de novo com o **perfil guardado daquela versão** (`athlete_profile`
ligado por `athlete_profile_id`, lido pelo `PlanStore.get_profile`) e o
catálogo carregado. A linha das versões usa os limites (`PlanLimits`) do mesmo
perfil guardado quando ele é legível e completo; sem ele, os padrões. Cada
linha traz a mensagem do aviso e o lugar em linguagem de
gente: o dia da semana em PT-BR e o nome do exercício quando o caminho
aponta um (`days[2].exercises[5]` vira «quarta, <nome do exercício>»); aviso do
plano inteiro (caminho vazio) sai só com a mensagem. Nada muda no banco.

- O plano guardado já saiu consertado do planejador, então o conserto não
  produz aviso novo aqui; os de folga (`aviso.duracao*`, `aviso.joelho_quadril`)
  e o de padrão indisponível aparecem de novo.
- A validação de agora **reprova** o plano guardado (catálogo ou regras mudaram
  desde a geração): o plano é mostrado inteiro e a seção traz a linha dizendo
  que ele não passaria no validador de hoje, seguida das violações. O comando
  não falha por isso.
- Versão sem perfil guardado legível: mostra o plano e uma linha dizendo que os
  avisos não puderam ser calculados. O comando não falha por isso.
- Sem avisos: a saída é só o plano — o golden do T-026 continua o mesmo.

## aprovar

`approve_plan(version_id, *, wger, store, catalog, start=None, today=None)` roda inteiro
dentro de `store.lock()` (no Postgres, `pg_try_advisory_lock` com chave fixa do
Coach; nos testes, lock em memória), nesta ordem:

1. **exclusão mútua e só `proposto`** — quem não pega o lock, ou encontra
   qualquer outro status (incluído aprovar de novo), recebe `PlanError` antes de
   qualquer escrita;
2. **UUID → id local** de cada exercício e de cada alternativa pelo catálogo do
   wger; falta um, `PlanError` antes de escrever. Exercício:
   «exercício sem id local no catálogo deste wger: UUIDS. Confira o catálogo do
   wger antes de aprovar.»; alternativa, a mesma frase começando por
   «alternativa sem id local no catálogo deste wger: …». As UUIDs vêm em ordem
   crescente, separadas por vírgula e espaço;
3. **período da rotina vigente no wger** (T-190; `docs/spec.md` › «Modelo de
   dados», rev. 50): consulta `wger.list_routines()` (ignorando templates e
   rascunhos `[rascunho]`/`[descartado]`) além da versão ativa do Coach. Com o
   plano em sequência de treinos, o fim da rotina é só estimativa, e o mesociclo
   novo começa quando o dono aprovar. Se `start` cai dentro da rotina vigente
   (até o último dia dela, inclusive) — mesmo que ela seja anterior à adoção do
   Coach e não tenha `plan_version` —, o fim dela é **antecipado para a véspera
   de `start`** no passo 6. Com o `start` padrão (amanhã), a vigente passa a
   terminar hoje. Exemplo: rotina de 16/11 a 27/12 e início em 26/11 → fim em
   25/11. Se `start` cai no dia em que a vigente começa, ou antes, a rotina
   anterior ficaria sem nenhum dia: `PlanError` «O início dd/mm/aaaa cairia antes
   da rotina vigente começar (…): «NOME» começa em dd/mm/aaaa. Comece o mesociclo
   novo a partir de dd/mm/aaaa (…).». Da rotina anterior só o fim muda: nome,
   início, dias, slots, entradas, sessões e registros ficam como estão, e nada é
   apagado;
4. **rascunho do mapeamento** (`to_draft`, T-024), montado com o `catalog`
   recebido: é ele que diz ao mapeador quais exercícios são alternados (uma
   entrada com «Alternado, esquerda antes · » ou «Alternado, direita antes · »,
   em vez de duas). O parâmetro é obrigatório e só por nome, sem valor padrão:
   esquecê-lo é erro de tipo. Se o mapeador recusa o rascunho (`ValueError`, por
   exemplo uma alternativa com « ou » no nome), vira `PlanError` com
   «não consegui montar a rotina: MENSAGEM DO MAPEADOR», ainda antes de escrever;
5. **snapshot** (`begin_write`) da rotina anterior vigente (com ou sem vínculo
   no Coach), ou registro vazio quando não há rotina anterior;
6. **antecipação do fim**, se o passo 3 pediu: dentro da mesma sessão de
   escrita, `WriteSession.end_routine_early` manda o `PATCH` só com `end` (por
   exemplo `{"end": "2026-11-25"}`) para a rotina vigente, que está no snapshot
   do passo 5;
7. **rascunho (T-024) criado inteiro** pelo gateway (T-025), com a rotina
   nomeada `[rascunho] Mesociclo <n>`; o número é a contagem de versões que já
   têm rotina + 1;
8. **só no fim**: `PATCH` põe o nome final (`Mesociclo <n> · dd/mm/aaaa`), a
   versão vira `ativo` com o id da rotina e a anterior do Coach (se houver) vira
   `encerrado` (uma transação).

Falha no meio (passos 6–8): se `store.activate` falhar depois do `PATCH` final,
a sessão ainda aberta repõe `[rascunho] Mesociclo <n>` na rotina criada; a
sessão fecha, a versão vira `falhou` com o motivo e `ApprovalFailed` explica que
a rotina ficou com `[rascunho]` no nome (ou avisa o nome final real se a
reversão no wger também tiver falhado) — nada é apagado, nunca. Falha no
passo 6, antes do `POST` da rotina nova, não anuncia rascunho: o relato diz que
nenhuma rotina nova foi criada. Se o fim da rotina anterior já tinha sido
antecipado, o relato acrescenta «O fim da rotina anterior «NOME» já tinha sido
antecipado para dd/mm/aaaa; para desfazer, volte o fim dela para dd/mm/aaaa na
tela do wger (…).»: a sessão só antecipa, nunca adia, então voltar é à mão. A
data para onde voltar é o fim gravado no snapshot do passo 5
(`WriteSession.snapshot_period`), não o da listagem do passo 3. Quando o `PATCH`
da antecipação falha sem resposta conclusiva, o aprovar não o repete: lê a
rotina (`get_routine`) e relata a antecipação se o fim lido é o novo; se a
leitura também falha, o relato diz «Não deu para confirmar…», com o fim a
conferir na tela do wger e o fim do snapshot para onde voltar. Se o banco
também falha ao gravar `falhou`, o `ApprovalFailed` sai do mesmo jeito, com o
relato da rotina nova e da antecipação: no lugar de «A versão … foi marcada como
«falhou»» ele diz «Também não consegui marcar a versão … como «falhou» no banco
(…): o estado dela ficou sem confirmação». `start` padrão é
amanhã em `America/Sao_Paulo` (`today` é injetável para os testes).

Os passos 1 a 4 não escrevem nada: nenhuma requisição de escrita chega ao wger,
nenhum snapshot é aberto e a versão continua `proposto`.

O comando `coach plano aprovar <id> [--inicio AAAA-MM-DD] [--catalogo CAMINHO]`
carrega o catálogo como o `coach plano mostrar` (a opção ou o caminho padrão das
configurações) e o passa a `approve_plan`. Catálogo que não carrega termina com
«não consegui carregar o catálogo: MOTIVO», sem ler nem escrever no wger. As
recusas do `PlanError` saem como frase, sem rastro de pilha, com código de saída
de falha. Quando a aprovação antecipou o fim da rotina anterior, a saída começa
por «A rotina «NOME» passou a terminar em dd/mm/aaaa.», antes da linha
«Mesociclo N aprovado…» (o `ApproveResult.ended_early` traz a rotina, o fim novo
e o de antes).

## rejeitar

`reject_plan(version_id, reason, *, store)`: compartilha `store.lock()` com a
aprovação; só aceita `proposto` e grava o motivo em `reason`. O motivo documenta
a decisão para o replanejamento da F4.

## Erros

| Exceção | Quando |
| --- | --- |
| `PlanError` | Recusa antes de qualquer escrita: lock ocupado, config do LiteLLM ausente/inválida, status errado, exercício ou alternativa sem id local, rascunho recusado pelo mapeador, início no dia em que a rotina vigente começa ou antes, versão inexistente, motivo vazio |
| `ApprovalFailed` | Falha no meio da gravação ou ativação; a versão já está `falhou` (ou a mensagem avisa que o banco não confirmou) e a rotina criada ficou no wger |
| `VersionNotFound` | A versão pedida não existe (o caso de uso vira `PlanError` com mensagem amiga) |

## Persistência (`PlanStore`)

Protocolo em `store.py`; o falso dos testes mora no `tests/plans/conftest.py`.
O `SqlPlanStore` serializa aprovar/rejeitar com `pg_try_advisory_lock` (solto no
`finally`). O lock é da conexão: se o `pg_advisory_unlock` ou o commit falham, a
conexão é invalidada e não volta ao pool ainda com o lock (o Postgres o solta quando
ela fecha). Erro de limpeza (liberação, invalidação, fechamento) nunca toma o lugar do
erro que sobe de dentro, para o `ApprovalFailed` com o relato e o caminho de volta
chegar ao CLI; sem erro de dentro, a falha da liberação sobe. O store abre uma
transação por operação, exceto `activate`, que exige
`status = 'proposto'`, muda a versão nova e encerra a anterior na mesma. Nenhum
método apaga linha: status muda por `UPDATE`, histórico é só acrescentar.
`get_profile(profile_id)` é a leitura do snapshot de perfil guardado
(`athlete_profile.data`), que o `mostrar` usa para revalidar o plano da versão
com o perfil daquela geração (T-087); `PlanVersionInfo.athlete_profile_id` faz
a ponte versão → perfil.
