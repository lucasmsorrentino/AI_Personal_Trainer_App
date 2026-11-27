# `workout/intro/` · instrução do exercício por extenso e explicações (RF-03, RF-06, RF-18)

A tela do exercício (`exercise_page/`) mostra, acima das linhas das séries, o bloco da sessão, a
instrução do exercício escrita por extenso e o botão «Explicações». Este módulo escreve a instrução
a partir dos números do plano e monta as explicações a partir dos comentários lidos por
[`plan_notes/`](../../plan_notes/).

A regra vem do dono (17/11/2026): a instrução é uma frase inteira, sem abreviação e sem rótulo solto
(«por lado», «alternado», «unilateral»). Ela diz quantas séries, quantas repetições (ou segundos) com
cada lado em cada série, o total da série quando há dois lados, a ordem dos lados e o descanso. As
frases das tabelas do T-109 foram lidas e aceitas pelo dono; **não as reescreva** — quem manda nelas
é o arquiteto, com o dono.

## Arquivos

- **`instruction.dart`**: `instructionFor(rows, portuguese:, withRest:, swapped:)`, função pura. Recebe as
  linhas de **um** exercício na ordem da tela e devolve a frase em duas partes: a contagem e o
  descanso. Linhas sem alvo planejado (exercício acrescentado no treino) devolvem vazio. Com
  implemento (RF-03), a contagem leva depois dela uma frase com o que o exercício usa: «Faça com dois
  halteres.», «Faça com um halter.», «Faça com a barra.», «Faça com kettlebell.» (em inglês, «Use two
  dumbbells.»…); um halter vindo só do equipamento do wger é «Faça com halteres.». `swapped` diz que a
  linha foi trocada por outro exercício: a nota é ignorada e vale o equipamento do exercício novo.
  `supersetInstructionFor(rows, portuguese:)` é a instrução de um exercício dentro de um superset:
  a contagem e a frase entre os lados, quando o exercício tem dois lados seus, sem o descanso entre
  as séries. `restBetweenSetsFor(rows, portuguese:)` é só a frase do descanso entre as séries, nas
  três formas do T-109. `supersetSentenceFor(rows, portuguese:)` é a frase inteira da tela de
  superset: a frase fixa e o descanso entre as séries do **último** exercício depois dela (T-143);
  com descanso zero entre as séries, a oração «O descanso vem depois do segundo.» fica de fora —
  ela contradiria o zero (revisão do T-143, T-144). A contagem diz «segundos» pela mesma regra do
  timer (`isSecondsRow`, em [`../repetition_units.dart`](../repetition_units.dart)): o id 3, mesmo
  sem o objeto da unidade carregado (T-144).
- **`intro_strings.dart`**: as frases em português e inglês, pela convenção de
  [`lib/personal/l10n/`](../../l10n/). `IntroStrings.of(context)` para a tela;
  `IntroStrings.byLanguage` para a função pura.
- **`alternative_action.dart`**: os tipos e as constantes das duas ações de troca —
  `alternativeAction` e `otherExerciseAction`, ligadas a `pickAlternative` e `pickOtherExercise` de
  [`alternatives/`](../alternatives/).
- **`exercise_details_sheet.dart`**: `ExerciseDetailsSheet` e `showExerciseDetailsSheet`, a folha de
  explicações: nota da IA, alternativas para máquina ocupada, botão «Fiz outro exercício», versão de
  entrada e a descrição do wger (`ExerciseDetail`), um bloco por exercício da tela. Depois de uma
  troca, recebe o estado das linhas (`swaps`, ver abaixo).
- `exercise_page/parts/exercise_intro.dart` (fora daqui, no lugar da tela) monta a peça de cima:
  bloco e letra do superset, instrução e botão.

## Como a frase é montada

- **Contagem**, pelo lado das linhas (`row.side`) e pelo lado que começa (`first`, do comentário da
  entrada): sem lado; um lado de cada vez (a primeira linha da tela vem primeiro); os dois lados na
  mesma linha («Cada lado», com o total da série: piso com piso, teto com teto); alternado (com a
  ordem dos lados); só um lado na rotina; alvo sem faixa; uma série só; alvos diferentes entre as
  séries. Faixa sempre com «a» (`8 a 10`), nunca com traço. Alternado em segundos lê como «os dois
  lados na mesma linha». Um conjunto de lados que as tabelas não descrevem cai no caso «sem lado».
- **Descanso**, do `restTime` das linhas que fecham cada série — no caso «um lado de cada vez», as do
  lado que vem depois: «Entre um lado e o outro não há descanso» quando a frase descreve os dois lados
  (um lado de cada vez, os dois na mesma linha ou alternado, em repetições ou em segundos); nada mais com uma
  série só; descanso igual em todas («Entre as séries, descanse N segundos»); zero ou ausente em
  todas («Entre as séries não há descanso») — o ausente conta como zero e o zero entra na comparação,
  então zero ou ausência misturados com descanso positivo são descansos diferentes; diferentes entre
  as séries (a barra de descanso mostra cada um). Segundos nunca viram minutos.
- **Superset** (RF-03, T-143): os dois exercícios ficam numa tela só. A frase do superset ganha,
  depois dela, a frase do descanso entre as séries lida do **último** exercício — é ele quem fecha
  cada série —, nas mesmas três formas do T-109 (descanso igual, zero, um por série na barra); no
  zero, a oração «O descanso vem depois do segundo.» sai da frase fixa, que ela contradiria
  (revisão do T-143). Na instrução de cada exercício o descanso entre as séries não entra; a frase
  «Entre um lado e o outro não há descanso» entra, quando o exercício tem dois lados seus (um lado de
  cada vez, os dois na mesma linha ou alternado).
- **Comentário fora do formato** (sem versão reconhecida): a instrução sai pelo caso «sem lado» e a
  folha mostra o comentário inteiro, como veio.

## A folha e as ações

- O toque numa alternativa ou em «Fiz outro exercício» **fecha a folha primeiro** e só depois chama a
  ação, com o `BuildContext` da tela que abriu a folha — a ação abre outra tela, e o contexto da
  folha deixa de valer no fechamento dela.
- As ações entram por parâmetro (`onAlternative`, `onOtherExercise`); `ExerciseIntro` passa as
  constantes `alternativeAction` e `otherExerciseAction`: sem ação não há botão, e a
  etiqueta de alternativa só responde com ação **e** id do exercício no comentário.

## Depois da troca de exercício (RF-18, T-142)

A troca (de [`alternatives/`](../alternatives/)) conserva o comentário, a unidade e os alvos da
entrada: eles continuam sendo os do exercício **do plano**. O estado de cada linha fica em
`rowSwapsProvider` (`RowSwap`: o exercício do plano e se o novo é feito do mesmo jeito), e as duas
peças daqui o leem:

- **A instrução.** Troca feita do mesmo jeito (alternativa do plano, ou «Sim, do mesmo jeito» na busca):
  a instrução continua a do plano, com o nome novo no título da tela. Troca feita de outro jeito
  («Não, é diferente»): no lugar da instrução, `noPlanTarget` — «O plano não tem alvo para NOVO. Faça
  do jeito dele e, em cada série, escreva o que você fez antes de marcar.» No superset, a frase entra
  na linha daquele exercício.
- **As explicações.** A descrição é a do exercício da tela (o novo). A nota da IA e as alternativas,
  escritas para o exercício do plano, ficam sob o título `fromPlanFor` — «Do plano, para ORIGINAL»
  (EN: «From the plan, for ORIGINAL») —, que só aparece depois de uma troca e quando há nota ou
  alternativa.

«Desfazer» tira a linha do mapa: a instrução do plano e as explicações sem título voltam.

## Fora do escopo

Trocar o exercício de verdade e abrir a busca (é de `alternatives/`), o posicionamento na tela do
treino, as linhas das séries, a barra do descanso e o timer. O lado só existe nas rotinas gravadas no
formato novo das notas do plano; na rotina em uso até 27/12/2026 vale o caso «sem lado».

## Testes

`test/personal/workout/intro/` cobre as treze linhas da tabela da contagem e as cinco do descanso,
as seis frases de prova e as duas em inglês (literais copiados à mão), o superset: a frase com o
descanso entre séries do último exercício nas três formas (no zero, sem a oração «depois do
segundo», nas duas línguas), a frase entre os lados de volta ao
exercício «Cada lado», e a tela (a do superset também em inglês): bloco e letra, frase nunca cortada, nenhum texto cru, a folha e os
dois toques. A leitura às cegas das frases é feita pelo revisor, uma vez, na revisão de cada ticket
que cria frases (T-109, T-143, T-142). As frases depois da troca têm o teste de texto em PT e EN em
`intro_strings_test.dart`; a tela depois da troca é testada em `test/personal/workout/alternatives/`.

```sh
flutter test --timeout 120s test/personal/workout/intro
```
