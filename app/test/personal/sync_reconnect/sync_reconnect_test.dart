/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:connectivity_plus_platform_interface/connectivity_plus_platform_interface.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';
import 'package:wger/core/network/network_provider.dart';

/// Connectivity the test drives: [current] is what `checkConnectivity()`
/// answers, [emit] pushes a change event like the platform does.
class _FakeConnectivity extends ConnectivityPlatform with MockPlatformInterfaceMixin {
  List<ConnectivityResult> current = [ConnectivityResult.wifi];
  final _controller = StreamController<List<ConnectivityResult>>.broadcast();

  @override
  Future<List<ConnectivityResult>> checkConnectivity() async => current;

  @override
  Stream<List<ConnectivityResult>> get onConnectivityChanged => _controller.stream;

  void emit(List<ConnectivityResult> results) {
    current = results;
    _controller.add(results);
  }

  void dispose() => _controller.close();
}

/// What the sync client was asked to do, in order.
final _requests = <String>[];

/// Stands in for `powerSyncInstanceProvider`: a kept-alive future provider
/// that opens the database first and then gates the sync connection on the
/// network adapter. `PowerSyncDatabase` is a `base` class and cannot be
/// faked, so the requests are recorded instead of sent.
final _syncHostProvider = FutureProvider<void>((ref) async {
  // Opening the database is asynchronous; the listener is set up after it.
  await Future<void>.delayed(Duration.zero);

  void syncConnection(bool hasAdapter) => _requests.add(hasAdapter ? 'connect' : 'disconnect');

  syncConnection(ref.read(networkAdapterAvailableProvider));
  listenNetworkAdapter(ref, syncConnection);
});

void main() {
  late _FakeConnectivity connectivity;
  late ProviderContainer container;

  setUp(() {
    _requests.clear();
    connectivity = _FakeConnectivity();
    ConnectivityPlatform.instance = connectivity;
    container = ProviderContainer.test();
  });

  tearDown(() => connectivity.dispose());

  /// App opened in airplane mode: the platform reports no adapter, and the
  /// sync host is built afterwards, so its first request is a disconnect.
  /// Returns the subscription of the screen that watches the sync state (the
  /// dashboard's sync indicator).
  Future<ProviderSubscription<AsyncValue<void>>> coldStartOffline() async {
    connectivity.current = [ConnectivityResult.none];
    container.read(connectivityStateProvider);
    await pumpEventQueue();

    final screen = container.listen(_syncHostProvider, (_, _) {});
    await container.read(_syncHostProvider.future);
    expect(_requests, ['disconnect']);
    return screen;
  }

  group('a cold start offline', () {
    test('reconnects when the network comes back while another screen covers the sync '
        'indicator', () async {
      final screen = await coldStartOffline();
      // The gym mode route covers the dashboard: Riverpod pauses the
      // widget's subscription, and nothing else watches the sync host.
      screen.pause();

      connectivity.emit([ConnectivityResult.wifi]);
      await pumpEventQueue();

      expect(_requests, ['disconnect', 'connect']);
    });

    test('reconnects when nothing watches the sync host at all', () async {
      final screen = await coldStartOffline();
      // Only `ref.read` callers left, like the Drift database wrapper.
      screen.close();

      connectivity.emit([ConnectivityResult.mobile]);
      await pumpEventQueue();

      expect(_requests, ['disconnect', 'connect']);
    });

    test('reconnects while the sync indicator is on screen', () async {
      // Guard: the path that already worked must keep working.
      await coldStartOffline();

      connectivity.emit([ConnectivityResult.wifi]);
      await pumpEventQueue();

      expect(_requests, ['disconnect', 'connect']);
    });

    test('uncovering the sync indicator afterwards does not connect a second time', () async {
      final screen = await coldStartOffline();
      screen.pause();
      connectivity.emit([ConnectivityResult.wifi]);
      await pumpEventQueue();

      // Back to the dashboard.
      screen.resume();
      await pumpEventQueue();

      expect(_requests, ['disconnect', 'connect']);
    });
  });

  group('while the sync indicator is covered', () {
    test('an adapter loss disconnects and its return reconnects', () async {
      connectivity.current = [ConnectivityResult.wifi];
      final screen = container.listen(_syncHostProvider, (_, _) {});
      await container.read(_syncHostProvider.future);
      await pumpEventQueue();
      expect(_requests, ['connect']);
      screen.pause();

      connectivity.emit([ConnectivityResult.none]);
      await pumpEventQueue();
      connectivity.emit([ConnectivityResult.wifi]);
      await pumpEventQueue();

      expect(_requests, ['connect', 'disconnect', 'connect']);
    });

    test('an interface switch with the adapter still up asks for nothing', () async {
      // Guard: wifi to mobile is no adapter change, and a connect would abort
      // a healthy stream (see skipAdapterReconnect).
      connectivity.current = [ConnectivityResult.wifi];
      final screen = container.listen(_syncHostProvider, (_, _) {});
      await container.read(_syncHostProvider.future);
      await pumpEventQueue();
      screen.pause();

      connectivity.emit([ConnectivityResult.mobile]);
      await pumpEventQueue();
      connectivity.emit([ConnectivityResult.mobile, ConnectivityResult.wifi]);
      await pumpEventQueue();

      expect(_requests, ['connect']);
    });
  });
}
