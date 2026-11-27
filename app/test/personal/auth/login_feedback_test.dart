/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';
import 'dart:convert';

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/core/network/secure_token_storage.dart';
import 'package:wger/features/auth/screens/auth_screen.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';

import '../../helpers/fake_auth_environment.dart';
import '../../helpers/fake_connectivity.dart';

/// O servidor de login na fronteira do HTTP: cada pedido ao login devolve a
/// próxima resposta enfileirada, e o corpo fica guardado em [loginBodies].
class _FakeAuthServer extends Fake implements http.Client {
  final _answers = <Completer<http.Response>>[];
  final loginBodies = <Map<String, dynamic>>[];
  bool _down = false;

  /// Põe o servidor fora do ar: todo pedido falha como uma conexão recusada.
  void goDown() => _down = true;

  /// Enfileira uma tentativa cuja resposta só chega quando o teste completar.
  Completer<http.Response> answerLater() {
    final completer = Completer<http.Response>();
    _answers.add(completer);
    return completer;
  }

  @override
  Future<http.Response> post(
    Uri url, {
    Map<String, String>? headers,
    Object? body,
    Encoding? encoding,
  }) {
    if (_down) {
      return Future.error(http.ClientException('SocketException: Connection refused'));
    }
    loginBodies.add(json.decode(body as String) as Map<String, dynamic>);
    return _answers.removeAt(0).future;
  }

  @override
  Future<http.Response> get(Uri url, {Map<String, String>? headers}) async {
    if (_down) {
      throw http.ClientException('SocketException: Connection refused');
    }
    // A versão do servidor: nova o bastante para o login seguir até o pedido.
    return http.Response('"99.99.99"', 200);
  }

  @override
  void close() {}
}

/// O cofre de tokens sem nada guardado: o app não tenta entrar sozinho.
class _NoTokenStorage extends Fake implements SecureTokenStorage {
  @override
  Future<String?> readRefreshToken() async => null;

  @override
  Future<void> writeRefreshToken(String token) async {}

  @override
  Future<void> deleteRefreshToken() async {}
}

void main() {
  installFakeConnectivity();
  installFakeAuthEnvironment();

  // Textos escritos à mão: o que a tela deve dizer, e não o que ela acontece
  // a mostrar.
  const wrongCredentialsPt = 'Usuário ou senha incorretos.';
  const lockedOutPt =
      'O servidor bloqueou o login depois de muitas tentativas erradas. '
      'Espere 30 minutos antes de tentar de novo.';
  // A mensagem de rede que o wger já tem (lib/l10n/app_pt.arb).
  const networkErrorPt = 'Não foi possível ligar ao servidor';

  late _FakeAuthServer server;

  // O relógio da tela: o teste o adianta de uma tentativa para a outra.
  late DateTime now;

  setUp(() {
    server = _FakeAuthServer();
    now = DateTime(2026, 11, 26, 14, 3, 5);
  });

  Widget screen(Locale locale) => ProviderScope(
    overrides: [
      authHttpClientProvider.overrideWithValue(server),
      secureTokenStorageProvider.overrideWithValue(_NoTokenStorage()),
    ],
    child: MaterialApp(
      localizationsDelegates: appLocalizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      locale: locale,
      home: const AuthScreen(),
    ),
  );

  /// Roda [body] na tela de login, com o relógio parado em [now].
  void onTheLoginScreen(
    String description, {
    Locale locale = const Locale('pt'),
    required Future<void> Function(WidgetTester tester) body,
  }) {
    testWidgets(description, (tester) async {
      tester.view.physicalSize = const Size(1080, 2400);
      tester.view.devicePixelRatio = 2.5;
      addTearDown(tester.view.reset);

      await withClock(Clock(() => now), () async {
        await tester.pumpWidget(screen(locale));
        await tester.pumpAndSettle();
        await body(tester);
      });
    });
  }

  http.Response wrongPassword() => http.Response(
    json.encode({
      'non_field_errors': ['Username or password unknown'],
    }),
    400,
  );

  http.Response lockout() => http.Response(
    json.encode({'detail': 'Too many failed login attempts. Try again later.'}),
    429,
  );

  http.Response usernameTaken() => http.Response(
    json.encode({
      'username': ['This field must be unique.'],
    }),
    400,
  );

  Future<void> typePassword(WidgetTester tester, String password) =>
      tester.enterText(find.byKey(const Key('inputPassword')), password);

  /// Aperta «Entrar»; a resposta [response] chega em seguida e a tela assenta.
  Future<void> attempt(WidgetTester tester, http.Response response) async {
    final answer = server.answerLater();
    await tester.tap(find.byKey(const Key('actionButton')));
    await tester.pump();
    answer.complete(response);
    await tester.pumpAndSettle();
  }

  /// O que está escrito na tela, para comparar uma tentativa com a outra.
  List<String> textsOnScreen(WidgetTester tester) =>
      tester.widgetList<Text>(find.byType(Text)).map((text) => text.data).nonNulls.toList();

  /// A tela não mostra mais resultado de tentativa alguma: nem a frase do
  /// fork, nem a hora, nem o detalhe do servidor.
  void expectNoFailureMessage() {
    expect(find.text(wrongCredentialsPt), findsNothing);
    expect(find.textContaining('14:03:05'), findsNothing);
    expect(find.textContaining('Username or password unknown'), findsNothing);
  }

  onTheLoginScreen(
    'a_second_wrong_password_shows_a_new_attempt_time',
    body:
        (
          tester,
        ) async {
          await typePassword(tester, 'senha errada');

          await attempt(tester, wrongPassword());
          final afterFirstAttempt = textsOnScreen(tester);

          now = now.add(const Duration(seconds: 36));
          await attempt(tester, wrongPassword());

          // A tela muda de uma tentativa para a outra: é assim que se vê que a
          // segunda foi considerada.
          expect(
            textsOnScreen(tester),
            isNot(afterFirstAttempt),
            reason: 'a segunda falha deixa a tela igual à da primeira',
          );
          expect(afterFirstAttempt, containsAll([wrongCredentialsPt, 'Tentativa 1 · 14:03:05']));
          expect(find.text(wrongCredentialsPt), findsOneWidget);
          expect(find.text('Tentativa 2 · 14:03:41'), findsOneWidget);
          expect(find.textContaining('14:03:05'), findsNothing);
        },
  );

  onTheLoginScreen(
    'two_failures_within_the_same_second_leave_different_screens',
    body: (tester) async {
      await typePassword(tester, 'senha errada');

      await attempt(tester, wrongPassword());
      final afterFirstAttempt = textsOnScreen(tester);

      now = now.add(const Duration(milliseconds: 100));
      await attempt(tester, wrongPassword());

      // A hora é a mesma até o segundo: quem diz que a segunda falha é outra é
      // o número da tentativa.
      expect(
        textsOnScreen(tester),
        isNot(afterFirstAttempt),
        reason: 'a segunda falha deixa a tela igual à da primeira',
      );
      expect(afterFirstAttempt, contains('Tentativa 1 · 14:03:05'));
      expect(find.text('Tentativa 2 · 14:03:05'), findsOneWidget);
    },
  );

  onTheLoginScreen(
    'the_previous_error_disappears_while_the_new_attempt_runs',
    body:
        (
          tester,
        ) async {
          await typePassword(tester, 'senha errada');
          await attempt(tester, wrongPassword());
          expect(find.textContaining('Username or password unknown'), findsOneWidget);

          now = now.add(const Duration(seconds: 36));
          final answer = server.answerLater();
          await tester.tap(find.byKey(const Key('actionButton')));
          await tester.pump();

          // Enquanto a resposta não chega, a mensagem da tentativa anterior já saiu.
          expect(find.textContaining('Username or password unknown'), findsNothing);
          expect(find.text(wrongCredentialsPt), findsNothing);
          expect(find.textContaining('14:03:05'), findsNothing);

          // O botão mostra o progresso e não aceita outro toque.
          expect(find.byType(CircularProgressIndicator), findsOneWidget);
          await tester.tap(find.byKey(const Key('actionButton')));
          await tester.pump();
          expect(server.loginBodies, hasLength(2));

          answer.complete(wrongPassword());
          await tester.pumpAndSettle();
          expect(find.byType(CircularProgressIndicator), findsNothing);
          expect(find.text('Tentativa 2 · 14:03:41'), findsOneWidget);
        },
  );

  onTheLoginScreen(
    'a_lockout_429_shows_the_wait_message_not_the_wrong_password_one',
    body:
        (
          tester,
        ) async {
          await typePassword(tester, 'senha errada');
          await attempt(tester, lockout());

          expect(find.text(lockedOutPt), findsOneWidget);
          expect(find.text('Tentativa 1 · 14:03:05'), findsOneWidget);
          expect(find.text(wrongCredentialsPt), findsNothing);
        },
  );

  onTheLoginScreen(
    'an_unreachable_server_shows_the_network_message_with_the_attempt_time',
    body:
        (
          tester,
        ) async {
          await typePassword(tester, 'senha errada');
          server.goDown();
          await tester.tap(find.byKey(const Key('actionButton')));
          await tester.pumpAndSettle();

          expect(find.text(networkErrorPt), findsOneWidget);
          expect(find.text('Tentativa 1 · 14:03:05'), findsOneWidget);
        },
  );

  onTheLoginScreen(
    'in_english_the_failed_attempt_keeps_the_server_messages_and_gains_the_time',
    locale: const Locale('en'),
    body: (tester) async {
      await typePassword(tester, 'wrong password');
      await attempt(tester, wrongPassword());

      expect(find.text('Wrong username or password.'), findsOneWidget);
      expect(find.text('Attempt 1 · 14:03:05'), findsOneWidget);
      expect(find.textContaining('Username or password unknown'), findsOneWidget);
    },
  );

  onTheLoginScreen(
    'editing_a_field_clears_the_old_error',
    body: (tester) async {
      await typePassword(tester, 'senha errada');
      await attempt(tester, wrongPassword());
      expect(find.text(wrongCredentialsPt), findsOneWidget);

      // Só tocar no campo não é editar: a mensagem fica até o texto mudar.
      await tester.tap(find.byKey(const Key('inputUsername')));
      await tester.pump();
      expect(find.text(wrongCredentialsPt), findsOneWidget);

      await tester.enterText(find.byKey(const Key('inputUsername')), 'outro');
      await tester.pump();
      expectNoFailureMessage();

      await attempt(tester, wrongPassword());
      expect(find.text(wrongCredentialsPt), findsOneWidget);

      await typePassword(tester, 'outra senha');
      await tester.pump();
      expectNoFailureMessage();
    },
  );

  onTheLoginScreen(
    'the_username_is_sent_without_surrounding_spaces_and_the_password_untouched',
    body: (tester) async {
      // Um espaço nas pontas do usuário só chega ao campo por uma escrita que
      // não passa pelo teclado: o teclado e o preenchimento automático já saem
      // sem espaço, pelo formatador do wger. É o caso do preenchimento de
      // depuração, que escreve direto no controlador.
      final usernameField = tester.widget<TextFormField>(find.byKey(const Key('inputUsername')));
      usernameField.controller!.text = '  lucas  ';
      await tester.pump();
      await typePassword(tester, '  minha senha  ');

      await attempt(tester, wrongPassword());

      expect(server.loginBodies, hasLength(1));
      expect(server.loginBodies.single, {'username': 'lucas', 'password': '  minha senha  '});
      expect(find.text('lucas'), findsOneWidget);

      // A tentativa guardada é a do usuário corrigido: depois da falha, tocar
      // no campo não apaga a mensagem.
      await tester.tap(find.byKey(const Key('inputUsername')));
      await tester.pump();
      expect(find.text(wrongCredentialsPt), findsOneWidget);
    },
  );

  onTheLoginScreen(
    'a_failed_registration_carries_no_login_attempt_time_after_switching_to_login',
    body: (tester) async {
      await tester.tap(find.byKey(const Key('toggleActionButton')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('inputUsername')), TESTSERVER_USER_NAME);
      await tester.enterText(find.byKey(const Key('inputEmail')), 'user@example.com');
      await typePassword(tester, TESTSERVER_PASSWORD);
      await tester.enterText(find.byKey(const Key('inputPassword2')), TESTSERVER_PASSWORD);

      await attempt(tester, usernameTaken());
      expect(find.textContaining('This field must be unique.'), findsOneWidget);

      // De volta ao login com o mesmo usuário e a mesma senha — os do
      // preenchimento de depuração —, o erro do cadastro continua na tela...
      await tester.tap(find.byKey(const Key('toggleActionButton')));
      await tester.pumpAndSettle();
      expect(find.textContaining('This field must be unique.'), findsOneWidget);

      // ... mas não é resultado de tentativa de login: não ganha a hora.
      expect(find.textContaining('14:03:05'), findsNothing);
    },
  );
}
