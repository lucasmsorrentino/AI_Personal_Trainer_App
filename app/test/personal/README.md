# `test/personal/` · testes do código novo do fork

Testes **só** do código em [`lib/personal/`](../../lib/personal/) — nada de upstream. A estrutura de pastas
espelha a de lá, e o nome do arquivo é o do código testado + `_test.dart`.

Exceção: [`session_feedback/`](session_feedback/) prova, na costura do widget, o ponto `// PERSONAL:` que o
fork mantém no `SessionForm` do upstream (`lib/features/routines/widgets/forms/session.dart`): o campo de
notas da sessão apresentado como feedback para o Personal de IA.

Exceção: [`text_load/model/`](text_load/model/) prova, na costura do repositório e do formulário, os pontos
`// PERSONAL:` que o fork mantém em código de origem: a classe `Log` e o validador
(`lib/features/routines/models/log.dart`, `lib/features/routines/validators.dart`) e a tabela local das
séries (`lib/database/powersync/tables/routines.dart`) — a carga em texto (RF-20) que a série guarda,
sincroniza e mostra.

Exceção: [`auth/`](auth/) prova, na costura da tela de login, o ponto `// PERSONAL:` que o fork mantém no
`AuthCard` do upstream (`lib/features/auth/widgets/auth_card.dart`): o resultado de cada tentativa — o número
e a hora dela (que diferem mesmo entre duas falhas no mesmo segundo), a frase do fork para senha errada e para o
bloqueio do servidor, a mensagem que some ao começar outra tentativa ou ao editar, e o usuário que vai ao
servidor sem espaços nas pontas.

Ali também mora o `refresh_race_test.dart`, que prova, na costura do `AuthNotifier` e do
`authenticatedHttpClientProvider`, com o allauth falso na fronteira do HTTP, um cofre de celular e um disco em
memória, os pontos `// PERSONAL:` da renovação do acesso (`lib/core/network/auth_notifier.dart` e
`auth_http_client.dart`). A sequência de produção de 26/11/2026 (refresh 200, 200, 400 e a sessão perdida) sai da
recusa atrasada de um pedido que levou o acesso velho; o teste a reproduz pelo HTTP e prova que ela não gira o
refresh de novo. A renovação decide pelo acesso que o pedido recusado levou, e não pelo relógio: a recusa de um
acesso já substituído reaproveita o par guardado, a do acesso atual gira. Renovações juntas — de outra
instância, ou do login automático de duas aberturas da mesma sessão — geram um só pedido por rotação. Um 400
para um refresh que outra renovação já girou mantém a sessão com o par mais novo e o pedido sai de novo com o
acesso novo; se a sessão acaba durante essa leitura, ela não volta, e sem um acesso novo guardado a recusa vale.
A recusa de verdade ainda encerra a sessão, com os dados do celular guardados.

As convenções de teste do upstream valem aqui dentro também: veja `AGENTS.md` › Tests (provar que o teste pode
falhar, um arquivo por código-fonte, widget tests com tamanho próprio, etc.). As regras do projeto estão no
[`CLAUDE.md`](../../CLAUDE.md).
