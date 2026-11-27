# `workout/sequence/` · treino em sequência (RF-02)

O plano não tem dia da semana: os treinos formam uma sequência (A, B, C, …) e o próximo é o seguinte ao último
feito, no dia em que a pessoa puder treinar (`docs/spec.md` › Estrutura do mesociclo, revisão 45). A **volta** é
uma passada pela sequência e é a iteração do wger. Esta pasta decide o próximo treino e a volta; o painel
inicial e a tela da rotina do wger só mostram e iniciam.

## A regra

- Os dias da sequência são os dias da rotina na ordem (`order`), sem os de descanso (`isRest`).
- Sem sessão na rotina, o próximo é o primeiro dia, na volta 1.
- Depois de uma sessão, o próximo é o dia seguinte na ordem; depois do último, o primeiro, na volta seguinte.
- A volta de uma sessão é 1 mais o número de vezes em que, antes dela, o dia feito veio antes do anterior na
  ordem ou foi o mesmo. Ela sai da ordem das sessões (por início), não da iteração gravada no registro: as
  sessões feitas pelo calendário contam do mesmo jeito.
- Sessão de dia fora da sequência (descanso, dia de outra rotina) não move a sequência.
- O plano tem as voltas que a primeira linha da descrição da rotina anuncia (`Voltas: 6`, SPEC-004 › Rotina, gravada
  pelo mapeador desde o T-181): as de progressão e a de recalibração juntas, mesmo que o `date-sequence-gym` traga
  iterações a mais (a folga do fim de calendário do wger vira iterações). A linha também casa com fim de linha do
  Windows (`Voltas: 6\r\n`); `Voltas: 0` vale como «sem a linha». Sem a linha — mesociclo anterior ao
  contrato — valem as iterações do `date-sequence-gym` que trazem **todos** os dias da sequência (uma última semana
  cortada pela data de fim não conta). Depois do último treino da última volta, o mesociclo terminou: nenhum treino
  é o próximo, e o próximo plano vem do Coach.

Tudo sai do banco local (sessões) e do plano no aparelho (`plan_cache/`), então funciona em modo avião (RF-01).

## Arquivos

- **`workout_sequence.dart`**: as funções puras. `sequenceDays(days)` (os dias na ordem, sem descanso),
  `nextWorkout(days:, sessions:)` (o `NextWorkout` com o dia e a volta), `turnIfStarted(dayId, days:, sessions:)`
  (a volta em que o dia cairia se começasse agora: adiante na ordem fica na volta, atrás ou o mesmo abre a
  seguinte), `turnsFromDescription(description)` (as voltas da linha `Voltas: N`, ou null sem a linha) e
  `turnCount(days:, dayDataGym:)` (quantas voltas o plano tem, contadas das iterações do wger).
- **`routine_sequence.dart`**: `RoutineSequence`, a sequência de uma `Routine` (dias, sessões e
  `dayDataGym`). `RoutineSequence.orNull(routine)` devolve null quando o plano não tem volta completa no
  aparelho, e as telas ficam com o comportamento do wger. Dá `next`, `isOver`, `iterationFor(dayId)` (a volta
  como iteração do modo de treino, ou null passada a última volta) e `dayDataOfTurn` (os dias da volta do
  próximo treino, para o painel).
- **`sequence_widgets.dart`**: `NextWorkoutBadge` («Próximo treino», no lugar do ícone de hoje) e
  `MesocycleOverNotice` (o aviso de mesociclo concluído).
- **`sequence_strings.dart`**: os textos, em português e inglês (convenção de `lib/personal/l10n/`).

## Onde o wger usa

Pontos `// PERSONAL: T-169`, listados em [`UPSTREAM_DIFF.md`](../../../../UPSTREAM_DIFF.md):

- **painel inicial** (`lib/core/widgets/dashboard/widgets/routines.dart`): lista os dias da volta do próximo
  treino, marca o próximo com «Próximo treino» e cada botão de iniciar manda `GymModeArguments` com a volta como
  iteração; os outros dias da volta continuam com o botão, e começar um deles faz a sequência seguir depois
  dele. Depois da última volta, o aviso de mesociclo concluído e nenhum botão de iniciar;
- **tela da rotina** (`lib/features/routines/widgets/day.dart`, `DayHeader`): a mesma marca e o mesmo início
  com a volta. A lista de dias dessa tela continua a do wger (a iteração da data de hoje).

O modo de treino recebe a volta como iteração e faz o resto sozinho: o alvo de cada série sai da configuração
dessa iteração no `dayDataGym` (a recalibração na última volta) e cada `WorkoutLog` leva a volta em
`iteration`, com `routine` e `slot_entry`.
