# wellness/closing · fechamento na tela da sessão do treino (RF-08)

Uma seção acima do formulário da sessão do modo de treino, com o que o wger não pergunta: **esforço geral**
(0 a 10) e **dores depois do treino**. Salva como medição pelo `WellnessRepository` (veja
[`../data/`](../data/README.md)), junto com a sessão. Nada é obrigatório e **nada segura a sessão**: o botão
«Salvar» do formulário funciona com a seção vazia, preenchida ou com erro ao gravar.

A impressão (três carinhas), o campo «Feedback para o seu Personal de IA» e os horários **continuam os do
formulário do wger**; a seção não repete nenhum deles.

## Arquivos

- **`closing_hooks.dart`**: `ClosingHooks`, um `WorkoutHooks` (veja
  [`../../workout/README.md`](../../workout/README.md)). `sessionPageSections` devolve a `ClosingSection` e,
  logo após o frame, descarta da tela as respostas de um fechamento pendente de outro treino (uma vez por
  treino, para não apagar respostas novas); `onSessionSaved` grava o rascunho e não resolve pendência de
  outro treino; `onWorkoutCleared` esvazia o rascunho. Guarda também o `ScaffoldMessenger` e os textos da
  tela que mostrou a seção, para avisar quando a gravação falha.
- **`closing_section.dart`**: `ClosingSection`, o widget: «Esforço geral» (onze opções, de 0 a 10, com «muito
  leve» e «máximo» nas pontas) e «Dores depois do treino» (o [`PainInput`](../widgets/README.md)). A seção
  ocupa o espaço livre entre o topo da página e o formulário; quando não cabe (dor aberta, tela pequena,
  teclado), ela rola por dentro e o formulário, com o «Salvar», continua ao alcance.
- **`closing_providers.dart`**: `closingDraftProvider`, o rascunho (`ClosingDraft`: esforço e dores), que fica fora
  da tela e por isso não se perde se ela for reconstruída, e `pendingClosingSaveProvider`, o fechamento que
  falhou ao gravar (as respostas, o instante, a rotina e o dia e o treino a que pertence, um
  `WorkoutOccurrence`), guardado para a tentativa de novo, e `currentWorkoutProvider`, a ocorrência do treino
  da tela, que sobrevive ao `clear()` do resumo. O `wellnessRepositoryProvider` é o do check-in ([`../checkin/`](../checkin/README.md)).
- **`closing_strings.dart`**: os textos, em português e inglês (convenção de
  [`../../l10n/README.md`](../../l10n/README.md)).

## Como se comporta

- Começa sem nada escolhido. Cada item se responde com um toque; tocar de novo na opção escolhida a desfaz.
- Ao salvar a sessão, `onSessionSaved` chama `saveClosing` com o rascunho, a rotina e o dia do treino em curso
  (`gymStateProvider`) e o instante de agora (`clock`). **Com nada respondido, não grava nada.** Só o esforço
  respondido grava só o esforço (dores «não respondidas» continuam nulas).
- Falha ao gravar (repositório indisponível, sem usuário) vai ao log (`Logger('Closing')`), o repositório é
  invalidado para a próxima tentativa, e a sessão é salva e a tela avança do mesmo jeito — **o treino nunca
  trava por causa do fechamento**. As respostas ficam: aparece «Não deu para salvar o esforço e as dores.
  Tente de novo.» com o botão «Tentar de novo» (`SnackBar` com `SnackBarAction`; o `showSnackbar` do app
  não aceita botão). Como o aviso tem ação, **ele fica na tela até a pessoa agir** — o Flutter não o
  dispensa sozinho — e sai ao tocar no botão (que tenta de novo) ou ao arrastá-lo para baixo. A tentativa
  grava com o que foi guardado na falha (respostas, instante, rotina e dia): gravou, o rascunho esvazia e
  o aviso sai; falhou de novo, o aviso volta.
- **Um fechamento pendente nunca vira fechamento de outro treino.** Outro treino é outro dia do plano, mas
  também **o mesmo dia do plano treinado de novo** (outra iteração, ou duas vezes na mesma): a rotina e o
  dia são os mesmos, e o que distingue os dois treinos é o **início do treino** (um instante, então um
  treino que atravessa a meia-noite continua sendo um só). Quem diz qual é o treino da tela é o
  `currentWorkoutProvider`: ele acompanha o estado do modo de treino (`gymStateProvider`) e guarda uma
  `WorkoutOccurrence` (rotina, dia e início) **enquanto o treino dura, resumo incluído**. O `clear()` do
  resumo zera o início no estado do modo de treino, mas não troca a ocorrência: voltar do resumo à sessão
  continua sendo o mesmo treino, e a identidade dele nunca é refeita a partir do estado já limpo. Uma
  ocorrência nova nasce quando muda a rotina ou o dia, ou quando começa um treino com outro início. Duas
  ocorrências só são o mesmo treino se forem **o mesmo objeto**; assim, **um início desconhecido nunca casa
  com outro treino** (a ocorrência vista pela primeira vez sem treino em andamento não tem início, e o
  treino que começar depois é outro). Na dúvida, as respostas não vão para o treino novo e ficam com a
  pendência. Se a pessoa treina outro dia, ou o mesmo de novo, com a
  pendência em aberto, a tela da sessão desse outro treino abre limpa: as respostas que falharam ficam
  só com a pendência, e a sessão do treino novo salva sem fechamento enquanto ninguém responder lá. A
  tentativa de novo, mesmo dita na tela de outro treino, grava no **dia, na rotina e no instante
  originais** da falha, e não apaga respostas dadas ao treino em curso. Uma pendência por vez: um aviso
  dispensado não volta, e uma segunda falha não entra numa fila.
- O rascunho **não** esvazia ao salvar: se a pessoa voltar à sessão e salvar de novo, o repositório reescreve as
  mesmas medições. Ele esvazia em `onWorkoutCleared`, quando o treino termina — **salvo quando há um fechamento
  pendente de tentativa**, que fica para poder ser gravado depois.
- Como `onWorkoutCleared` não recebe `ref`, o gancho guarda o `ProviderContainer` da tela que mostrou a seção e
  limpa o rascunho por ele. Sem ter mostrado a seção, não há rascunho a limpar.
- Não faz chamada de rede: só grava pelo repositório, que grava no banco local.

## Instalar

Instalado: `ClosingHooks()` está em `installedWorkoutHooks`
([`../../workout/installed_hooks.dart`](../../workout/installed_hooks.dart)); a
ordem dos ganchos está no [README central do modo de treino](../../workout/README.md).

## Testes

Em [`test/personal/wellness/closing/`](../../../../test/personal/wellness/closing/): a `SessionPage` do modo de
treino com `workoutHooksProvider` sobreposto por `ClosingHooks`, o repositório de sessões dublado e o
`WellnessRepository` dublado (grava as chamadas de `saveClosing` e falha quando mandado), sob relógio fixo.
Há também a falha ao gravar: o rascunho fica, o aviso com a tentativa aparece e a tentativa grava uma vez só e
esvazia o rascunho. E o fechamento pendente entre treinos: o dia seguinte não recebe as respostas antigas (a
tela dele abre limpa), a tentativa grava no dia e no instante originais e não apaga respostas dadas ao treino
em curso. Isso vale também para o mesmo dia do plano treinado de novo, na semana seguinte ou mais tarde na
mesma semana: o treino novo abre sem as respostas antigas e salva sem fechamento enquanto ninguém responder.
Vale ainda quando o fechamento falhou depois de voltar do resumo à sessão (com o estado do modo de treino já
limpo) e quando o início do treino que falhou não era conhecido. Além da tela alta, há cenários em 390 x 844
(celular): seção vazia com teclado de 300 px e dor aberta e preenchida, ambos sem erro de layout e com a sessão salva.
