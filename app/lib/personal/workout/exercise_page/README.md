# `exercise_page/` · tela do exercício (RF-03, RF-06)

No modo de treino, **um exercício por tela, uma linha por série**: cada linha tem as repetições, a carga, o
RiR e um check. Marcar o check grava a série no wger. A tela entra no modo de treino pelos pontos de encaixe
de [`../README.md`](../README.md) (`WorkoutHooks`); sem o gancho instalado, o modo de treino continua o do
wger.

## Instalar

`ExercisePageHooks` é o gancho. Ele está instalado em `installedWorkoutHooks`
([`../installed_hooks.dart`](../installed_hooks.dart)); a ordem dos ganchos está
no [README central do modo de treino](../README.md).

| Membro | O que faz |
| --- | --- |
| `arrangePages` | `onePagePerExercise`: as séries de um exercício (ou de um superset) dividem um índice; somem a visão do exercício e as telas de descanso do wger |
| `exercisePage` | a `ExercisePage` para toda página do tipo `set` com séries; `null` para uma página sem séries, que não ocupa índice |
| `replacesWorkoutNotification` | `true`: o controlador de notificação do wger não mostra, não agenda e nem cancela nada; o aviso do fim do descanso é do módulo do descanso ([`../rest/README.md`](../rest/README.md)) |

O construtor aceita `onSetChecked`, a função chamada depois de gravar uma série nova; o padrão é a peça
`parts/rest_events.dart`. Os testes passam a deles para ver as chamadas.

## A tela, de cima para baixo

1. o cabeçalho do modo de treino (`NavigationHeader`) com o nome do exercício; num superset, os nomes
   ligados por « + ». O ícone do menu abre a lista de exercícios do dia do wger;
2. a peça `ExerciseIntro`;
3. «Última vez (dd/mm): …», uma linha por exercício da tela, com as séries do último dia em que o exercício
   foi registrado antes deste treino, na ordem em que foram feitas. Lê de `pastExerciseLogsProvider` com o
   alcance das opções do modo de treino (a rotina atual, ou as últimas N semanas). Sem treino anterior, a
   linha não aparece. Enquanto lê, mostra «Última vez: carregando…»; se a leitura falha, «Última vez: não
   deu para ler as séries anteriores.» (uma falha depois de já ter lido mantém o que foi lido). Com «valores
   da última série» ligado, logo abaixo aparece, por exercício, o aviso de quando a última série não pôde ser
   lida: «Não deu para ler a última série; as linhas começam com o plano.». Num exercício com implemento
   (RF-03), a carga de cada série vem escrita por ele: «10 × 2 halteres de 16 kg», «10 × 1 halter de 16 kg»,
   «8 × barra com 32 kg», «kettlebell de 16 kg»; um halter vindo só do equipamento do wger não diz quantos,
   e a carga fica «10 × 16 kg»; carga em texto (RF-20) não muda;
4. os títulos «Série», «Reps», «Carga», «RiR» e as linhas;
5. «Próximo exercício», quando todas as linhas estão marcadas;
6. o rodapé do modo de treino (`NavigationFooter`).

## As linhas

`rowsOf(page, state)` ([`exercise_rows.dart`](exercise_rows.dart)) é a regra, pura: uma `SetRowInfo` por
`SlotPageEntry` de registro, na ordem da página, com `number` contado dentro da própria entrada, `side` lido do
comentário da entrada (`parseEntryComment`), `showExerciseName` quando a tela tem mais de um exercício, e
`done`/`logged` do andamento do wger (`GymModeState.progressOf`). Duas entradas do mesmo exercício
(«Esquerda» e «Direita») chegam intercaladas, e as linhas saem «Esq. 1, Dir. 1, Esq. 2, Dir. 2».

Cada linha: o número (com «Esq.» ou «Dir.» antes, quando há lado), o nome do exercício acima dos campos numa
tela com mais de um exercício, `RepsCell`, `LoadCell`, o campo de RiR, o check (área de toque de 48 × 48) e,
embaixo, o espaço de `RestBar`, que toda linha tem sempre. Enquanto a última série do exercício é lida (com
«valores da última série» ligado ou desligado: com ele desligado, a última série pode trazer o texto da carga),
a linha mostra «Carregando a última série…» no lugar dos campos e o check fica desligado: o plano não é o valor
com que ela começa, e não se grava o plano por engano.

**A barra de descanso não mexe nas linhas.** Toda linha guarda embaixo dos campos o espaço da barra
(`RestBar`): uma linha da altura do tempo («1:30»), 6 px abaixo do check, em branco quando não há descanso
nela. O espaço é o mesmo com a barra e sem ela, então um descanso começar, passar para outra linha ou acabar —
pela barra ou pelo fim do tempo — não muda a posição de nenhum check, nem a do botão «Próximo exercício». É o
que RF-03 pede («1 toque»): o toque cai onde o check estava quando a pessoa olhou. Antes a barra entrava
empurrando 26 px (44 na transição) as linhas de baixo e saía puxando-as de volta, e um toque dado onde o check
estava caía na barra, na folga entre as linhas ou no check da série seguinte, sem aviso
([spike S-series-perdidas](../../../../docs/spikes/S-series-perdidas.md), §3).

O formato é esse, e não a barra desenhada por cima, por dois motivos. Entre um check e o da linha seguinte há
só 8 px e a barra tem 26: por cima, ela cobriria o check da linha de baixo — justamente o alvo do toque
seguinte. E o rótulo da transição foi para a mesma linha da barra e do tempo, em vez de uma linha própria
abaixo: assim toda barra tem a mesma altura, e a transição não pede um espaço maior em todas as linhas. Na
transição, o rótulo fica à esquerda e ocupa até três quartos do que sobra da linha — com «…» quando não cabe
(tela estreita, fonte grande) —, a barra fica com o resto e o tempo no fim. O custo é 26 px em branco por
linha, sempre, na escala padrão de fonte; a tela continua uma coluna só. Sem descanso, o tempo da linha em
branco é um texto só de espaço, fora da acessibilidade: tem a altura exata da linha em toda escala de fonte
(um texto vazio difere 1 px em algumas), então o espaço acompanha a fonte do celular, como a barra.

## O check

| Linha | O check mostra | Tocar |
| --- | --- | --- |
| não marcada | caixa vazia («Marcar a série») | passa por `rowError`; com aviso, mostra o aviso e não grava. Sem aviso, encerra a contagem do timer de execução da linha, se houver, e grava com `workoutLogProvider.addEntry` (rotina, entrada e iteração vêm de `Log.fromSetConfigData`; a data é a do toque), marca a linha com `markSlotPageAsDone`, passa a carga para as linhas não marcadas da mesma entrada e chama `onSetChecked` |
| marcada, campos iguais ao gravado | caixa marcada («Série feita») | nada: não existe desmarcar |
| marcada, um campo mudado | disquete («Salvar») | atualiza **a mesma** série (`updateEntry`) e o andamento; não chama `onSetChecked` nem passa a carga |

Se a gravação falha, a linha continua desmarcada e aparece «Não deu para salvar a série. Tente de novo.».

A gravação mora em `storeSet` ([`set_check.dart`](set_check.dart)), fora da linha, porque o fim da contagem
do timer de execução (`../exercise_timer/`) grava a série pelo mesmo caminho com a tela de outro exercício à
vista. Ela recebe o `read` de qualquer `ref` (`ProviderRead`), lê tudo antes de gravar e não grava duas vezes
a mesma série ao mesmo tempo (a segunda chamada devolve `null`).

O log da gravação sai no logger `SetCheck`, sempre com a entrada do slot e o número da série. Série gravada:
INFO «Set stored: slot entry …, set …, at <data e hora com fuso>, new» (ou `edit`, numa edição). Falha de
escrita: WARNING «Set write failed: slot entry …, set …, error <tipo do erro>» (só o tipo, sem a mensagem da
exceção, que pode trazer valores). Marcação ignorada porque a mesma série já grava: INFO «Set check ignored:
…, already being stored». Carga, repetições e outros dados não entram na linha. O arquivo exportado do log
(`lib/core/logs.dart`) não muda.

## O que vem de onde

- **Feito ou não, e o que foi gravado:** só do estado do wger (`progressOf`). A tela não guarda isso. Fechar o
  app e reabrir mostra as mesmas linhas marcadas, com os valores lidos de volta do banco; série ou exercício
  acrescentado ou trocado pelo menu do treino aparece sem código a mais, porque as linhas saem das páginas.
- **O que a pessoa digitou e ainda não gravou:** `rowDraftsProvider` ([`row_drafts.dart`](row_drafts.dart)),
  um mapa por chave de série que zera a cada treino novo (um novo início no estado do wger). Uma linha sem
  nada nesse mapa mostra a série gravada ou, se não foi marcada, a semente. Marcar uma série leva a carga
  dela — valor e unidade, ou o texto com a unidade `texto` (RF-20) — aos rascunhos da mesma entrada cuja
  edição foi só de repetições ou RiR (`carryLoad`); a linha em que a pessoa mexeu na carga — o campo, o
  texto ou a unidade (`setLoad`) — fica com o que digitou (T-199). O que foi digitado para outro
  exercício (o exercício foi trocado pelo menu do treino) não vale mais: a linha volta à semente do
  exercício novo, e a série é gravada nele.
- **A semente** de uma linha não marcada é `seedDraft` ([`parts/row_seed.dart`](parts/row_seed.dart)): o
  plano; com «valores da última série» ligado nas opções do modo de treino, os valores da última série
  registrada do exercício **antes do início deste treino**, em qualquer rotina
  (`lastExerciseLogBeforeProvider`); e, por cima, a carga da última série marcada da mesma entrada. A carga
  que leva é valor e unidade — ou o texto e a unidade `texto` (RF-20); uma carga em texto da última série do
  exercício semeia também com «valores da última série» desligado: o plano não carrega texto, e repetir o
  texto da última vez é um toque. As séries deste treino ficam de fora da semente de propósito: marcar uma
  série só leva a carga às linhas não marcadas da mesma entrada; as repetições e o RiR delas, e as outras
  entradas, não mudam. Como o início do treino é guardado no estado do wger, reabrir o app mostra as mesmas
  sementes.

## Peças

Os arquivos de `parts/` são contrato: outros tickets reescrevem o corpo de cada um sem mudar a assinatura.

| Arquivo | Assinatura | O que faz hoje |
| --- | --- | --- |
| `exercise_intro.dart` | `ExerciseIntro({required PageEntry page})` | o bloco do comentário do slot e, no superset, o grupo; a instrução do plano por extenso — no superset, a frase do conjunto e uma linha por exercício; com troca «não, é diferente», «O plano não tem alvo para NOVO…» no lugar da instrução (RF-18); e o botão «Explicações», que abre a folha do [`../intro/`](../intro/) |
| `reps_cell.dart` | `RepsCell({required SetRowInfo row, required Log draft, required ValueChanged<num?> onChanged, required VoidCallback onCheck})` | campo numérico das repetições; a unidade ao lado quando não é «repetições»; numa linha em segundos, é o `TimedRepsCell` do [`../exercise_timer/`](../exercise_timer/), com o ▶ no lugar do campo. `onCheck` não é usado: o fim da contagem do timer de execução é do treino (`exerciseTimerProvider`), não da célula |
| `load_cell.dart` | `LoadCell({required SetRowInfo row, required Log draft, required ValueChanged<Log> onChanged})` | campo da carga com a unidade ao lado; tocar na unidade abre o menu das unidades do servidor. Com uma unidade numérica, o campo é numérico, e uma linha embaixo diz o que o número quer dizer para o implemento do exercício (RF-03): «kg em cada halter», «kg na barra, contando a barra», «kg em cada kettlebell» (com a unidade da linha no lugar de «kg»; sem implemento, nenhuma linha). O implemento vem da nota do plano e, sem ele, do equipamento do exercício no wger; numa linha trocada por alternativa a nota é ignorada e vale o equipamento do exercício novo, sem converter a carga; com a unidade `texto` (RF-20), é o `TextLoadField` (`lib/personal/text_load/form/`), de texto curto: escolher `texto` no menu zera o peso e abre o campo com o último texto usado no exercício, e voltar a uma unidade numérica zera o texto. Sem as unidades lidas, mostra a unidade da linha sem o menu, com a dica «Carregando as unidades…» ou, se a leitura falhou, «Não deu para ler as unidades.»; uma falha depois de já ter lido mantém o menu |
| `row_seed.dart` | `Log seedDraft({required Log planned, Log? lastCheckedOfEntry, Log? lastOfExercise, required bool sticky})` | a semente, acima |
| `row_validation.dart` | `RowProblem? rowProblem(Log draft)` e `String? rowError(BuildContext context, Log draft)` | a regra de toda gravação de série, sem `BuildContext` em `rowProblem` (o check e o fim da contagem do timer de execução passam por ela) e com o texto do aviso em `rowError`: o aviso do wger («weightOrRepsRequired», a regra de `isWorkoutLogComplete`) para uma linha sem repetições e sem carga; com a unidade `texto` (RF-20), o check exige o texto (1 a 60 caracteres, contados em pontos de código do Unicode e sem os espaços das pontas, e o teto vale também para um texto que chegou sem passar pelo campo, como a semente da última série), o campo vazio mostra «Escreva a carga ou troque a unidade.», o texto acima do teto mostra «A carga em texto tem no máximo 60 caracteres.»; `null` quando pode gravar |
| `rest_bar.dart` | `RestBar({required SetRowInfo row})` | em toda linha, o espaço da barra: uma linha da altura do tempo, em branco sem descanso; só na linha que iniciou o descanso em curso, a barra que enche, o tempo que falta e, na transição, «Transição para o próximo exercício» na mesma linha, à esquerda da barra; tocar nela encerra o descanso ([`../rest/README.md`](../rest/README.md)). Com a barra e sem ela o espaço tem a mesma altura: as linhas não se mexem |
| `rest_events.dart` | `void onSetChecked(WidgetRef ref, {required PageEntry page, required SetRowInfo row})` | começa o descanso da série (`startRestAfter`, que o fim da contagem do timer chama com o instante do fim) |

## Textos

Em [`exercise_page_strings.dart`](exercise_page_strings.dart), em português e inglês, pela convenção de
[`../../l10n/README.md`](../../l10n/README.md). O aviso de linha sem repetições e sem carga é o do wger; os
da carga em texto (RF-20) — a dica do campo, o aviso do campo vazio e o aviso do texto acima do teto — estão
em [`lib/personal/text_load/form/text_load_strings.dart`](../../text_load/form/text_load_strings.dart).

## Testes

Em [`test/personal/workout/exercise_page/`](../../../../test/personal/workout/exercise_page/): `rowsOf` e
`seedDraft` chamadas direto, e a tela inteira do modo de treino (`GymMode`) com `ExercisePageHooks`, o estado
do wger de verdade e o repositório de séries sobre o banco em memória (`exercise_page_harness.dart`, com uma
rotina montada no teste: um exercício de três séries escrito à mão, um exercício com «Esquerda» e «Direita» e
um superset). A carga da série marcada — o que ela muda nos rascunhos da mesma entrada e o que não muda —
é testada na tela em `carry_load_test.dart`, com a gravação de uma série segurada pelo próprio banco em
memória (um intercepto do drift) sob o repositório de séries real. As leituras pendentes ou com falha da
tela usam um repositório de séries de mentira
(`logReads`); as das unidades, que o modo de treino do wger espera antes de abrir, são testadas na própria
`LoadCell` (`parts/load_cell_test.dart`). A carga em texto (RF-20) — a troca de campo, o que é gravado, a
validação e a semente — é testada em
[`test/personal/text_load/form/`](../../../../test/personal/text_load/form/) sobre o mesmo harness. Que a
barra de descanso não muda a posição dos checks, com ou sem descanso em curso, ao encerrar e com a fonte
maior, é testado em [`test/personal/workout/rest/rest_bar_test.dart`](../../../../test/personal/workout/rest/rest_bar_test.dart).
