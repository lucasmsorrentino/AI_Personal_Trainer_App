/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/providers/routines_repository.dart';
import 'package:wger/features/routines/screens/routine_list_screen.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/plan_cache/plan_cache.dart';

import '../../fixtures/fixture_reader.dart';
import 'offline_reopen_test.mocks.dart';

/// Keeps the cached plans in memory, standing in for the files on the device.
class _MemoryStore implements PlanCacheStore {
  final data = <int, String>{};

  @override
  Future<String?> read(int routineId) async => data[routineId];

  @override
  Future<void> write(int routineId, String value) async => data[routineId] = value;
}

const _warning = 'Plano desta semana não baixado. Abra o app com internet antes de ir à academia.';

/// Sunday, 8 November 2026, noon in São Paulo
final _sunday = DateTime.parse('2026-11-08T12:00:00-03:00');

@GenerateMocks([RoutinesRepository])
void main() {
  late MockRoutinesRepository repo;
  late _MemoryStore store;

  // As PowerSync hands it over after a cold start: top-level row only
  Routine routineRow() => Routine(
    id: 101,
    created: DateTime(2026, 10, 1),
    start: DateTime(2026, 11, 2),
    end: DateTime(2026, 12, 20),
    name: 'Plano da semana',
    fitInWeek: false,
  );

  setUp(() {
    repo = MockRoutinesRepository();
    when(repo.watchAllDrift()).thenAnswer((_) => Stream.value([routineRow()]));
    store = _MemoryStore();
  });

  /// Stores the plan as an earlier, online run of the app would have
  Future<void> downloadPlan() {
    return PlanCache(store, clock: () => _sunday).store(
      101,
      structure: jsonDecode(fixture('routines/routine_structure.json')),
      dayData: jsonDecode(fixture('routines/routine_date_sequence_display.json')),
      dayDataGym: jsonDecode(fixture('routines/routine_date_sequence_gym.json')),
    );
  }

  /// A cold start of the app, i.e. after the process was killed
  Future<void> openApp(WidgetTester tester, {required bool isOnline, required DateTime now}) async {
    tester.view.physicalSize = const Size(1080, 1920);
    tester.view.devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);

    final container = ProviderContainer.test(
      overrides: [
        networkStatusProvider.overrideWithValue(isOnline),
        routinesRepositoryProvider.overrideWithValue(repo),
        planCacheProvider.overrideWithValue(PlanCache(store, clock: () => now)),
      ],
    );

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const MaterialApp(
          locale: Locale('pt'),
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: RoutineListScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  ListTile routineTile(WidgetTester tester) =>
      tester.widget<ListTile>(find.widgetWithText(ListTile, 'Plano da semana'));

  testWidgets('offline with a valid cache, the routine is clickable and there is no warning', (
    tester,
  ) async {
    await downloadPlan();

    await openApp(tester, isOnline: false, now: _sunday.add(const Duration(days: 3)));

    expect(routineTile(tester).enabled, isTrue);
    expect(routineTile(tester).onTap, isNotNull);
    expect(find.byIcon(Icons.cloud_off), findsNothing);
    expect(find.text(_warning), findsNothing);
  });

  testWidgets('offline without a cache, the warning is shown', (tester) async {
    await openApp(tester, isOnline: false, now: _sunday);

    expect(find.text(_warning), findsOneWidget);
    expect(routineTile(tester).enabled, isFalse);
  });

  testWidgets('offline with an expired cache, the warning is shown', (tester) async {
    await downloadPlan();

    await openApp(tester, isOnline: false, now: DateTime.parse('2026-11-16T00:00:00-03:00'));

    expect(find.text(_warning), findsOneWidget);
    expect(routineTile(tester).enabled, isFalse);
  });

  testWidgets('the warning does not block the rest of the list', (tester) async {
    await openApp(tester, isOnline: false, now: _sunday);

    // Deleting syncs through PowerSync and keeps working offline
    final deleteButton = tester.widget<IconButton>(
      find.widgetWithIcon(IconButton, Icons.delete),
    );
    expect(deleteButton.onPressed, isNotNull);
    expect(find.text(_warning), findsOneWidget);
  });

  testWidgets('online without a cache, there is no warning', (tester) async {
    await openApp(tester, isOnline: true, now: _sunday);

    expect(find.text(_warning), findsNothing);
    expect(routineTile(tester).enabled, isTrue);
  });
}
