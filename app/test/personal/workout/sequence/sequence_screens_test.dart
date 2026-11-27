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
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/core/widgets/dashboard/widgets/routines.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/session.dart';
import 'package:wger/features/routines/screens/gym_mode.dart';
import 'package:wger/features/routines/widgets/day.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/plan_cache/plan_cache.dart';

import '../../../fixtures/fixture_reader.dart';
import '../../../helpers/in_memory_drift.dart';

/// The plan of the fixtures: routine 101, «Leg day» (day 8), a rest day (9)
/// and «Arms day» (10), with five iterations in `date-sequence-gym`.
const _routineId = 101;
const _legDay = 8;
const _armsDay = 10;

const _nextWorkout = 'Próximo treino';
const _mesocycleOver =
    'Mesociclo concluído: você fez todas as voltas. O próximo plano vem do Coach.';

/// Keeps the cached plan in memory, standing in for the file on the device.
class _MemoryStore implements PlanCacheStore {
  final data = <int, String>{};

  @override
  Future<String?> read(int routineId) async => data[routineId];

  @override
  Future<void> write(int routineId, String value) async => data[routineId] = value;
}

List<dynamic> _fixtureList(String path) => jsonDecode(fixture(path)) as List<dynamic>;

/// The fixture entry as an independent copy restamped with [iteration], a
/// week later per iteration (the sets are shared verbatim).
Map<String, dynamic> _restamped(Map<String, dynamic> entry, int iteration) {
  final copy = jsonDecode(jsonEncode(entry)) as Map<String, dynamic>;
  final date = DateTime.parse(copy['date'] as String).add(Duration(days: 7 * (iteration - 1)));
  copy['iteration'] = iteration;
  copy['date'] = date.toIso8601String().substring(0, 10);
  return copy;
}

/// The fixture sequence stretched to [iterations] complete iterations: the
/// first-week entries with a day restamped, the trailing padding without a
/// day dropped (T-181: that calendar padding is what used to count as
/// extra turns in wger).
List<Map<String, dynamic>> _stretched(String path, int iterations) {
  final firstWeek = _fixtureList(path)
      .where((entry) => entry['day'] != null && entry['iteration'] == 1)
      .cast<Map<String, dynamic>>()
      .toList();
  return [
    for (var it = 1; it <= iterations; it++)
      for (final entry in firstWeek) _restamped(entry, it),
  ];
}

/// The app in airplane mode: the routine and the sessions in the local
/// database, the plan from the copy on the device.
Future<ProviderContainer> _offlineApp(
  List<int> daysDone, {
  String description = '',
  int iterations = 5,
}) async {
  final db = await openTestDatabase();
  addTearDown(db.close);
  await db
      .into(db.routineTable)
      .insert(
        RoutineTableCompanion.insert(
          id: _routineId,
          name: 'Plano em sequência',
          description: description,
          created: DateTime(2026, 11, 1),
          start: DateTime(2026, 11, 2),
          end: DateTime(2026, 12, 20),
          isTemplate: false,
          isPublic: false,
          fitInWeek: false,
        ),
      );
  for (var i = 0; i < daysDone.length; i++) {
    await db
        .into(db.workoutSessionTable)
        .insert(
          WorkoutSession(
            id: 'session-$i',
            routineId: _routineId,
            dayId: daysDone[i],
            datetimeStart: DateTime.parse('2026-11-02T07:00:00-03:00').add(Duration(days: i)),
          ).toCompanion(),
        );
  }

  final cache = PlanCache(_MemoryStore());
  await cache.store(
    _routineId,
    structure: jsonDecode(fixture('routines/routine_structure.json')),
    dayData: _stretched('routines/routine_date_sequence_display.json', iterations),
    dayDataGym: _stretched('routines/routine_date_sequence_gym.json', iterations),
  );

  final container = ProviderContainer.test(
    overrides: [
      networkStatusProvider.overrideWithValue(false),
      driftPowerSyncDatabase.overrideWithValue(db),
      planCacheProvider.overrideWithValue(cache),
    ],
  );
  addTearDown(container.dispose);
  return container;
}

/// Mounts [child] and records the gym mode launches instead of opening it.
Widget _screen(ProviderContainer container, Widget child, List<GymModeArguments> launches) {
  return UncontrolledProviderScope(
    container: container,
    child: MaterialApp(
      locale: const Locale('pt'),
      localizationsDelegates: appLocalizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      home: Scaffold(body: SingleChildScrollView(child: child)),
      onGenerateRoute: (settings) {
        if (settings.name == GymModeScreen.routeName) {
          launches.add(settings.arguments! as GymModeArguments);
        }
        return MaterialPageRoute<void>(
          builder: (_) => const Scaffold(),
          settings: settings,
        );
      },
    ),
  );
}

/// The dashboard row of the day named [name]. The fixture repeats «Leg day»
/// as a description, so the name is the first text of that row.
Finder _dashboardRow(String name) =>
    find.ancestor(of: find.text(name).first, matching: find.byType(Row)).first;

void main() {
  setUpAll(tzdata.initializeTimeZones);

  testWidgets('the dashboard starts the next workout with the turn as the iteration', (
    tester,
  ) async {
    final launches = <GymModeArguments>[];
    // Leg, Arms, Leg: the next one is Arms day, in turn 2
    final container = await tester.runAsync(() => _offlineApp([_legDay, _armsDay, _legDay]));
    await tester.pumpWidget(_screen(container!, const DashboardRoutineWidget(), launches));
    await tester.runAsync(() => pumpEventQueue());
    await tester.pumpAndSettle();

    // Offline, the plan comes from the copy on the device
    expect(find.text('Arms day'), findsOneWidget);
    expect(find.text(_nextWorkout), findsOneWidget);
    expect(
      find.descendant(of: _dashboardRow('Arms day'), matching: find.text(_nextWorkout)),
      findsOneWidget,
    );

    await tester.tap(
      find.descendant(of: _dashboardRow('Arms day'), matching: find.byIcon(Icons.play_arrow)),
    );
    await tester.pumpAndSettle();
    expect(launches.single.dayId, _armsDay);
    expect(launches.single.iteration, 2);

    // Another day of the turn still starts; Leg day again opens turn 3
    tester.state<NavigatorState>(find.byType(Navigator)).pop();
    await tester.pumpAndSettle();
    await tester.tap(
      find.descendant(of: _dashboardRow('Leg day'), matching: find.byIcon(Icons.play_arrow)),
    );
    await tester.pumpAndSettle();
    expect(launches.last.dayId, _legDay);
    expect(launches.last.iteration, 3);
  });

  testWidgets('after the last turn the dashboard says the mesocycle is over', (tester) async {
    final launches = <GymModeArguments>[];
    // Five turns of Leg and Arms: the whole plan
    final container = await tester.runAsync(
      () => _offlineApp([
        for (var turn = 1; turn <= 5; turn++) ...[_legDay, _armsDay],
      ]),
    );
    await tester.pumpWidget(_screen(container!, const DashboardRoutineWidget(), launches));
    await tester.runAsync(() => pumpEventQueue());
    await tester.pumpAndSettle();

    expect(find.text('Plano em sequência'), findsOneWidget);
    expect(find.text(_mesocycleOver), findsOneWidget);
    expect(find.text(_nextWorkout), findsNothing);
    expect(find.byIcon(Icons.play_arrow), findsNothing);
  });

  testWidgets('with the turn line the panel ends the mesocycle with iterations left', (
    tester,
  ) async {
    final launches = <GymModeArguments>[];
    // Six complete turns of Leg and Arms done; wger holds eleven iterations
    final container = await tester.runAsync(
      () => _offlineApp(
        [
          for (var turn = 1; turn <= 6; turn++) ...[_legDay, _armsDay],
        ],
        description: 'Voltas: 6\nProgressão de força.',
        iterations: 11,
      ),
    );
    await tester.pumpWidget(_screen(container!, const DashboardRoutineWidget(), launches));
    await tester.runAsync(() => pumpEventQueue());
    await tester.pumpAndSettle();

    expect(find.text('Plano em sequência'), findsOneWidget);
    expect(find.text(_mesocycleOver), findsOneWidget);
    expect(find.text(_nextWorkout), findsNothing);
    expect(find.byIcon(Icons.play_arrow), findsNothing);
  });

  testWidgets('the routine screen starts a day with its turn as the iteration', (tester) async {
    final launches = <GymModeArguments>[];
    // Leg and Arms done: Leg day is next, in turn 2
    final container = await tester.runAsync(() => _offlineApp([_legDay, _armsDay]));
    final legDayTurn1 = DayData.fromJson(
      _fixtureList(
        'routines/routine_date_sequence_display.json',
      ).cast<Map<String, dynamic>>().firstWhere(
        (entry) => entry['iteration'] == 1 && (entry['day'] as Map?)?['id'] == _legDay,
      ),
    );
    await tester.pumpWidget(
      _screen(container!, DayHeader(day: legDayTurn1, routineId: _routineId), launches),
    );
    await tester.runAsync(() => pumpEventQueue());
    await tester.pumpAndSettle();

    expect(find.text(_nextWorkout), findsOneWidget);

    // The title; the fixture repeats «Leg day» as the description
    await tester.tap(find.text('Leg day').first);
    await tester.pumpAndSettle();
    expect(launches.single.dayId, _legDay);
    expect(launches.single.iteration, 2);
  });
}
