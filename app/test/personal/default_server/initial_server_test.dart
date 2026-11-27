/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/network/auth_notifier.dart';
import 'package:wger/core/shared_preferences.dart';

import '../../helpers/fake_auth_environment.dart';

void main() {
  // AuthNotifier.getServerUrlFromPrefs reads SharedPreferencesAsync; the fake
  // environment swaps the platform store for an in-memory one and clears it
  // before every test.
  TestWidgetsFlutterBinding.ensureInitialized();
  installFakeAuthEnvironment();

  group('initialLoginServer', () {
    test('debug build uses the test server, even with a value from the build', () {
      expect(
        initialLoginServer(debugMode: true, definedServer: 'https://exemplo.test'),
        DEFAULT_SERVER_TEST,
      );
    });

    test('release with a valid https value uses it', () {
      expect(
        initialLoginServer(debugMode: false, definedServer: 'https://exemplo.test'),
        'https://exemplo.test',
      );
    });

    test('release keeps a port when the MagicDNS name carries one', () {
      expect(
        initialLoginServer(debugMode: false, definedServer: 'https://exemplo.test:8443'),
        'https://exemplo.test:8443',
      );
    });

    test('trailing slash is removed', () {
      expect(
        initialLoginServer(debugMode: false, definedServer: 'https://exemplo.test/'),
        'https://exemplo.test',
      );
    });

    test('surrounding whitespace is ignored before the slash is removed', () {
      expect(
        initialLoginServer(debugMode: false, definedServer: ' https://exemplo.test/ '),
        'https://exemplo.test',
      );
    });

    test('empty value (build without --dart-define) falls back to wger.de', () {
      expect(initialLoginServer(debugMode: false, definedServer: ''), DEFAULT_SERVER_PROD);
    });

    test('the environment default without --dart-define reads as empty', () {
      // `flutter test` runs without --dart-define, so the compile-time
      // constant reads as '' here and release falls back to wger.de.
      expect(initialLoginServer(debugMode: false), DEFAULT_SERVER_PROD);
    });

    test('http, missing scheme or missing host fall back to wger.de', () {
      expect(
        initialLoginServer(debugMode: false, definedServer: 'http://exemplo.test'),
        DEFAULT_SERVER_PROD,
      );
      expect(
        initialLoginServer(debugMode: false, definedServer: 'exemplo.test'),
        DEFAULT_SERVER_PROD,
      );
      expect(
        initialLoginServer(debugMode: false, definedServer: 'https://'),
        DEFAULT_SERVER_PROD,
      );
    });
  });

  group('getServerUrlFromPrefs', () {
    test('a saved server wins over the build default', () async {
      await PreferenceHelper.asyncPref.setString(
        PREFS_LAST_SERVER,
        jsonEncode({'serverUrl': 'https://salvo.example'}),
      );

      expect(await AuthNotifier.getServerUrlFromPrefs(), 'https://salvo.example');
    });
  });
}
