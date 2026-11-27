# `workout/alternatives/` · troca de exercício em «Explicações» (RF-18)

A folha «Explicações» da tela do exercício ([`intro/`](../intro/)) entrega dois toques a funções
declaradas em [`alternative_action.dart`](../intro/alternative_action.dart). Este módulo as escreve:

- **a etiqueta de uma alternativa** (`pickAlternative`): troca o exercício da tela pelo da alternativa,
  que é buscado pelo id no banco local (`exercisesProvider`);
- **«Fiz outro exercício»** (`pickOtherExercise`): abre a busca do wger em tela cheia
  (`OtherExercisePage`), pergunta se o exercício escolhido é feito do mesmo jeito que o do plano e troca
  por ele. O dia em que a pessoa fez uma máquina que não está entre as alternativas.

As duas fazem a mesma troca do menu do modo de treino: `GymStateNotifier.replaceExercises`, com o
exercício da linha como original e o escolhido como novo. **A troca vale só para aquele treino e não muda
a rotina no servidor.** O menu continua como está.

## Arquivos

- **`alternative_swap.dart`**: `pickAlternative`, `pickOtherExercise`, `undoSwap`,
  `swappedExercisesProvider`, `rowSwapsProvider` (`RowSwap`) e `AlternativesHooks`.
- **`other_exercise_page.dart`**: `OtherExercisePage`, a página da busca livre: título «Qual exercício você
  fez?», a linha «No lugar de: NOME», o campo de busca do wger (`ExerciseAutocompleter`, sem mudança) e o
  texto «A troca vale só para este treino. O plano não muda.». Escolher um exercício troca o corpo da
  página pela pergunta (ver abaixo); a resposta fecha a página devolvendo `OtherExerciseChoice` (o
  exercício e a resposta). O «X» fecha sem devolver nada, antes ou depois da escolha.
- **`alternatives_strings.dart`**: os textos em português e inglês, pela convenção de
  [`lib/personal/l10n/`](../../l10n/).

## «Do mesmo jeito» (RF-18, T-142)

A troca conserva o comentário, a unidade, os alvos e os lados da entrada, que são os do exercício do
plano. O app não sabe sozinho como um exercício é feito, então «do mesmo jeito» vem de duas fontes:

- **Alternativa do plano** («Máquina ocupada? Troque por:»): o Coach só oferece alternativa feita do
  mesmo jeito (mesmo padrão, mesma unidade e mesma lateralidade). A troca é de um toque e conta como
  feita do mesmo jeito.
- **Busca livre**: depois da escolha, antes de voltar ao treino, a página pergunta «NOVO é feito do mesmo
  jeito que ORIGINAL?» (EN: «Is NEW done the same way as ORIGINAL?»), com a instrução do plano por
  extenso logo abaixo e dois botões, «Sim, do mesmo jeito» e «Não, é diferente» (EN: «Yes, the same
  way», «No, it is different»). ORIGINAL é o exercício **do plano**, mesmo quando a tela já mostra outro
  depois de uma troca. Escolher o próprio exercício da tela ou o do plano não pergunta nada.

O estado fica em `rowSwapsProvider`, um mapa da **chave da linha** (`log:ENTRADA:N`, que a troca não
muda) para `RowSwap`: o exercício do plano e a resposta (`sameWay`). Uma linha que volta ao exercício do
plano sai do mapa. Quem lê:

| Peça | `sameWay: true` | `sameWay: false` («Não, é diferente») |
|---|---|---|
| instrução (`exercise_page/parts/exercise_intro.dart`) | a do plano | «O plano não tem alvo para NOVO. Faça do jeito dele e, em cada série, escreva o que você fez antes de marcar.» |
| explicações (`intro/exercise_details_sheet.dart`) | nota e alternativas sob «Do plano, para ORIGINAL» | idem |
| timer (`exercise_timer/exercise_timer_cell.dart`) | o ▶ continua | sem ▶: a contagem do plano não vale para o exercício novo, e uma já em curso para na troca, sem gravar; marcar à mão continua valendo |

As linhas continuam com os valores do plano, que a pessoa corrige. Trocar de novo segue o caminho da
troca nova: pela alternativa do plano volta a instrução do plano; pela busca, a pergunta aparece de novo.

## O que acontece na troca

1. As linhas ainda não marcadas do exercício passam a ser do novo; a tela mostra o nome dele. As séries já
   registradas continuam gravadas com o exercício antigo.
2. Aparece, por 6 segundos, «Trocado por NOME.» com o botão «Desfazer» (`SnackBar` com `SnackBarAction`;
   o `showSnackbar` do app não aceita botão).
3. O exercício original fica em `swappedExercisesProvider`, um mapa do **id do exercício novo** para o
   **exercício original**. «Desfazer» chama `undoSwap(container, exerciseId)`: troca de volta e tira a
   entrada do mapa. Trocar um exercício que já veio de uma troca guarda o primeiro original: de A para B e
   de B para C, o mapa fica com C → A. «Desfazer» também devolve as linhas a como estavam antes da troca
   em `rowSwapsProvider`: de volta ao exercício do plano, saem do mapa (instrução do plano, explicações
   sem o título e o timer de volta).

O mapa é por exercício e não por entrada porque `replaceExercises` troca pelo id em todos os dias da
rotina em memória.

### Sem «Desfazer» quando ele erraria

Se o exercício novo **já estava em outra página do treino** antes da troca, desfazer trocaria as duas
páginas de volta. Nesse caso a troca acontece, o aviso sai sem o botão e nada é guardado no mapa.
O mapa também esquece qualquer associação antiga do exercício novo: duas origens que chegam ao mesmo
exercício não deixam nada para desfazer, e a troca seguinte desfaz para o exercício que as páginas tinham.

### Quando não troca

Sem exceção, com um aviso curto (`showSnackbar`):

| Caso | Aviso |
|---|---|
| o exercício alternativo não está no banco local | «Exercício alternativo não encontrado neste aparelho.» |
| todas as séries do exercício já foram registradas (nos dois caminhos; na busca livre a página nem abre) | «As séries deste exercício já foram registradas.» |
| na busca livre, a pessoa escolheu o próprio exercício da tela | nada: a página fecha e nada muda |

## Contexto e `ref`

As duas funções não recebem `ref`: leem o container com `ProviderScope.containerOf(context)`. Tudo o que
precisam do `context` (container, `ScaffoldMessenger`, navegador, textos, idioma) é lido **no começo da
função, antes de qualquer `await`**, e o `context` não é usado depois: a troca refaz as páginas do treino
e o contexto recebido pode já não existir.

## O fim do treino

`AlternativesHooks` estende `WorkoutHooks` e esvazia os dois mapas em `onWorkoutCleared`. Como o gancho não
recebe `ref`, ele guarda o container da última tela do treino que o consultou
(`startPageSections` e `sessionPageSections`, as duas devolvem lista vazia), como faz o `ClosingHooks`.

## Instalar

Instalado: `AlternativesHooks()` está em `installedWorkoutHooks`
([`../installed_hooks.dart`](../installed_hooks.dart)); a ordem dos ganchos está
no [README central do modo de treino](../README.md). As duas ações já estão
ligadas à folha de explicações; o gancho é quem esvazia os dois mapas no fim do
treino.

## Testes

Em [`test/personal/workout/alternatives/`](../../../../test/personal/workout/alternatives/): a tela inteira
do modo de treino, com `workoutHooksProvider` sobreposto por `ExercisePageHooks` e `AlternativesHooks`, o
`GymStateNotifier` de verdade, o repositório de exercícios dublado e a busca do wger dublada (o teste
escolhe um resultado dela). Em `alternative_swap_test.dart`, o grupo «after a swap» (T-142) cobre o que a
tela mostra depois da troca: a instrução de um exercício «Cada lado» e de um em segundos, a pergunta, as
duas respostas, o timer (também com uma contagem já em curso na troca «diferente»), as explicações e o
«Desfazer» (as unidades em segundos com o id real do servidor, 3, como nos testes do timer). Não cobrem a aparência no aparelho, a busca do wger por dentro nem a regra do Coach sobre as
alternativas.
