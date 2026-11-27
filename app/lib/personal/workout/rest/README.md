# `rest/` · o descanso da tela do exercício (RF-04)

O descanso que o dono decidiu em 17/11/2026: uma «barra de carregamento» ao lado
das séries, acionada ao clicar no checkbox, com aviso discreto no fim — «nada que
tire o som do áudio do fone» — e sem botões de adiar («coisa inútil»).

## A regra: `rest_plan.dart`

`restAfter({page, row, state})` diz quanto descansar depois de marcar a série
[pura, testada direto]:

1. a série deixa a tela toda marcada e é o último exercício do dia: `null` (o
   treino acabou);
2. a série deixa a tela toda marcada e o bloco é força, unilateral e
   estabilidade ou prevenção: `transitionRest` (60 s);
3. descanso do plano ausente ou zero: `null`;
4. qualquer outro caso: o `rest` do plano (`config.restTime`).

O bloco vem do comentário do slot, lido com `parseSlotComment`
(`lib/personal/plan_notes/`). Preparo e bloco desconhecido (rotina feita à mão)
nunca ganham transição: caem nas regras 3 e 4. Entre o lado esquerdo e o direito
de um unilateral não há descanso: o plano grava zero na série do primeiro lado e
a regra 3 cuida. Quem decide é `restDecisionAfter`, a decisão única de
`restAfter` e do evento do check (`startRestAfter`): devolve a duração e a marca
de transição juntas, e o estado guarda a marca para a barra decidir o texto sem
reavaliar as regras.

## O estado: `rest_provider.dart`

`restProvider` guarda o descanso em curso (`RestRunning`): a chave da série que o
iniciou, o início e a duração. O que falta é sempre calculado deles com o
pacote `clock`: apagar a tela, sair do app e voltar mostram o tempo certo, e a
barra não carrega relógio próprio. No fim, um timer vibra uma vez
(`HapticFeedback`) com o app à vista e o alerta ligado, e limpa o estado; `end()`
encerra sem aviso.

## A barra: `../exercise_page/parts/rest_bar.dart`

Só a linha da série que iniciou o descanso em curso a mostra: uma
`LinearProgressIndicator` que enche, o tempo que falta («1:30») e, na transição,
«Transição para o próximo exercício». Tocar nela encerra o descanso, sem aviso.
Quem inicia é o `onSetChecked` de `../exercise_page/parts/rest_events.dart`,
chamado pela tela quando uma série **nova** é marcada (correção não reinicia), ou o
fim da contagem do timer de execução (`../exercise_timer/`), que chama o mesmo
`startRestAfter` com o instante do fim: `RestNotifier.start` aceita `startedAt`, e
o descanso é contado dali. Um descanso que já venceu não começa (nada corre e não
há aviso).

## O aviso do fim: `notice.dart` + `rest_notice.dart`

`NoticeService.schedule(id, when, {title, body})` / `cancel(id)` é a fronteira
com `flutter_local_notifications`, num canal próprio (`personal_notice_v1`):
importância alta, sem som, vibração de um pulso de 200 ms, sem ações, some ao
toque. O plugin é inicializado pelo serviço do wger (`workoutNotificationServiceProvider`,
método `initialize`), nunca de novo. O agendamento usa o modo exato quando o
sistema permite e o inexato quando não, como o `scheduleRestAlarm` do wger, e
ninguém pede permissão nova. Um `cancel` que chega enquanto um `schedule` do
mesmo id ainda espera a plataforma (a inicialização ou a consulta do modo exato)
prevalece: o `schedule` que perdeu a vez não agenda nada, e não resta aviso.

`RestNoticeScheduler` (em `rest_notice.dart`) é a política: agenda só com o app
fora de vista e um descanso correndo, para o fim dele; ao voltar, cancela. Cancela
também quando o descanso é encerrado, substituído ou limpo antes do fim e ao sair
do modo de treino. **O fim natural do descanso com o app ainda fora de vista não
cancela**: a notificação agendada para aquele instante é o próprio aviso, e só
sai quando o app volta à vista (`RestNotifier.endedByTime` diz que o descanso
acabou sozinho). O id dela é `restNoticeId` (1108), nunca o 1 que o serviço de
notificação do wger mostra e cancela: o plugin tem um espaço de ids só. O
título vem de `rest_strings.dart` («Descanso terminado»/«Rest ended») no idioma
das configurações do app, e o corpo é o nome do exercício seguinte. Vivo a partir
do primeiro descanso (`onSetChecked` o lê), escuta o descanso, o ciclo de vida e
a saída do modo de treino.

## `rest_hooks.dart`

`RestHooks extends WorkoutHooks` faz o `onWorkoutCleared`: treino terminado
encerra o descanso e cancela a notificação agendada. Está instalado em
[`installed_hooks.dart`](../installed_hooks.dart); a ordem dos ganchos está no
[README central do modo de treino](../README.md). Recebe o `Ref` no construtor
para ler os providers do descanso.

## Testes

`test/personal/workout/rest/` — a regra chamada direto (`rest_plan_test.dart`),
o estado sem tela (`rest_provider_test.dart`), a tela inteira do modo de treino
com o `NoticeService` dublado e o relógio do pacote `clock` avançado com o
`pump` do `fakeAsync` (`rest_bar_test.dart`, `rest_notice_test.dart`,
`rest_hooks_test.dart`), o serviço de notificação sobre o canal falso do plugin
(`notice_test.dart`, molde do teste do serviço do wger) e os textos
(`rest_strings_test.dart`).
