# `workout/` · pontos de encaixe do modo de treino (RF-03, RF-04, RF-07, RF-08, RF-17)

O modo de treino do wger (`lib/features/routines/widgets/gym_mode/` e `lib/features/routines/providers/`)
pergunta ao código próprio o que fazer em poucos pontos, marcados `// PERSONAL: (T-099)` e listados em
[`UPSTREAM_DIFF.md`](../../../UPSTREAM_DIFF.md). As funções da fase «Treino no app» (tela por exercício,
versão do dia, check-in, fechamento) entram como ganchos aqui, sem abrir pontos novos no código do wger.

**Sem nenhum gancho instalado, o app se comporta exatamente como o wger.** O app instala hoje seis, nesta
ordem: `VersionHooks` (versão do dia), `ExercisePageHooks` (tela por exercício), `RestHooks` (descanso),
`AlternativesHooks` (limpa as trocas por alternativa ao fim do treino), `CheckInHooks` (check-in pré-treino) e
`ClosingHooks` (fechamento com esforço e dores). A versão vem antes porque tira as séries que não entram antes
de a tela por exercício juntar as que ficaram. A ordem também é a das seções: na tela inicial, o seletor de
versão e depois o cartão do check-in; na tela da sessão, o fechamento acima do formulário do wger.

O timer de execução (botão de iniciar nas linhas em segundos) e a troca com um toque em «Explicações» não são
ganchos: moram nas peças da tela por exercício (`exercise_timer/`, `alternatives/`) e valem sempre que
`ExercisePageHooks` está instalado.

## Arquivos

- **`hooks/workout_hooks.dart`**: a classe abstrata `WorkoutHooks`. Todo membro tem um padrão que mantém o
  wger; o gancho sobrescreve só o que muda (`class MeuGancho extends WorkoutHooks`).
- **`hooks/composite_workout_hooks.dart`**: `CompositeWorkoutHooks`, que junta vários ganchos num só.
- **`hooks/page_arrangement.dart`**: as funções puras de arranjo das páginas (`onePagePerExercise`,
  `keepSlotPages`) e `countScreens`, que o `GymModeState.totalPages` usa.
- **`hooks/guarded_hooks.dart`**: as chamadas protegidas (`notifySessionSaved`, `notifyWorkoutStarted`,
  `notifyWorkoutCleared`) que o código do wger usa para os avisos: exceção do gancho vai ao log e o treino
  segue.
- **`installed_hooks.dart`**: `installedWorkoutHooks(ref)`, a função que devolve a lista dos ganchos que o app
  instala (os seis acima), e o `workoutHooksProvider`, que a chama com o seu
  `ref` e devolve o `CompositeWorkoutHooks` dessa lista. É o provider que o código do wger consulta e que os
  testes sobrepõem. É função, e não constante, porque `VersionHooks` e `RestHooks` leem providers pelo `Ref`. As rotinas
  fora do formato do plano também levam o cartão do check-in e o fechamento: eles não dependem do plano.

## Os membros de `WorkoutHooks`

| Membro | Quando é chamado | Padrão (sem gancho) |
| --- | --- | --- |
| `arrangePages(pages)` | no fim de `GymStateNotifier.calculatePages`, antes de gravar as páginas no estado; ou seja, ao abrir o treino e a cada recálculo (trocar ou acrescentar exercício, mudar as opções de páginas) | devolve a mesma lista |
| `exercisePage(context, controller, page)` | em `GymMode`, ao montar os filhos do `PageView`, uma vez para cada `PageEntry` do tipo `set` | `null`: as telas do wger, uma por `SlotPageEntry` |
| `replacesWorkoutNotification` | em `WorkoutNotificationController.update`, a cada mudança do estado do treino, da visibilidade e do ciclo de vida do app | `false`. Com `true`, o controlador do wger não mostra, não agenda e não cancela nada |
| `startPageSections(context)` | ao montar a `StartPage`; os widgets vão no topo da lista | lista vazia |
| `sessionPageSections(context)` | ao montar a `SessionPage`; os widgets vão acima do `SessionForm` | lista vazia |
| `onSessionSaved(ref)` | quando o `SessionForm` da `SessionPage` salva, antes de ir para a página seguinte (a página espera o `Future`) | não faz nada |
| `onWorkoutStarted(state)` | em `GymStateNotifier.startWorkout` (o botão de iniciar da página inicial), com o novo início do treino já no estado | não faz nada |
| `onWorkoutCleared()` | em `GymStateNotifier.clear`, com o estado já limpo (fim do treino ao chegar no resumo) | não faz nada |

Exceção em `onSessionSaved`, `onWorkoutStarted` ou `onWorkoutCleared` é registrada no log
(`Logger('WorkoutHooks')`) e o fluxo segue: a página avança, o treino começa, o estado limpa.

## Composição

`CompositeWorkoutHooks(hooks)` trata os ganchos na ordem de instalação:

- `arrangePages` encadeia: a saída de um é a entrada do seguinte;
- `exercisePage`: vale o primeiro que não devolver `null`;
- `replacesWorkoutNotification`: verdadeiro se algum for;
- `startPageSections` e `sessionPageSections` se concatenam;
- `onSessionSaved`, `onWorkoutStarted` e `onWorkoutCleared`: todos são chamados, na ordem; um que lança não
  impede os seguintes.

## Um índice, uma tela

O estado do treino (`GymModeState.pages`) é uma lista de `PageEntry`; cada exercício é uma `PageEntry` do tipo
`set` com uma `SlotPageEntry` por tela do wger: visão do exercício, uma por série (`log`) e os descansos
(`timer`). O `PageView` mostra um filho por índice de página (`pageIndex`).

- **Cada índice de página é uma tela.** `GymModeState.totalPages` conta índices distintos. Sem gancho cada
  `SlotPageEntry` tem o seu, e o número é o do wger.
- **Uma página do tipo `set` que `exercisePage` desenha é um filho só** do `PageView`, e por isso todas as
  `SlotPageEntry` dela têm de dividir **um** índice. As outras continuam com um filho por `SlotPageEntry`, e
  cada uma tem de ter o próprio índice. Quem arranja as páginas e quem as desenha combinam isso: com
  `onePagePerExercise` e um gancho que desenha todas as páginas de exercício, o número de filhos é igual a
  `totalPages`.
- **Os índices são consecutivos a partir de 0**, na ordem da lista (início, exercícios, sessão, resumo): o
  filho de índice _n_ do `PageView` é a tela de índice _n_. Uma página do tipo `set` sem `SlotPageEntry` não
  ocupa índice, e o gancho deve devolver `null` para ela.
- **A tela por exercício mantém as `SlotPageEntry` de registro.** O andamento (`progress`), o menu do treino
  e a retomada depois de fechar o app usam as chaves delas, que o arranjo não muda. `markSlotPageAsDone` com a
  chave de uma série funciona como no wger, `allLogsDone` da página fica verdadeiro quando todas foram
  marcadas, e a retomada volta no índice do exercício (`keyOfPage` e `pageIndexOf` usam a primeira série).

### Funções de arranjo

As duas devolvem cópias (não alteram o que recebem) e renumeram a lista toda; duas `SlotPageEntry` de uma
página que dividiam um índice continuam dividindo.

- `onePagePerExercise(pages)`: em cada página do tipo `set` ficam só as `SlotPageEntry` de registro, todas com
  o mesmo índice. Um dia com dois exercícios de três séries sai com os índices 0 (início), 1, 1, 1
  (exercício 1), 2, 2, 2 (exercício 2), 3 (sessão) e 4 (resumo).
- `keepSlotPages(pages, keep)`: tira as `SlotPageEntry` recusadas por `keep`; a página do tipo `set` que ficar
  sem nenhuma de registro sai inteira.

## Instalar um gancho

Acrescente uma instância à lista que `installedWorkoutHooks(ref)` devolve, em `installed_hooks.dart`. A ordem da
lista é a ordem de composição. O teste da ligação,
[`test/personal/workout/installed_hooks_test.dart`](../../../test/personal/workout/installed_hooks_test.dart),
monta a tela do modo de treino inteira com a lista de verdade, sem nenhum override de gancho, e confere a
ordem, as seções de cada tela e um treino curto do «Começar» ao resumo (check-in e fechamento salvos uma vez
cada, uma série em repetições e uma em segundos gravadas). O `WellnessRepository` e o `NoticeService` são
dublados, e o relógio é o do `fakeAsync`.

## Testes

Os testes ficam em [`test/personal/workout/hooks/`](../../../test/personal/workout/hooks/) e sobrepõem
`workoutHooksProvider` com um gancho de teste que grava as chamadas (`recording_hooks.dart`). O
`test/flutter_test_config.dart` põe `debugInstalledWorkoutHooks` como lista vazia antes de cada arquivo de
teste: a suíte do wger continua testando as telas dele, sem os ganchos do app. Só o teste da ligação
põe `debugInstalledWorkoutHooks` em `null`, para olhar a lista instalada de verdade.
