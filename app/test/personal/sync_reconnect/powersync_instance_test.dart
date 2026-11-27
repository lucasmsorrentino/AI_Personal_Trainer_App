/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:connectivity_plus_platform_interface/connectivity_plus_platform_interface.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:plugin_platform_interface/plugin_platform_interface.dart';
import 'package:powersync/powersync.dart' show PowerSyncDatabase, SyncStatus;
import 'package:wger/core/network/base_provider.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/core/network/wger_base.dart';
import 'package:wger/database/powersync/powersync.dart';
import 'package:wger/powersync/sync_watchdog.dart';

/// The six tests in `sync_reconnect_test.dart` drive a host that repeats the
/// provider's wiring, so they stay green if the wiring in `powersync.dart`
/// drifts. These here run the real `powerSyncInstanceProvider`, with the
/// PowerSync connection swapped for a stand-in that records the orders —
/// deleting the `listenNetworkAdapter` call in `powersync.dart` turns them red.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late _FakeConnectivity connectivity;
  late List<_RecordingSyncConnection> connections;
  late ProviderContainer container;
  late Future<ProbeResult> Function(Uri?, String?, Duration) originalReachability;

  setUp(() {
    connectivity = _FakeConnectivity();
    ConnectivityPlatform.instance = connectivity;
    connections = [];
    container = ProviderContainer(
      overrides: [
        // The seam hands out a stand-in per build, so every construction of
        // the sync gets its own connection to ask orders from.
        powerSyncConnectionProvider.overrideWith((ref) async {
          final connection = _RecordingSyncConnection();
          connections.add(connection);
          return connection;
        }),
        // A server must be configured for the adapter return to reach the
        // connect order.
        wgerBaseProvider.overrideWithValue(
          WgerBaseProvider(serverUrl: 'https://wger.example.com'),
        ),
      ],
    );
    // The real NetworkStatus runs; its reachability probe is the external
    // boundary, answered by a stub so the test touches no network.
    originalReachability = reachabilityCheck;
    reachabilityCheck = (_, _, _) async => (reachable: true, reason: 'test stub');
  });

  tearDown(() {
    container.dispose();
    connectivity.dispose();
    reachabilityCheck = originalReachability;
  });

  test(
    'the adapter return asks the sync for a connection and the loss for a '
    'disconnect, with no screen watching the sync',
    () async {
      // Airplane mode before the app starts; the optimistic wifi default of
      // the connectivity state must not reach the provider's first gate call.
      connectivity.current = [ConnectivityResult.none];
      container.read(connectivityStateProvider);
      await pumpEventQueue();

      final screen = container.listen(powerSyncInstanceProvider, (_, _) {});
      await pumpEventQueue();
      // Cold start offline: the gate's initial call asks for a disconnect.
      expect(connections.single.requests, ['disconnect']);

      // The gym mode route covers the dashboard's sync indicator: the screen's
      // subscription is deactivated, nothing observes the sync anymore.
      screen.pause();

      connectivity.emit([ConnectivityResult.wifi]);
      await pumpEventQueue();
      expect(connections.single.requests, ['disconnect', 'connect']);

      connectivity.emit([ConnectivityResult.none]);
      await pumpEventQueue();
      expect(connections.single.requests, ['disconnect', 'connect', 'disconnect']);
    },
  );

  test(
    'a rebuilt sync does not reuse the connection its disposal closed',
    () async {
      connectivity.current = [ConnectivityResult.none];
      container.read(connectivityStateProvider);
      await pumpEventQueue();

      container.read(powerSyncInstanceProvider);
      await pumpEventQueue();
      expect(container.read(powerSyncInstanceProvider).hasError, isFalse);

      // The rebuild a re-login would ask for: disposing the old construction
      // closes its connection, and reading the provider again must be given a
      // fresh connection instead of the closed one.
      container.invalidate(powerSyncInstanceProvider);
      container.read(powerSyncInstanceProvider);
      await pumpEventQueue();

      expect(connections, hasLength(2));
      expect(connections.first.closed, isTrue);
      expect(connections.last.closed, isFalse);
      // Still offline: the rebuilt construction wires its gate on the fresh
      // connection and asks for the disconnect of the cold start again.
      expect(connections.last.requests, ['disconnect']);
    },
  );
}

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

/// Stands in for the PowerSync connection of `powersync.dart`: records the
/// connect/disconnect orders instead of serving them, opens no database and
/// touches no network. [PowerSyncConnection.database] never completes — the
/// provider under test wires its adapter gate before awaiting it, which is
/// exactly the part this test drives.
class _RecordingSyncConnection implements PowerSyncConnection {
  final requests = <String>[];
  bool closed = false;
  final Future<PowerSyncDatabase> _never = Completer<PowerSyncDatabase>().future;

  @override
  Future<PowerSyncDatabase> get database => _never;

  @override
  Stream<SyncStatus> get statusStream => const Stream.empty();

  @override
  void connect(
    String serverUrl,
    http.Client client,
    SyncStreamWatchdog watchdog, {
    required String reason,
  }) => requests.add('connect');

  @override
  void disconnect() => requests.add('disconnect');

  @override
  void close() => closed = true;
}
