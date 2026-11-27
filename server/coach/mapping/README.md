# `coach.mapping` — plano do mesociclo → rotina do wger

Função pura, sem rede: o `MesocyclePlan` validado entra e um `RoutineDraft` sai. Quem grava no
wger é o T-026, pelo gateway do T-025, depois do snapshot em `coach.routine_snapshot`.

```python
from coach.mapping.mapper import to_draft

draft = to_draft(plan, exercise_ids, date(2026, 11, 9), number=3, workouts_per_week=5)
```

- `exercise_ids`: UUID do catálogo → id local do exercício no wger, dos exercícios do plano **e das
  alternativas**. Um exercício ou uma alternativa sem id é erro (`ValueError` com a UUID).
- `start_date`: data de calendário (`date`, nunca `datetime`). Pode ser qualquer dia da semana.
- `number`: número do mesociclo, de 1 a 99. O nome fica `Mesociclo <n> · <dd/mm/aaaa>`, dentro
  dos 25 caracteres que o wger aceita.
- `catalog`: `Catalog` opcional. Dá o nome em PT-BR das alternativas e diz quem é alternado
  (`CatalogEntry.alternating`). Sem ele, os nomes vêm de `catalog/exercises.yaml` e **nenhum**
  exercício é alternado; exercício fora do catálogo passado também não é.
- `workouts_per_week`: os `treinos_por_semana` do perfil, opcional. Só estima a data de fim da
  rotina; sem ele, vale uma volta por semana. A aprovação (`coach plano aprovar`) passa o do perfil
  guardado com a versão do plano; o perfil que não diz os treinos por semana vale o padrão da spec,
  3, e só a versão sem perfil legível chega aqui sem eles.

## Como gravar o rascunho

Só criação: o rascunho não tem `id` nem decide nada sobre editar ou apagar. Crie de cima para
baixo e passe o id devolvido pelo pai a `payload`:

| Nó | POST em `/api/v2/…` | Corpo |
| --- | --- | --- |
| `RoutineDraft` | `routine/` | `draft.payload()` |
| `DayDraft` | `day/` | `day.payload(routine=<id>)` |
| `SlotDraft` | `slot/` | `slot.payload(day=<id>)` |
| `EntryDraft` | `slot-entry/` | `entry.payload(slot=<id>)` |
| `ConfigDraft` | `<config.kind.endpoint>/` | `config.payload(slot_entry=<id>)` |

Os corpos já usam os tipos que o wger 2.7 devolve (`tests/fixtures/wger/`): `sets` e `rest` são
inteiros; `repetitions` e `max-repetitions` são texto com 2 casas (`"8.00"`); `rir`, texto com 1
casa (`"2.0"`). `to_dict()` devolve a árvore inteira, sem os ids dos pais: é o formato do golden
(`tests/mapping/golden_3x.json`).

## O que o mapeamento decide

- **Sequência de treinos (spec rev. 45, T-171).** A rotina tem só os dias de treino, um por
  treino do plano, na ordem da sequência: o Treino A é o dia de `order` 1 e se chama «Treino A», o
  B é o de `order` 2, e assim por diante. Dia de descanso não entra: o próximo treino é o seguinte
  ao último feito, no dia em que a pessoa puder treinar, e depois do último vem o primeiro.
  `fit_in_week` e `need_logs_to_advance` ficam desligados.
- **Voltas e iterações.** Cada volta (uma passada pela sequência) é uma iteração: as de progressão
  e, por último, a de recalibração.
- **Descrição da rotina.** A descrição começa com a linha `Voltas: <n>` — as voltas do mesociclo
  (progressão + recalibração), para o app ler (SPEC-004, seção «Rotina»); o texto de apresentação
  segue na linha de baixo.
- **Datas.** A rotina começa em `start_date` e vai até
  `start_date + 7 × (semanas estimadas + 2) − 1`: as semanas estimadas são todos os treinos de
  todas as voltas no ritmo de `workouts_per_week`, arredondadas para cima, e as 2 semanas a mais
  são folga para a rotina seguir como a atual se a pessoa treinar menos. Exemplo: 6 voltas de 3
  treinos a 4 por semana são 18 treinos, 4,5 → 5 semanas, + 2 = 7 semanas. O wger aceita rotina
  de até 120 dias: quando a conta passa disso, o fim fica no 120º dia.
- **Slots.** Há um slot por exercício, ou um por superset, com as entradas na ordem do plano. Os
  slots seguem os blocos: preparo → força → unilateral e estabilidade → prevenção. O comentário do
  slot diz o bloco e, quando for o caso, a letra do superset (`Força · superset A`).
- **Entradas e lado (RF-06).** Uma entrada por exercício, com uma exceção: o unilateral **não
  alternado** dos blocos de força e de unilateral e estabilidade vira **duas entradas seguidas no
  mesmo slot**, primeiro a do `starting_side` e depois a do outro lado (num superset, as duas ficam
  juntas, na posição do exercício). Quem fica com uma entrada só:

  | Exercício | Entradas | Prefixo do comentário | `rest` |
  | --- | --- | --- | --- |
  | Bilateral | 1 | nenhum | o do plano |
  | Alternado do catálogo, em qualquer bloco | 1 | `Alternado, esquerda antes · ` ou `…, direita antes · ` | o do plano |
  | Unilateral nos blocos de força e de unilateral e estabilidade | 2 | `Esquerda · ` e `Direita · `, na ordem do `starting_side` | 0 na primeira, o do plano na segunda |
  | Unilateral no preparo e na prevenção | 1 | `Cada lado, esquerda antes · ` ou `…, direita antes · ` | o do plano |

  As duas entradas por lado têm as mesmas `sets`, `repetitions`, `max-repetitions` e `rir` em toda
  iteração (na recalibração, as duas levam a metade). Entre um lado e o outro não há descanso: é
  assim que o validador já conta a duração (uma pausa por série).
- **Configs.** `sets`, `repetitions` (piso da faixa), `max-repetitions` (teto), `rir` e `rest` vão
  em toda iteração, com `operation: r`, `step: na` e `repeat: false`. Na recalibração, a série é
  `ceil(séries / 2)`, no mínimo 1; o resto não muda. Na F1 não há config de `weight` (P-08).
- **Isometria.** Exercício em segundos vai com `type: iso` e `repetition_unit: 3` (Seconds).
- **Comentário da entrada, versão 3 (RF-03, RF-06, RF-17, RF-18; `docs/specs/SPEC-004-notas-do-plano.md`).**
  Até 100 caracteres (`ENTRY_COMMENT_MAX_LENGTH`), no formato
  `[ lado " · " ] versão [ " · " implemento ] [ " Alt.: " nome " (" id ")" [ " ou " nome " (" id ")" ] ] [ sep nota ]`:
  o prefixo de lado da tabela acima, a versão (`[curta]`, `[média]` ou `[completa]`), o implemento
  do exercício (`barra`, `1 halter`, `2 halteres` ou `kettlebell`, vindo do catálogo; exercício sem
  peso livre não traz), as alternativas pelo nome em PT-BR do catálogo com o id local no wger (para a
  troca com um toque) e a nota da IA, depois de ` · ` quando há alternativas ou implemento, ou de um
  espaço quando não há nenhum dos dois. As alternativas vêm depois do implemento com um espaço só
  (` Alt.:`), nunca ` · Alt.:`. Exemplo:
  `Esquerda · [completa] · 1 halter Alt.: Remada unilateral com um halter (305)`.
- **Limite de 100, por prioridade.** O lado, a versão e o implemento nunca são cortados; toda alternativa que fica
  traz o ` (id)` inteiro. A nota da IA cede primeiro: é cortada com `…` ou sai inteira. Depois, os
  nomes das alternativas encurtam com `…`, todos até o mesmo teto (o maior que cabe; o caractere que
  sobrar vai para o primeiro nome cortado), nunca abaixo de 12 caracteres contando o `…`. Se nem
  assim couber, a última alternativa sai. Nas duas entradas por lado, o corte é o mesmo: os
  comentários só diferem no prefixo.
- **Guardas do formato.** Nome de alternativa com ` ou ` ou ` · ` (também colados no começo ou no
  fim do nome) ou terminado em ` (dígitos)` é recusado com `ValueError`, que diz a alternativa e o
  exercício: o leitor não saberia separá-lo. Nota da IA que começa por `Alt.:` é gravada com
  `Obs.: ` na frente.
- **Leitor (`coach.mapping.notes`).** `parse_slot_comment(texto)` devolve o bloco e a letra do
  superset; `parse_entry_comment(texto)` devolve o lado (`esquerda`, `direita`, `cada_lado`,
  `alternado` ou nenhum), o lado que começa (só com `cada_lado` e `alternado`), a versão, as
  implemento (`barra`, `1 halter`, `2 halteres`, `kettlebell` ou nenhum; só logo depois da
  versão), as alternativas (nome e id, o id opcional) e a nota. Lê as versões 1 (sem lado e sem id),
  2 (sem implemento) e 3. Texto fora do formato não é erro: sem versão reconhecida, ou com prefixo de lado desconhecido, o texto
  inteiro é a nota.
- **Rotinas antigas.** A versão 3 vale para rotinas criadas a partir dela; a rotina anterior nunca é
  editada.
- **Guardas de limite.** Antes de devolver o rascunho, o `to_draft` confere cada texto e contagem
  contra as constantes do `draft.py` (`ROUTINE_NAME_MAX_LENGTH`, `ROUTINE_DESCRIPTION_MAX_LENGTH`,
  `ROUTINE_MAX_DAYS`, `DAY_NAME_MAX_LENGTH`, `SLOT_COMMENT_MAX_LENGTH`, `ENTRY_COMMENT_MAX_LENGTH`).
  Se algo passar do limite, levanta `ValueError` com o campo e o tamanho.
