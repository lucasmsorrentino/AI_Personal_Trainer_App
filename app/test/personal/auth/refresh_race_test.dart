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
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:shared_preferences_platform_interface/types.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/network/auth_http_client.dart';
import 'package:wger/core/network/auth_notifier.dart';
import 'package:wger/core/network/auth_state.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/core/network/secure_token_storage.dart';
import 'package:wger/core/shared_preferences.dart';

import '../../helpers/fake_auth_environment.dart';
import '../../helpers/fake_connectivity.dart';

const _serverUrl = 'https://wger.example';

/// Um JWT de acesso com vida de 5 minutos; [n] o distingue dos outros.
String _accessJwt(String n) {
  String enc(Map<String, dynamic> m) =>
      base64Url.encode(utf8.encode(jsonEncode(m))).replaceAll('=', '');
  final iat = DateTime.now().millisecondsSinceEpoch ~/ 1000;
  return '${enc({'alg': 'HS256', 'typ': 'JWT'})}.'
      '${enc({'sub': '1', 'iat': iat, 'exp': iat + 300, 'n': n})}.sig';
}

/// O cofre do celular (disco): um refresh guardado, lido e escrito por quem
/// estiver com ele, como o `flutter_secure_storage` de verdade.
class _PhoneVault implements SecureTokenStorage {
  String? refresh;

  _PhoneVault(this.refresh);

  @override
  Future<void> deleteRefreshToken() async => refresh = null;

  @override
  Future<String?> readRefreshToken() async => refresh;

  @override
  Future<void> writeRefreshToken(String token) async => refresh = token;
}

/// O disco do celular (shared preferences) em memória, com um gancho que roda
/// logo depois de uma leitura da chave [hookKey]: o valor devolvido é o de
/// antes do gancho.
final class _PhoneDisk extends InMemorySharedPreferencesAsync {
  _PhoneDisk() : super.empty();

  String? hookKey;
  Future<void> Function()? afterRead;

  @override
  Future<String?> getString(String key, SharedPreferencesOptions options) async {
    final value = await super.getString(key, options);
    final hook = afterRead;
    if (key == hookKey && hook != null) {
      afterRead = null;
      await hook();
    }
    return value;
  }
}

/// O allauth na fronteira do HTTP, com refresh rotativo: cada refresh vale
/// uma vez; o que já girou volta 400. O acesso é um JWT sem estado: vale
/// até expirar, e [expire] o expira no servidor antes da hora do celular.
class _AllauthServer extends http.BaseClient {
  String validRefresh;
  final _validAccess = <String>{};
  int _rotations = 0;

  /// Cada pedido de renovação, como o nginx registrou: status e refresh enviado.
  final refreshLog = <String>[];

  /// Segura um pedido antes de o servidor responder.
  Future<void> Function(http.BaseRequest request)? hold;

  /// Roda no servidor antes de ele recusar um refresh com 400.
  Future<void> Function()? beforeRejecting;

  /// Renovações (contadas a partir de 1) que o servidor gira, mas cuja
  /// resposta nunca chega ao celular: a conexão cai depois do 200.
  final lostResponses = <int>{};
  int _refreshPosts = 0;

  /// O acesso do último pedido autenticado que chegou ao servidor.
  String? lastBearer;

  _AllauthServer({required this.validRefresh, required String access}) {
    _validAccess.add(access);
  }

  void expire(String access) => _validAccess.remove(access);

  /// Um acesso que outro dono da sessão recebeu deste servidor.
  void accept(String access) => _validAccess.add(access);

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    await hold?.call(request);
    final path = request.url.path;
    if (path.endsWith('/tokens/refresh')) {
      final sent = (json.decode((request as http.Request).body) as Map)['refresh_token'];
      _refreshPosts++;
      if (sent == validRefresh) {
        _rotations++;
        validRefresh = 'refresh-$_rotations';
        final access = _accessJwt('$_rotations');
        _validAccess.add(access);
        refreshLog.add('200 $sent');
        if (lostResponses.contains(_refreshPosts)) {
          throw http.ClientException('Connection closed before full header was received');
        }
        return _json(200, {
          'status': 200,
          'data': {'access_token': access, 'refresh_token': validRefresh},
          'meta': {'is_authenticated': true},
        });
      }
      await beforeRejecting?.call();
      refreshLog.add('400 $sent');
      return _json(400, {
        'status': 400,
        'errors': [
          {'message': 'Invalid token.', 'code': 'invalid_token'},
        ],
      });
    }
    if (path.endsWith('/version/')) {
      return _json(200, '99.99.99');
    }
    if (path.endsWith('/min-app-version/')) {
      return _json(200, '0.0.1');
    }
    if (path.endsWith('/probes/liveness')) {
      return _json(200, {'ok': true});
    }
    final bearer = request.headers['authorization']?.replaceFirst('Bearer ', '');
    lastBearer = bearer;
    if (_validAccess.contains(bearer)) {
      if (path.endsWith('/powersync-token')) {
        return _json(200, {'token': 'ps', 'powersync_url': 'https://powersync.example'});
      }
      return _json(200, {'count': 0, 'results': <Object>[]});
    }
    return _json(403, {
      'detail': 'Given token not valid for any token type',
      'code': 'token_not_valid',
    });
  }

  http.StreamedResponse _json(int status, Object body) =>
      http.StreamedResponse(Stream.value(utf8.encode(json.encode(body))), status);
}

void main() {
  installFakeAuthEnvironment();
  installFakeConnectivity();
  final disk = _PhoneDisk();
  SharedPreferencesAsyncPlatform.instance = disk;
  setUp(() {
    disk
      ..hookKey = null
      ..afterRead = null;
  });

  final routines = Uri.parse('$_serverUrl/api/v2/routine/');

  /// O celular com a sessão guardada: [access] no prefs, válido por mais
  /// [validFor] no relógio do celular; [everSynced] diz se já sincronizou.
  Future<void> savedSession({
    required String access,
    Duration validFor = const Duration(minutes: 4),
    bool everSynced = true,
  }) async {
    final prefs = PreferenceHelper.asyncPref;
    await prefs.setString(PREFS_ACCESS_TOKEN, access);
    await prefs.setInt(
      PREFS_ACCESS_EXPIRES_AT,
      DateTime.now().add(validFor).millisecondsSinceEpoch,
    );
    await prefs.setString(PREFS_SERVER_URL, _serverUrl);
    await prefs.setBool(PREFS_HAS_EVER_SYNCED, everSynced);
  }

  /// O app sobre o servidor e o cofre dados, ainda abrindo.
  ProviderContainer startApp(_AllauthServer server, _PhoneVault vault) {
    final container = ProviderContainer(
      overrides: [
        authHttpClientProvider.overrideWithValue(server),
        secureTokenStorageProvider.overrideWithValue(vault),
      ],
    );
    addTearDown(container.dispose);
    return container;
  }

  /// Abre o app com o servidor e o cofre dados e espera a revalidação em
  /// segundo plano terminar.
  Future<ProviderContainer> openApp(_AllauthServer server, _PhoneVault vault) async {
    final container = startApp(server, vault);
    await container.read(authProvider.future);
    await container.read(authProvider.notifier).revalidationDone;
    return container;
  }

  AuthState auth(ProviderContainer c) => c.read(authProvider).requireValue;

  String? accessOf(ProviderContainer c) => auth(c).credential?.accessToken;

  test('concurrent_refreshes_send_one_request', () async {
    // Dois donos da mesma sessão (o mesmo cofre) pedem a renovação juntos.
    final a0 = _accessJwt('0');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-0', access: a0);
    final vault = _PhoneVault('refresh-0');
    final first = await openApp(server, vault);
    final second = await openApp(server, vault);
    server.expire(a0);

    await Future.wait([
      first.read(authProvider.notifier).refreshAccessToken(),
      second.read(authProvider.notifier).refreshAccessToken(),
      first.read(authProvider.notifier).refreshAccessToken(),
    ]);

    expect(server.refreshLog, ['200 refresh-0']);
    expect(auth(first).status, AuthStatus.loggedIn);
    expect(auth(second).status, AuthStatus.loggedIn);
    expect(accessOf(second), accessOf(first));
    expect(vault.refresh, 'refresh-1');
  });

  test('a_refusal_that_lands_after_the_refresh_does_not_rotate_again', () async {
    // O caminho de 26/11/2026: três pedidos saem com o acesso velho; a
    // recusa do primeiro renova o par, e as outras duas chegam logo depois
    // que a renovação terminou.
    final a0 = _accessJwt('0');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-0', access: a0);
    final vault = _PhoneVault('refresh-0');
    final app = await openApp(server, vault);
    server.expire(a0);

    final gates = [Completer<void>(), Completer<void>(), Completer<void>()];
    var arrived = 0;
    server.hold = (request) async {
      if (request.url.path == routines.path && request.headers['authorization'] == 'Bearer $a0') {
        await gates[arrived++].future;
      }
    };
    final client = app.read(authenticatedHttpClientProvider);
    final responses = [for (var i = 0; i < 3; i++) client.get(routines)];
    await pumpEventQueue();
    for (final gate in gates) {
      gate.complete();
      await pumpEventQueue();
    }

    expect((await Future.wait(responses)).map((r) => r.statusCode), [200, 200, 200]);
    expect(server.refreshLog, ['200 refresh-0']);
    expect(auth(app).status, AuthStatus.loggedIn);
    expect(vault.refresh, 'refresh-1');
  });

  test('a_400_after_another_refresh_rotated_the_token_keeps_the_session', () async {
    // A sequência do nginx: 200, 200, 400 no mesmo segundo. Este app envia o
    // refresh-1; enquanto o pedido viaja, outra renovação dona do mesmo cofre
    // gira o refresh-1 e grava o par novo. O servidor então recusa o
    // refresh-1 deste app com 400.
    final a0 = _accessJwt('0');
    final a2 = _accessJwt('2');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-2', access: a0)
      ..refreshLog.addAll(['200 refresh-0', '200 refresh-1']);
    final vault = _PhoneVault('refresh-1');
    final app = await openApp(server, vault);
    server.beforeRejecting = () async {
      vault.refresh = 'refresh-2';
      await PreferenceHelper.asyncPref.setString(PREFS_ACCESS_TOKEN, a2);
    };

    await app.read(authProvider.notifier).refreshAccessToken();

    expect(server.refreshLog, ['200 refresh-0', '200 refresh-1', '400 refresh-1']);
    expect(auth(app).status, AuthStatus.loggedIn);
    expect(auth(app).sessionExpired, isFalse);
    expect(accessOf(app), a2);
    expect(vault.refresh, 'refresh-2');
  });

  test('a_400_with_the_stored_token_unchanged_still_clears_the_session', () async {
    // Recusa de verdade: o refresh guardado é o mesmo que foi enviado.
    final a0 = _accessJwt('0');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-9', access: a0);
    final vault = _PhoneVault('refresh-0');
    final app = await openApp(server, vault);

    await app.read(authProvider.notifier).refreshAccessToken();

    expect(server.refreshLog, ['400 refresh-0']);
    expect(auth(app).status, AuthStatus.loggedOut);
    expect(auth(app).sessionExpired, isTrue);
    expect(vault.refresh, isNull);
    // A sessão cai, os dados do celular ficam.
    expect(await PreferenceHelper.asyncPref.getBool(PREFS_HAS_EVER_SYNCED), isTrue);
  });

  test('the_production_200_200_400_sequence_keeps_the_session', () async {
    // O nginx de 26/11/2026 13:28:29 UTC: refresh 200, refresh 200, refresh
    // 400, e a sessão caiu. Três pedidos saem com o acesso velho e as recusas
    // chegam uma depois da outra. Se a recusa atrasada gira o par de novo, a
    // resposta dessa segunda rotação pode não chegar ao celular (a conexão
    // cai depois do 200), e a terceira recusa manda o refresh que o servidor
    // acabou de girar: 400 e logout. Uma recusa do acesso velho não pode
    // gerar outra rotação.
    final a0 = _accessJwt('0');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-0', access: a0)..lostResponses.add(2);
    final vault = _PhoneVault('refresh-0');
    final app = await openApp(server, vault);
    server.expire(a0);

    final gates = [Completer<void>(), Completer<void>(), Completer<void>()];
    var arrived = 0;
    server.hold = (request) async {
      if (request.url.path == routines.path && request.headers['authorization'] == 'Bearer $a0') {
        await gates[arrived++].future;
      }
    };
    final client = app.read(authenticatedHttpClientProvider);
    final responses = [for (var i = 0; i < 3; i++) client.get(routines)];
    await pumpEventQueue();
    for (final gate in gates) {
      gate.complete();
      await pumpEventQueue();
    }
    final statuses = (await Future.wait(responses)).map((r) => r.statusCode).toList();

    expect(server.refreshLog, ['200 refresh-0']);
    expect(statuses, [200, 200, 200]);
    expect(auth(app).status, AuthStatus.loggedIn);
    expect(vault.refresh, 'refresh-1');
  });

  test('a_refusal_of_the_renewed_access_still_renews', () async {
    // O acesso que acabou de sair de uma renovação também pode ser recusado
    // (o servidor o expira antes da hora do celular): o refresh guardado
    // ainda vale, então o app gira de novo, sem esperar janela de tempo.
    final a0 = _accessJwt('0');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-0', access: a0);
    final vault = _PhoneVault('refresh-0');
    final app = await openApp(server, vault);
    final client = app.read(authenticatedHttpClientProvider);

    server.expire(a0);
    final first = await client.get(routines);
    server.expire(accessOf(app)!);
    final second = await client.get(routines);

    expect(server.refreshLog, ['200 refresh-0', '200 refresh-1']);
    expect([first.statusCode, second.statusCode], [200, 200]);
    expect(auth(app).status, AuthStatus.loggedIn);
    expect(vault.refresh, 'refresh-2');
  });

  test('a_refusal_of_the_old_access_after_a_slow_request_does_not_rotate_again', () async {
    // Um pedido saiu com o acesso velho e ficou 31 s na rede; quando a recusa
    // chega, o par já foi girado por outra recusa. A credencial enviada, e não
    // o relógio, diz que este pedido não precisa de outra rotação.
    var now = DateTime.now();
    await withClock(Clock(() => now), () async {
      final a0 = _accessJwt('0');
      await savedSession(access: a0);
      final server = _AllauthServer(validRefresh: 'refresh-0', access: a0);
      final vault = _PhoneVault('refresh-0');
      final app = await openApp(server, vault);
      server.expire(a0);

      final slow = Completer<void>();
      var arrived = 0;
      server.hold = (request) async {
        if (request.url.path == routines.path &&
            request.headers['authorization'] == 'Bearer $a0' &&
            arrived++ == 1) {
          await slow.future;
        }
      };
      final client = app.read(authenticatedHttpClientProvider);
      final fast = client.get(routines);
      final late = client.get(routines);
      expect((await fast).statusCode, 200);

      now = now.add(const Duration(seconds: 31));
      slow.complete();

      expect((await late).statusCode, 200);
      expect(server.refreshLog, ['200 refresh-0']);
      expect(vault.refresh, 'refresh-1');
    });
  });

  test('two_first_opens_together_send_one_refresh', () async {
    // Duas instâncias abrem juntas uma sessão que nunca sincronizou, com o
    // acesso vencido: o login automático renova antes da primeira consulta,
    // e as duas renovações passam pela mesma coordenação.
    final a0 = _accessJwt('0');
    await savedSession(access: a0, validFor: const Duration(minutes: -1), everSynced: false);
    final server = _AllauthServer(validRefresh: 'refresh-0', access: a0);
    final vault = _PhoneVault('refresh-0');
    final first = startApp(server, vault);
    final second = startApp(server, vault);

    await Future.wait([first.read(authProvider.future), second.read(authProvider.future)]);

    expect(server.refreshLog, ['200 refresh-0']);
    expect(auth(first).status, AuthStatus.loggedIn);
    expect(auth(second).status, AuthStatus.loggedIn);
    expect(accessOf(second), accessOf(first));
    expect(vault.refresh, 'refresh-1');
  });

  test('after_a_400_for_a_rotated_refresh_a_request_goes_out_with_the_new_access', () async {
    // Outro dono da sessão girou o refresh-0 enquanto este pedido viajava e
    // gravou o par novo; o 400 não derruba a sessão, e o pedido recusado é
    // repetido com o acesso novo.
    final a0 = _accessJwt('0');
    final a1 = _accessJwt('1');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-1', access: a0);
    final vault = _PhoneVault('refresh-0');
    final app = await openApp(server, vault);
    server
      ..expire(a0)
      ..accept(a1)
      ..beforeRejecting = () async {
        vault.refresh = 'refresh-1';
        await PreferenceHelper.asyncPref.setString(PREFS_ACCESS_TOKEN, a1);
      };

    final response = await app.read(authenticatedHttpClientProvider).get(routines);

    expect(server.refreshLog, ['400 refresh-0']);
    expect(response.statusCode, 200);
    expect(server.lastBearer, a1);
    expect(auth(app).status, AuthStatus.loggedIn);
    expect(accessOf(app), a1);
  });

  test('a_session_that_ends_while_the_newer_pair_is_read_stays_ended', () async {
    // Depois do 400 de um refresh já girado, o app lê o par mais novo do
    // disco; se a sessão acaba durante essa leitura, o par lido é de uma
    // sessão que não existe mais e não pode trazê-la de volta.
    final a0 = _accessJwt('0');
    final a1 = _accessJwt('1');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-1', access: a0);
    final vault = _PhoneVault('refresh-0');
    final app = await openApp(server, vault);
    server.beforeRejecting = () async {
      vault.refresh = 'refresh-1';
      await PreferenceHelper.asyncPref.setString(PREFS_ACCESS_TOKEN, a1);
      disk
        ..hookKey = PREFS_SERVER_URL
        ..afterRead = () => app.read(authProvider.notifier).clearSessionOnly();
    };

    await app.read(authProvider.notifier).refreshAccessToken();

    expect(server.refreshLog, ['400 refresh-0']);
    expect(auth(app).status, AuthStatus.loggedOut);
    expect(auth(app).credential, isNull);
  });

  test('a_400_after_a_rotation_without_a_newer_access_does_not_keep_the_refused_access', () async {
    // O refresh guardado mudou durante o pedido, mas o disco não traz um
    // acesso novo para esta sessão: o app não fica logado com o acesso que
    // já tinha, preso a um refresh recusado.
    final a0 = _accessJwt('0');
    await savedSession(access: a0);
    final server = _AllauthServer(validRefresh: 'refresh-9', access: a0);
    final vault = _PhoneVault('refresh-0');
    final app = await openApp(server, vault);
    server.beforeRejecting = () async => vault.refresh = 'refresh-x';

    await app.read(authProvider.notifier).refreshAccessToken();

    expect(server.refreshLog, ['400 refresh-0']);
    expect(auth(app).status, AuthStatus.loggedOut);
    expect(auth(app).sessionExpired, isTrue);
    expect(await PreferenceHelper.asyncPref.getBool(PREFS_HAS_EVER_SYNCED), isTrue);
  });
}
