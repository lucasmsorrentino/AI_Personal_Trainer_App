# wellness/checkin · check-in pré-treino na tela inicial do treino (RF-07)

Um cartão opcional no topo da tela inicial do modo de treino: sono (1 a 5), energia (1 a 5) e dor. Salva como
medição pelo `WellnessRepository` (veja [`../data/`](../data/README.md)). Nada é obrigatório e **nada segura o
treino**: o botão «Iniciar» funciona com o cartão fechado, aberto, meio preenchido ou com erro.

## Arquivos

- **`checkin_hooks.dart`**: `CheckInHooks`, um `WorkoutHooks` (veja
  [`../../workout/README.md`](../../workout/README.md)). `startPageSections` devolve o `CheckInCard`;
  `onWorkoutCleared` faz o cartão voltar ao estado inicial.
- **`checkin_card.dart`**: `CheckInCard` e `CheckInMemory`, o que o cartão lembra enquanto o treino não termina
  (o que foi salvo e o ciclo do treino). A memória fica no `CheckInHooks` e sobrevive ao cartão, que sai da árvore
  quando a tela inicial sai de vista.
- **`checkin_providers.dart`**: `wellnessRepositoryProvider`, por onde o cartão chega ao repositório. Os testes
  o sobrepõem.
- **`checkin_strings.dart`**: os textos, em português e inglês (convenção de
  [`../../l10n/README.md`](../../l10n/README.md)).

## Como o cartão se comporta

- Fechado, mostra só «Check-in (opcional)»; um toque abre. Cada item se responde com um toque, e tocar de novo
  na opção escolhida a desfaz.
- «Salvar check-in» fica desligado enquanto nada foi respondido. Salvar chama `saveCheckIn` com a rotina e o
  dia do treino em curso (`gymStateProvider`) e o instante de agora (`clock`). Depois o cartão fecha e mostra
  «Check-in salvo: sono 4, energia 3, sem dor».
- Abrir de novo traz os valores salvos; salvar de novo substitui (o repositório reescreve as mesmas medições). O que foi
  editado durante a gravação é descartado: reabrir mostra o que foi salvo de fato.
- Se a gravação falhar, o cartão fica aberto com «Não foi possível salvar o check-in.» e o treino segue.
- Não faz chamada de rede: só grava pelo repositório, que grava no banco local.
- Quando o treino termina (`onWorkoutCleared`), o cartão esquece o que foi salvo e volta fechado e vazio. Isso vale
  também para uma gravação ainda em andamento: a escrita local pode terminar, mas o resultado não repopula o cartão
  do treino seguinte, mesmo que o cartão que salvou já tenha saído da tela.
- Uma gravação que termina com o cartão fora da tela (a pessoa já passou da tela inicial) não lança erro e não
  segura o treino; se ela falhou, voltar à tela inicial mostra o cartão sem resumo, pronto para salvar de novo.
- A dor usa o [`PainInput`](../widgets/README.md). Uma dor sem intensidade, região ou lado ainda não conta: com
  nenhuma completa, a dor segue «não respondida».

## Instalar

Instalado: `CheckInHooks()` está em `installedWorkoutHooks`
([`../../workout/installed_hooks.dart`](../../workout/installed_hooks.dart)); a
ordem dos ganchos está no [README central do modo de treino](../../workout/README.md).
O `wellnessRepositoryProvider` já lê o usuário do banco local (`dbOwnerUserId`) e o
`MeasurementRepository` do app.

## Testes

Em [`test/personal/wellness/checkin/`](../../../../test/personal/wellness/checkin/): a `StartPage` do modo de
treino com `workoutHooksProvider` sobreposto por `CheckInHooks` e o `WellnessRepository` dublado
(`checkin_harness.dart`, que parte do `GymModeHarness` dos testes do modo de treino).
