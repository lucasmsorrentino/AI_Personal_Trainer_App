# `exercise_timer/` · o timer de execução da série em segundos (RF-05)

Para o exercício medido em segundos (prancha, apoio em um pé) o app conta em vez da
pessoa olhar um relógio. A regra do dono (17/11/2026): **o check é o que registra a
série e inicia o descanso**; o timer é uma ajuda dentro da linha e, quando a contagem
termina, é ele que marca o check. Marcar à mão continua valendo.

## Como funciona

A série está «em segundos» quando a unidade de repetição é a de id 3: uma identificação só
(`isSecondsRow` e `repetitionUnitSecondsId`, em [`../repetition_units.dart`](../repetition_units.dart)),
lida do id — o objeto da unidade pode não estar carregado (T-144). Só nessas séries o
`RepsCell` (`../exercise_page/parts/reps_cell.dart`) usa a `TimedRepsCell` daqui: o campo dos
segundos e, ao lado, o botão ▶. Nas outras séries a peça é a de sempre. A instrução do
exercício (`../intro/instruction.dart`) usa a mesma regra para dizer «segundos» na frase.

- **Valor inicial.** O campo de uma série em segundos ainda não marcada começa no teto da
  faixa do plano (`maxRepetitions`), ou no alvo quando não há teto. É feito uma vez por
  linha e por treino, qualquer que seja o valor da última vez (também com «valores da
  última série» ligado): o que a pessoa deixou no campo depois disso não é refeito.
- **A contagem.** ▶ conta 5 s de preparo («Prepare-se») e depois regride a partir do
  valor do campo, no lugar do campo. Uma vibração curta no começo e outra no fim, só com
  o app à vista.
- **Por lado.** Com `PlanSide.each` a contagem vem duas vezes, com 5 s de «Troque de
  lado» entre elas, e a linha diz «Lado 1 de 2» e «Lado 2 de 2». Com `left`, `right`,
  `alternating` ou sem lado, roda uma vez.
- **O fim é do treino, não da tela.** Terminada a contagem inteira, a série é gravada com
  os valores da linha e o descanso começa, como em qualquer série — com a tela do
  exercício à vista ou não. Quem agenda o fim é o `exerciseTimerProvider`, que vive no
  treino; ele tira a contagem, vibra uma vez (app à vista) e chama `storeTimedSet`
  (`exercise_timer_end.dart`), que grava pela mesma função do check da linha
  (`storeSet`, `../exercise_page/set_check.dart`) com a data do fim. O descanso é contado
  **do fim efetivo da contagem**: voltar 20 s depois de um descanso de 60 s mostra 0:40, e
  um descanso que já venceu não começa. Os valores da linha são os de
  `rowDraftsProvider`: o ▶ grava neles o que a linha mostra, e uma carga ou um RiR mudado
  durante a contagem também vai para lá.
- **O fim valida como o check.** Antes de gravar, o fim passa os valores da linha pela
  mesma regra do check (`rowProblem`, `../exercise_page/parts/row_validation.dart`): uma
  carga em texto apagada durante a contagem, ou acima de 60 caracteres, não é gravada.
  Nada é gravado, nenhum descanso começa e a linha fica sem marcar, com os valores, para
  a pessoa corrigir e marcar à mão. Com a linha à vista, aparece o aviso do check
  («Escreva a carga ou troque a unidade.»); fora dela, não há aviso.
- **Parar (■).** Cancela, põe no campo os segundos inteiros feitos (com `each`, o menor
  dos dois lados; 0 se o segundo lado nem começou, e 0 também no preparo) e **não**
  marca a série: a pessoa confere e toca no check.
- **Marcar à mão** durante a contagem grava o valor do campo e cancela a contagem (o
  check da linha tira a contagem antes de gravar). Duas gravações da mesma série ao mesmo
  tempo (o check e o fim) gravam uma só.
- **Série já marcada.** ▶ continua disponível; ao terminar, a contagem atualiza a mesma
  série (sem novo descanso), e não grava nada se os valores são os mesmos.
- **Depois de uma troca «diferente»** (RF-18, T-142): quando a pessoa troca o exercício pela
  busca e responde «Não, é diferente», a contagem do plano não vale para o exercício novo e o
  ▶ some das linhas dele (`rowSwapsProvider`, de [`alternatives/`](../alternatives/)); o campo
  fica e a série se marca à mão. Uma contagem já em curso para na troca, sem gravar nada: o fim dela
  não registra a série do exercício novo. «Desfazer» devolve o ▶, não a contagem antiga.

## O tempo é o do relógio

`exerciseTimerProvider` guarda, por chave da série, o instante de início e o formato da
contagem (`TimerRun`); o que falta é sempre calculado com o pacote `clock`. Sair da tela
e voltar mostra a contagem certa; voltar depois do fim mostra a série já marcada e não
grava de novo. Um treino novo começa sem contagens (e sem fins agendados). As vibrações
do começo de cada lado e da troca de lado são da célula, só com a linha na tela; a do fim
é do treino.

## O aviso em segundo plano

Com o app em segundo plano ou a tela apagada, o fim da contagem inteira é avisado pela
notificação discreta (`NoticeService`, `../rest/notice.dart`), com o título «Tempo!» e o
nome do exercício, no id `exerciseTimerNoticeId` (1117): o descanso usa o 1108 e o
serviço do wger, o 1, e o plugin tem um espaço de ids só. Voltar ao app, parar ou marcar
à mão cancela o aviso agendado. `exerciseTimerNoticeProvider` cuida disso, como o
`restNoticeProvider` faz com o descanso.

## Arquivos

| Arquivo | O que tem |
| --- | --- |
| `exercise_timer_run.dart` | `TimerRun` (início, segundos, lados) e a leitura da contagem num instante, sem Flutter |
| `exercise_timer_provider.dart` | `exerciseTimerProvider` (as contagens em curso e o fim de cada uma) e o registro das linhas que já receberam o valor inicial |
| `exercise_timer_end.dart` | `storeTimedSet`: grava a série no fim da contagem e começa o descanso do fim |
| `exercise_timer_cell.dart` | `TimedRepsCell`: campo, ▶/■, contagem e as vibrações antes do fim |
| `exercise_timer_notice.dart` | `exerciseTimerNoticeId` e o agendador do aviso do fim |
| `exercise_timer_strings.dart` | os textos em português e inglês, pela convenção de `../../l10n/README.md` |

Os testes ficam em `test/personal/workout/exercise_timer/`, pela tela inteira do modo de
treino, com o repositório de séries de verdade sobre o banco em memória. O fim longe da
tela (em outra página, ou no resumo sem voltar, em `../installed_hooks_test.dart`) é
lido pelo repositório. O fim que acorda atrasado usa o relógio do aparelho somado a um
tempo de processo dormindo (`withClock`): o relógio anda e nenhum timer dispara, como
num aparelho que congelou o app.

## Limites

Não mantém a tela acesa durante a contagem (pediria dependência nova) e não toca som: o
dono quer aviso discreto. O fim depende do processo vivo: com o app morto pelo Android a
contagem se perde (não há alarme exato). Se a gravação do fim falha, fica no log e a linha
continua desmarcada, com os valores da contagem, para a pessoa marcar. Não há cronômetro para exercícios em repetições. A vibração e a
notificação de verdade no aparelho não são cobertas pelos testes.
