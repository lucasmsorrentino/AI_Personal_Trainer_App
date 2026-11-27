# UPSTREAM_DIFF.md · pontos `PERSONAL:` e roteiro de rebase

Este repositório é um fork de [`wger-project/flutter`](https://github.com/wger-project/flutter) a partir da tag
**`2.1.2`** (commit **`a88ba0e130401aae39094a35fa997ba611da6f35`**, "Bump version to 2.1.2"), na branch
`personal/main`. O remoto `upstream` aponta para o repositório do wger.

## A regra

**Código upstream só muda em pontos marcados**, no mesmo commit que cria o ponto:

- Dart → `// PERSONAL:`
- Python/tooling → `# PERSONAL:`
- Markdown/HTML/YAML → `<!-- PERSONAL: -->`

Cada ponto criado entra na tabela abaixo, com arquivo, linha, motivo e ticket. Sem ponto marcado e sem entrada
na tabela, o arquivo upstream é intocável. O que for genérico (ex.: cronômetro regressivo) é candidato a PR
upstream, para encolher o diff ao longo do tempo.

Nada aqui vale para arquivos novos: código novo mora em `lib/personal/` (testes em `test/personal/`) e nunca
toca no upstream.

## Tabela de pontos

| Arquivo | Linha | Motivo | Ticket |
| --- | --- | --- | --- |
| `AGENTS.md` | 104 | Apontar o `CLAUDE.md` com as regras do fork para todo agente que ler o guia do upstream | T-002 |
| `android/app/build.gradle` | 48 | `applicationId` próprio (`io.github.lucasmsorrentino.AI_Personal_Trainer_App`, P-16), para instalar ao lado do wger oficial; `namespace` preservado | T-005 |
| `android/app/build.gradle` | 58 | Nome visível «AI Personal Trainer» (release e variante debug) no `resValue app_name` | T-005 |
| `android/app/build.gradle` | 16 | Assinatura de release lida de `android/key.properties` (fora do git), com fallback para a assinatura de debug e aviso no log | T-005 |
| `.gitignore` | 51 | Ignora `android/key.properties` (segredo fora do git, RNF Segredos) | T-005 |
| `lib/features/routines/providers/routines_repository.dart` | 22, 34 | Imports do `isNetworkError` e do cache de plano (`lib/personal/plan_cache/`) | T-013 |
| `lib/features/routines/providers/routines_repository.dart` | 45 | O provider entrega o `planCacheProvider` ao repositório | T-013 |
| `lib/features/routines/providers/routines_repository.dart` | 56 | Construtor aceita `planCache` opcional; sem ele, comportamento do upstream | T-013 |
| `lib/features/routines/providers/routines_repository.dart` | 84 | `fetchAndSetRoutineFullServer` envolve o original: sem rede (`isNetworkError`), devolve a rotina do cache válido; qualquer outro erro, ou sem cache, propaga como antes (RF-01) | T-013 |
| `lib/features/routines/providers/routines_repository.dart` | 99 | Corpo original renomeado para `_fetchAndSetRoutineFullServer`, sem outra mudança | T-013 |
| `lib/features/routines/providers/routines_repository.dart` | 134 | Ao hidratar com rede, grava estrutura e sequências calculadas no aparelho, válidas pela semana corrente e a próxima (RF-02) | T-013 |
| `lib/features/routines/providers/routines_notifier.dart` | 37, 38 | Imports do cache de plano | T-013 |
| `lib/features/routines/providers/routines_notifier.dart` | 19, 27 | Imports do `unawaited` e do `networkStatusProvider` para a renovação em segundo plano | T-047 |
| `lib/features/routines/providers/routines_notifier.dart` | 100 | `PlanCacheRestorer` do notifier | T-013 |
| `lib/features/routines/providers/routines_notifier.dart` | 138 | A cada emissão do PowerSync, rotina sem estrutura em memória é procurada uma vez no cache, sem bloquear o stream (reabrir depois da morte do processo) | T-013 |
| `lib/features/routines/providers/routines_notifier.dart` | 145 | `_applyCachedPlan`: junta o plano do cache à rotina vinda do PowerSync, salvo se a cópia do servidor chegou antes | T-013 |
| `lib/features/routines/providers/routines_notifier.dart` | 175, 186 | `_applyCachedPlan`, com rede, renova em segundo plano a cópia restaurada (`_renewRestoredPlan`): refaz a busca online — que regrava a validade no aparelho — e sobrepõe a rotina nova, sem travar a tela (RF-02; ressalva R1 do revisor do T-013) | T-047 |
| `lib/features/routines/providers/routines_repository.dart` | 62 | Campo `_planCache` do cache de plano, marcado retroativamente (ressalva R4 do revisor do T-013) | T-013 |
| `lib/features/routines/widgets/routines_list.dart` | 29 | Import do aviso | T-013 |
| `lib/features/routines/widgets/routines_list.dart` | 56, 126 | Sem rede e sem cache válido da rotina atual, aviso «Plano desta semana não baixado…» acima da lista; não bloqueia nada (RF-02) | T-013 |
| `lib/core/network/network_provider.dart` | 164 | `listenNetworkAdapter`: avisa quando o adaptador de rede aparece ou some, para o sync reconectar sozinho (RF-01); ouve o `ConnectivityState`, não o provider derivado, que o Riverpod 3 deixa de recalcular quando nenhuma tela ativa observa o sync | T-046 |
| `lib/database/powersync/powersync.dart` | 151 | O gatilho do sync pelo adaptador usa `listenNetworkAdapter`: depois de abrir o app offline, a volta da rede reconecta mesmo com o gym mode cobrindo o dashboard (RF-01) | T-046 |
| `lib/database/powersync/powersync.dart` | 87–190 | Costura do T-057: a conexão do sync (`PowerSyncConnection`: o banco, o stream de status e as ordens de conectar/desconectar que o gatilho do adaptador emite) mora no provider `powerSyncConnectionProvider`; o `powerSyncInstanceProvider` consome a conexão em vez de abrir o banco na própria construção, para o teste de reconexão executá-lo de verdade com um dublê que não abre banco nem rede (ressalva R1 do revisor do T-046). O cache da conexão dura uma construção do sync: cada construção do `powerSyncInstanceProvider` invalida a costura antes de assistir, o descarte da construção anterior fecha a conexão e uma reconstrução sempre ganha uma nova — autoDispose não serve aqui porque o `invalidate` não destrói o elemento e o vínculo de dependência nunca cai a zero (S1 da revisão 1 do T-057) | T-057 |
| `lib/features/routines/widgets/gym_mode/gym_mode.dart` | 192 | No `ref.listen` de `currentPage`, ramo para o estado já limpo (`!isInitialized`, `pages` vazio): se o controlador do `PageView` ficou numa página fora da faixa dos três filhos estáticos pós-`clear()` (início, sessão, resumo), salta para o último filho válido — o resumo. Sem isso, quando o encolhimento perde a corrida contra a animação do «Save» da conclusão, o `PageView` não pinta nada (tela branca no fim do treino, spike T-044). Candidato a PR upstream: o defeito existe lá (`gym_mode.dart` idêntico ao `upstream/master`) | T-055 |
| `lib/core/widgets/dashboard/widgets/routines.dart` | 35 | Import do aviso (`PlanNotDownloadedWarning` e `shouldWarnPlanNotDownloaded` de `lib/personal/plan_cache/`) | T-048 |
| `lib/core/widgets/dashboard/widgets/routines.dart` | 220 | Sem rede e sem cache válido da rotina atual, o mesmo aviso da lista de rotinas acima do cartão do dashboard; com cache válido a rotina chega hidratada e não há aviso (RF-02; ressalva R3 do revisor do T-013) | T-048 |
| `lib/core/widgets/dashboard/widgets/routines.dart` | 36, 37 | Imports da sequência de treinos (`RoutineSequence` e os widgets `NextWorkoutBadge` e `MesocycleOverNotice` de `lib/personal/workout/sequence/`) | T-169 |
| `lib/core/widgets/dashboard/widgets/routines.dart` | 140, 188, 193 | O painel segue a sequência de treinos, não o calendário (RF-02, spec rev. 45): lista os dias da volta do próximo treino (`dayDataOfTurn`) em vez da iteração da data de hoje e, depois do último treino da última volta, mostra o aviso de mesociclo concluído; sem volta completa no aparelho, fica o comportamento do wger | T-169 |
| `lib/core/widgets/dashboard/widgets/routines.dart` | 237, 248, 260, 286, 297 | `DetailContentWidget` recebe a sequência (opcional; sem ela, o wger): «Próximo treino» no lugar do ícone de hoje, e o botão de iniciar manda como iteração a volta em que o dia cairia se começasse agora; passada a última volta, o dia fica sem botão | T-169 |
| `lib/features/routines/widgets/day.dart` | 19, 28, 31, 32 | Imports do Riverpod, do `routinesRiverpodProvider` e da sequência de treinos | T-169 |
| `lib/features/routines/widgets/day.dart` | 124, 139, 157, 162, 176 | `DayHeader` vira `ConsumerWidget` e lê a sequência da rotina: «Próximo treino» no lugar do ícone de hoje e o toque inicia o dia com a volta como iteração (nenhum toque passada a última volta); sem volta completa no aparelho, o comportamento do wger | T-169 |
| `lib/l10n/app_en.arb` | 2042 | Chave `planNotDownloadedWarning` do aviso de plano não baixado, usada pela lista de rotinas e pelo dashboard; JSON não aceita `// PERSONAL:`, o ponto fica só nesta tabela | T-048 |
| `lib/l10n/app_pt.arb` | 1073 | Chave `planNotDownloadedWarning` do aviso de plano não baixado, usada pela lista de rotinas e pelo dashboard; JSON não aceita `// PERSONAL:`, o ponto fica só nesta tabela | T-048 |
| `lib/core/consts.dart` | 55–85 | `PERSONAL_DEFAULT_SERVER` (`String.fromEnvironment`, chega por `--dart-define=...`) e `initialLoginServer`, a função pura que decide o servidor inicial do login: `DEFAULT_SERVER_TEST` em debug; em release, o valor do build se for URL absoluta `https://` com host (sem a barra final); senão `DEFAULT_SERVER_PROD`. O endereço real do notebook fica fora do repo público | T-068 |
| `lib/features/auth/widgets/auth_card.dart` | 90 | Valor inicial do `_serverUrlController` sai de `initialLoginServer`: release aponta para o servidor do build em vez de `DEFAULT_SERVER_PROD` | T-068 |
| `lib/features/auth/widgets/auth_card.dart` | 138 | Fallback do `_launchWebHandoff` com campo vazio usa o mesmo `initialLoginServer` | T-068 |
| `lib/core/network/auth_notifier.dart` | 1051 | `getServerUrlFromPrefs` sem `PREFS_LAST_SERVER` usa `initialLoginServer` em vez do par debug/prod do upstream; quem já salvou um servidor continua nele | T-068 |
| `lib/core/network/auth_notifier.dart` | 58–79 | `_renewalInIsolate` e `_oneRenewalAtATime`: uma renovação por vez em qualquer `AuthNotifier` do isolate; o refresh é rotativo, então cada renovação lê o par que a anterior gravou | T-196 |
| `lib/core/network/auth_notifier.dart` | 89–93 | O `_refreshInFlight` do upstream sai; no lugar, `_replacingNext`, o acesso que a próxima chamada de `refreshAccessToken` substitui (entregue por `refreshAccessTokenReplacing`) | T-196 |
| `lib/core/network/auth_notifier.dart` | 450–466 | `_refreshBeforeProbe` (login automático antes da primeira sincronização) entra na mesma fila e, se outro dono da sessão já gravou um acesso novo e em dia, usa esse par sem pedido HTTP | T-196 |
| `lib/core/network/auth_notifier.dart` | 468–472 | O corpo do `_refreshBeforeProbe` do upstream vira `_exchangeStoredRefreshBeforeProbe`, chamado de dentro da fila | T-196 |
| `lib/core/network/auth_notifier.dart` | 491–499 | No login automático, a recusa de um refresh que outra renovação já girou usa o par dela em vez de apagar as credenciais | T-196 |
| `lib/core/network/auth_notifier.dart` | 518–530 | `_newerStoredSession`: o par guardado é da mesma sessão (servidor e usuário) com outro acesso | T-196 |
| `lib/core/network/auth_notifier.dart` | 743–756 | Docstring e corpo de `refreshAccessToken`: fila do isolate e o acesso substituído (o atual, ou o recusado) em vez do futuro compartilhado | T-196 |
| `lib/core/network/auth_notifier.dart` | 758–844 | `refreshAccessTokenReplacing`, `_renewOnce`, `_newerPairOf`, `_publishPairOf`, `_sameSession` e `_rotatedElsewhere`: se o acesso guardado já não é o que o pedido levou, o app adota o par guardado sem pedido HTTP; se é o mesmo, gira. A adoção só vale para a mesma sessão (servidor, usuário, estado e acesso iguais aos de antes da leitura); depois do 400 de um refresh girado sem acesso novo guardado, a recusa vale | T-196 |
| `lib/core/network/auth_notifier.dart` | 896–899 | Um 400 na renovação não encerra a sessão quando outra renovação já girou o refresh e gravou um par mais novo desta sessão; com o refresh guardado igual ao enviado, a sessão cai como no upstream | T-196 |
| `lib/core/network/auth_http_client.dart` | 48–51 | Docstring do `AuthHttpClient`: a renovação depois de uma recusa sabe qual acesso foi recusado | T-196 |
| `lib/core/network/auth_http_client.dart` | 61–62, 70, 75 | Parâmetro opcional `renewRefused` e o campo `_renewRefused` | T-196 |
| `lib/core/network/auth_http_client.dart` | 97–98 | A renovação depois de uma recusa chama `renewRefused` com o acesso enviado (ou o `refresh` de antes, quando ele não vem) | T-196 |
| `lib/core/network/auth_http_client.dart` | 207–208 | `authenticatedHttpClientProvider` liga `renewRefused` a `refreshAccessTokenReplacing` | T-196 |
| `lib/features/routines/widgets/forms/session.dart` | 133–137 | O campo de notas da sessão se apresenta como feedback para o Personal de IA: rótulo `sessionFeedbackLabel`, ajuda `sessionFeedbackHelper` com `helperMaxLines: 2`; o texto segue para `WorkoutSession.notes` e nada mais muda | T-095 |
| `test/features/routines/widgets/forms/session_form_test.dart` | 83–87 | O teste «saves a new session» acha o campo pelo rótulo novo «Feedback for your AI Coach» em vez de «Notes» | T-095 |
| `lib/l10n/app_en.arb` | 2046, 2050 | Chaves `sessionFeedbackLabel` e `sessionFeedbackHelper` do campo de feedback da sessão, usadas pelo formulário da sessão; JSON não aceita `// PERSONAL:`, o ponto fica só nesta tabela | T-095 |
| `lib/l10n/app_pt.arb` | 1077, 1081 | Chaves `sessionFeedbackLabel` e `sessionFeedbackHelper` do campo de feedback da sessão, usadas pelo formulário da sessão; JSON não aceita `// PERSONAL:`, o ponto fica só nesta tabela | T-095 |
| `lib/features/routines/providers/gym_state.dart` | 27 | Import de `countScreens` (`lib/personal/workout/hooks/page_arrangement.dart`) | T-099 |
| `lib/features/routines/providers/gym_state.dart` | 335 | `totalPages` conta índices de página distintos (`countScreens`): «um índice, uma tela», para as `SlotPageEntry` que um gancho põe no mesmo índice; sem gancho o número é o do wger | T-099 |
| `lib/features/routines/providers/gym_state_notifier.dart` | 42 | Imports do provider dos ganchos do modo de treino e das chamadas protegidas (`lib/personal/workout/`) | T-099 |
| `lib/features/routines/providers/gym_state_notifier.dart` | 415 | No fim de `calculatePages`, as páginas passam por `WorkoutHooks.arrangePages` antes de ir para o estado | T-099 |
| `lib/features/routines/providers/gym_state_notifier.dart` | 790 | `startWorkout` avisa `onWorkoutStarted` com o estado novo; exceção do gancho só vai ao log | T-099 |
| `lib/features/routines/providers/gym_state_notifier.dart` | 807 | `clear` avisa `onWorkoutCleared`; exceção do gancho só vai ao log | T-099 |
| `lib/features/routines/providers/gym_state_notifier.g.dart` | 43 | Só o hash `_$gymStateNotifierHash` regenerado pelo `build_runner` depois das mudanças em `gym_state_notifier.dart`; arquivo gerado não leva comentário `// PERSONAL:`, o ponto fica só nesta tabela | T-099 |
| `lib/features/routines/widgets/gym_mode/gym_mode.dart` | 39 | Import do provider dos ganchos | T-099 |
| `lib/features/routines/widgets/gym_mode/gym_mode.dart` | 144 | Ao montar os filhos do `PageView`, cada `PageEntry` do tipo `set` passa por `WorkoutHooks.exercisePage`: a que o gancho desenha vira um filho só; as outras seguem com um filho por `SlotPageEntry` | T-099 |
| `lib/features/routines/widgets/gym_mode/start_page.dart` | 33 | Import do provider dos ganchos | T-099 |
| `lib/features/routines/widgets/gym_mode/start_page.dart` | 316 | `WorkoutHooks.startPageSections` no topo da lista da página inicial | T-099 |
| `lib/features/routines/widgets/gym_mode/session_page.dart` | 32 | Imports do provider dos ganchos e das chamadas protegidas | T-099 |
| `lib/features/routines/widgets/gym_mode/session_page.dart` | 50 | Lê os ganchos instalados | T-099 |
| `lib/features/routines/widgets/gym_mode/session_page.dart` | 90 | `WorkoutHooks.sessionPageSections` acima do `SessionForm` | T-099 |
| `lib/features/routines/widgets/gym_mode/session_page.dart` | 96 | O `onSaved` do `SessionForm` espera `onSessionSaved` (exceção só vai ao log) e então vai para a página seguinte | T-099 |
| `lib/features/routines/notifications/workout_notification_controller.dart` | 36 | Import do provider dos ganchos | T-099 |
| `lib/features/routines/notifications/workout_notification_controller.dart` | 95 | `update` não mostra, não agenda e não cancela nada quando um gancho tem `replacesWorkoutNotification` | T-099 |
| `test/flutter_test_config.dart` | 23, 36, 42 | A suíte roda sem ganchos do modo de treino (`debugInstalledWorkoutHooks = const []`), para os testes do wger continuarem testando as telas dele quando `installedWorkoutHooks` deixar de ser vazia | T-099 |
| `lib/features/routines/models/log.dart` | 30–46, 93, 115, 160, 181, 222, 253, 330 | Carga em texto (RF-20): a série ganha `weightText` (coluna `weight_text`, até `Log.maxWeightTextChars = 60`), que `copyWith` deixa limpar (sentinela `_UnsetTextLoad`, porque o `??` não distingue «não passar» de «limpar»), `toCompanion` manda como nulo explícito (como o `rir`), `repText` escreve o texto no lugar do peso e da unidade («12 × elástico verde») e `isTextWeightUnit` reconhece a unidade «texto» do servidor | T-126 |
| `lib/features/routines/validators.dart` | 24, 32 | `isWorkoutLogComplete`/`validateWorkoutLogCrossField` aceitam `weightText`: série só com carga em texto é completa (o texto vale como peso, RF-20) | T-126 |
| `lib/features/routines/providers/gym_log_notifier.dart` | 58, 90 | `setWeightText(String?)` seta ou limpa o texto da série em edição; `copyValuesFrom` copia também o `weightText` | T-126 |
| `lib/features/routines/providers/gym_log_notifier.g.dart` | 46 | Só o hash `_$gymLogNotifierHash` regenerado pelo `build_runner` depois das mudanças em `gym_log_notifier.dart`; arquivo gerado não leva comentário `// PERSONAL:`, o ponto fica só nesta tabela | T-126 |
| `test/features/routines/providers/gym_log_notifier_test.dart` | 165, 230 | Testes da carga em texto no notifier: `copyValuesFrom` copia (e limpa) o `weightText` e `setWeightText` seta/limpa (RF-20) | T-126 |
| `lib/database/powersync/tables/routines.dart` | 84, 107 | `WorkoutLogTable` ganha `weightText` (coluna `weight_text`, texto anulável, regra das colunas novas em tabela sincronizada) e o `PowersyncWorkoutLogTable` declara `ps.Column.text('weight_text')`, para o texto subir ao servidor na chave `weight_text` sem mudança no conector | T-126 |
| `lib/database/powersync/database.g.dart` | — | Regenerado pelo `build_runner` com a coluna `weight_text` de `routines.dart`; arquivo gerado não leva comentário `// PERSONAL:`, o ponto fica só nesta tabela | T-126 |
| `lib/features/routines/providers/gym_state_notifier.dart` | 609 | `logPlannedSet` passa o `weightText` da série à regra de completude: série anterior só com carga em texto é gravada (RF-20) | T-126 |
| `lib/features/routines/providers/gym_state_notifier.g.dart` | 43 | Só o hash `_$gymStateNotifierHash` regenerado pelo `build_runner` depois da mudança em `gym_state_notifier.dart`; arquivo gerado não leva comentário `// PERSONAL:`, o ponto fica só nesta tabela | T-126 |
| `lib/features/routines/widgets/gym_mode/log_page.dart` | 390 | O botão de salvar passa o `weightText` à validação cruzada: série só com carga em texto é salva (RF-20) | T-126 |
| `lib/features/routines/widgets/logs/log_edit_dialog.dart` | 95 | O diálogo de edição passa o `weightText` da série (que ele preserva) à validação cruzada (RF-20) | T-126 |
| `lib/features/routines/widgets/logs/log_edit_dialog.dart` | 33, 76, 92, 124, 127, 183, 234 | O diálogo de edição edita a carga em texto: com a unidade `texto` (RF-20) o campo numérico dá lugar ao `TextLoadField` (`lib/personal/text_load/`) com o menu das unidades ao lado; escolher `texto` derruba o peso e voltar a uma unidade numérica derruba o texto (só um dos dois é gravado), o texto editado substitui o da série e a validação passa pela `rowError` da tela do treino (texto vazio é barrado) | T-139 |
| `lib/features/routines/widgets/logs/exercises_expansion_card.dart` | 82 | O subtítulo da melhor série aceita a carga em texto (RF-20): a melhor série continua sendo a mais pesada (sem ordem entre textos) e, sem peso, o subtítulo mostra o texto em vez de «N/A texto»; a unidade `texto` deixa de aparecer como sufixo | T-139 |
| `lib/features/routines/providers/workout_logs_notifier.dart` | 61 | A chave de deduplicação das séries anteriores inclui o `weightText`: cargas em texto diferentes não se fundem (RF-20) | T-126 |
| `test/features/routines/providers/gym_state_test.dart` | 43, 1015, 1035 | Import do `WeightUnit` e testes do `logPlannedSet` com série anterior só com carga em texto (aceita) e vazia (recusada) | T-126 |
| `test/features/routines/widgets/gym_mode/log_page_test.dart` | 35, 286, 311 | Import do `WeightUnit` e testes do botão de salvar com série só com carga em texto (salva) e vazia (recusada) | T-126 |
| `test/features/measurements/providers/measurement_repository_test.dart` | 22, 143–169 | O teste «coalesces a burst of writes into one emission» espera as duas emissões explicitamente (`StreamIterator` + `tap` gravando cada emissão) em vez de dormir 50 ms e 400 ms de tempo real, que falharam sob carga na F2 (revisão P-4, R8). Ele afirma a emissão inicial e a rajada numa emissão só, com as cinco categorias; sem relógio, deixou de afirmar que a emissão inicial chega antes da janela de 200 ms do debounce e que nenhuma terceira emissão vem depois da rajada | T-147 |
| `lib/features/auth/widgets/auth_card.dart` | 19, 38 | Imports da hora da tentativa (`clock`) e dos textos do fork (`LoginFeedbackStrings`, de `lib/personal/l10n/`) | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 64–67 | Campo `_attempt`: a última tentativa de login — quando começou e com qual usuário e senha | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 68–70 | Campo `_loginAttemptCount`: quantas tentativas de login saíram desde que a tela abriu; com o número, duas falhas no mesmo segundo ainda diferem na tela | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 110–113 | Os controladores de usuário e de senha avisam `_forgetFailedAttempt`: editar um dos dois campos apaga a mensagem da tentativa anterior | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 163–179 | `_forgetFailedAttempt`: a mensagem de uma tentativa que falhou sai quando o usuário ou a senha deixa de ser o que foi tentado; só tocar no campo não é editar | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 182–190 | No login, o usuário vai ao servidor sem espaços no começo e no fim (a senha vai como foi digitada). O campo do usuário é corrigido antes de validar, senão o validador barraria o espaço e a tentativa nem sairia | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 195–209 | Ao começar uma tentativa, a mensagem da tentativa anterior some na hora. Só no login a tentativa fica guardada (hora, usuário e senha): a hora é de uma tentativa de login, não de cadastro | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 215–218 | A contagem sobe quando a tentativa de login passa na validação e vai sair; cadastro não conta | T-195 |
| `lib/features/auth/widgets/auth_card.dart` | 372–406 | Resultado da última tentativa de login: o número e a hora dela («Tentativa N · HH:MM:SS», hora local) antes do detalhe do servidor e, quando o fork sabe dizer o que aconteceu, a frase antes dessa linha — 400 com usuário e senha: «Usuário ou senha incorretos.»; 429: o servidor bloqueou o login depois de muitas tentativas erradas, esperar 30 minutos. O detalhe do servidor (a caixa do upstream ou a mensagem de rede) segue como estava | T-195 |

## Roteiro do rebase mensal

A atualização do upstream é mensal, com testes de contrato antes (spec v1.1 › RNF Atualizações). O alvo é a
**próxima tag estável** publicada no `upstream` — nunca `main`.

1. **Antes de subir:** suíte de contrato contra o wger de teste em Docker verde na base atual (escrita de
   rotina, leitura de logs, nenhum log órfão). Sem contrato verde, o rebase não começa.
2. **Fixar o alvo:** `git fetch upstream --tags` e escolher a última tag estável; registrar tag + commit aqui
   na tabela de versões abaixo.
3. **Rebase:** `git rebase --onto <nova-tag> 2.1.2 personal/main` (ou a tag-base vigente). Conflito em arquivo
   upstream = só o que está na tabela de pontos; se o upstream mexeu perto de um ponto, resolver marcado e
   atualizar a linha na tabela.
4. **Resolver os pontos:** conferir cada linha da tabela contra o novo código; ponto que o upstream apagou ou
   reescreveu vira entrada nova na tabela (linha atualizada) ou PR upstream.
5. **Rodar tudo:** `flutter test` e `flutter analyze`; de novo a suíte de contrato. Qualquer vermelho que não
   existia na base é regressão do rebase.
6. **Registrar:** atualizar este arquivo (tag-base, commit-base, tabela de pontos) e documentar a versão nova
   do servidor no mesmo commit; só então a branch volta a receber tickets.

### Versões-base

| Tag-base | Commit-base | Data do rebase |
| --- | --- | --- |
| `2.1.2` | `a88ba0e130401aae39094a35fa997ba611da6f35` | — (base do fork) |
