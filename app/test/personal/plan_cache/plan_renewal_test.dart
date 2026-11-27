/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';
import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:wger/core/network/base_provider.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/core/network/wger_base.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/features/routines/providers/routines_repository.dart';
import 'package:wger/personal/plan_cache/plan_cache.dart';

import '../../features/routines/helpers/routine_form_test_overrides.dart';
import '../../fixtures/fixture_reader.dart';
import '../../helpers/in_memory_drift.dart';
import 'plan_renewal_test.mocks.dart';

/// Keeps the cached plans in memory, standing in for the files on the device.
///
/// [gate], when set, holds every read until it completes, so a test can let
/// the rest of the app run ahead of the cache.
class _MemoryStore implements PlanCacheStore {
  final data = <int, String>{};
  int reads = 0;
  Completer<void>? gate;

  @override
  Future<String?> read(int routineId) async {
    reads++;
    final gate = this.gate;
    if (gate != null) {
      await gate.future;
    }
    return data[routineId];
  }

  @override
  Future<void> write(int routineId, String value) async => data[routineId] = value;
}

const _routineId = 101;

/// Sunday, 8 November 2026, noon in São Paulo.
final _sunday = DateTime.parse('2026-11-08T12:00:00-03:00');

/// Thirteen days earlier: a copy stored then is still valid today, but dies
/// on Monday 9 November at 00:00 — the day the user goes to the gym.
final _mondayLastWeek = DateTime.parse('2026-10-26T12:00:00-03:00');

Map<String, dynamic> _structureFixture() =>
    jsonDecode(fixture('routines/routine_structure.json')) as Map<String, dynamic>;

List<dynamic> _displayFixture() =>
    jsonDecode(fixture('routines/routine_date_sequence_display.json')) as List<dynamic>;

List<dynamic> _gymFixture() =>
    jsonDecode(fixture('routines/routine_date_sequence_gym.json')) as List<dynamic>;

/// The cached copy with a marker: the last day removed, so a routine with
/// two days came from the cache and one with three days from the server.
Map<String, dynamic> _staleStructure() {
  final structure = _structureFixture();
  structure['days'] = (structure['days'] as List<dynamic>).sublist(0, 2);
  return structure;
}

/// As PowerSync hands the routine over after a cold start: top-level row only.
Routine _sparseRow() => Routine(
  id: _routineId,
  created: DateTime(2026, 10, 1),
  start: DateTime(2026, 11, 2),
  end: DateTime(2026, 12, 20),
  name: 'Plano da semana',
  fitInWeek: false,
);

@GenerateMocks([RoutinesRepository, WgerBaseProvider])
void main() {
  setUpAll(tzdata.initializeTimeZones);

  Routine? currentRoutine(ProviderContainer container) =>
      container.read(routinesRiverpodProvider).value?.currentRoutine;

  /// Stores the plan as an online run thirteen days ago would have, and
  /// hands back the cache as this app process sees it (clock at [_sunday]).
  Future<PlanCache> storedThirteenDaysAgo(_MemoryStore store) async {
    await PlanCache(store, clock: () => _mondayLastWeek).store(
      _routineId,
      structure: _staleStructure(),
      dayData: _displayFixture(),
      dayDataGym: _gymFixture(),
    );
    return PlanCache(store, clock: () => _sunday);
  }

  Map<String, dynamic> savedPlan(_MemoryStore store) =>
      jsonDecode(store.data[_routineId]!) as Map<String, dynamic>;

  test(
    'online, opening the app renews a copy stored 13 days ago in the background and '
    're-stamps its validity',
    () async {
      final store = _MemoryStore();
      final cache = await storedThirteenDaysAgo(store);

      // The PowerSync table, as the app finds it after a cold start
      final db = await openTestDatabase();
      addTearDown(db.close);
      await db
          .into(db.routineTable)
          .insert(
            RoutineTableCompanion.insert(
              id: _routineId,
              name: 'Plano da semana',
              description: '',
              created: DateTime(2026, 10, 1),
              start: DateTime(2026, 11, 2),
              end: DateTime(2026, 12, 20),
              isTemplate: false,
              isPublic: false,
              fitInWeek: false,
            ),
          );

      // A server that answers the structure trio only when the test lets it,
      // so the renewal is provably not blocking on it
      final base = MockWgerBaseProvider();
      Uri uriFor(String method) => Uri.https('wger.test', 'api/v2/routine/$_routineId/$method/');
      final serverAnswered = Completer<void>();
      Future<Object> answer(String fixturePath) async {
        await serverAnswered.future;
        return jsonDecode(fixture(fixturePath));
      }

      final endpoints = {
        'structure': 'routines/routine_structure.json',
        'date-sequence-display': 'routines/routine_date_sequence_display.json',
        'date-sequence-gym': 'routines/routine_date_sequence_gym.json',
      };
      for (final endpoint in endpoints.entries) {
        when(
          base.makeUrl('routine', objectMethod: endpoint.key, id: _routineId),
        ).thenReturn(uriFor(endpoint.key));
        when(base.fetch(uriFor(endpoint.key))).thenAnswer((_) => answer(endpoint.value));
      }

      // A real repository, so the renewal goes through the online fetch path
      // that re-stamps the copy on the device
      final container = ProviderContainer.test(
        overrides: [
          networkStatusProvider.overrideWithValue(true),
          driftPowerSyncDatabase.overrideWithValue(db),
          wgerBaseProvider.overrideWith((ref) => base),
          planCacheProvider.overrideWithValue(cache),
          ...routineFormAmbientOverrides(),
        ],
      );
      addTearDown(container.dispose);
      container.listen(routinesRiverpodProvider, (_, _) {});
      await pumpEventQueue();

      // While the server copy is still in flight, the restored copy already
      // carries the plan: opening the app must not wait for the renewal
      final restored = currentRoutine(container);
      expect(restored, isNotNull);
      expect(restored!.isHydrated, isTrue);
      expect(
        restored.days.length,
        2,
        reason: 'the restored copy is usable before the server answers',
      );

      // And the copy on the device is still the 13-day-old one
      expect(savedPlan(store)['valid_until'], '2026-11-09T00:00:00.000-0300');

      serverAnswered.complete();
      await pumpEventQueue();

      final saved = savedPlan(store);
      expect(saved['fetched_at'], '2026-11-08T12:00:00.000-0300');
      expect(saved['valid_until'], '2026-11-16T00:00:00.000-0300');
      expect(
        currentRoutine(container)!.days.length,
        3,
        reason: 'the fresh server copy replaces the stale one',
      );
    },
  );

  test('a server copy that arrives first is kept, and the cache stops looking', () async {
    final store = _MemoryStore()..gate = Completer<void>();
    final cache = await storedThirteenDaysAgo(store);

    final repo = MockRoutinesRepository();
    final emissions = StreamController<List<Routine>>();
    addTearDown(emissions.close);
    when(repo.watchAllDrift()).thenAnswer((_) => emissions.stream);
    final serverRoutine = Routine.fromJson(_structureFixture())..isHydrated = true;
    when(repo.fetchAndSetRoutineFullServer(_routineId)).thenAnswer((_) async => serverRoutine);

    final container = ProviderContainer.test(
      overrides: [
        networkStatusProvider.overrideWithValue(true),
        routinesRepositoryProvider.overrideWithValue(repo),
        planCacheProvider.overrideWithValue(cache),
        ...routineFormAmbientOverrides(),
      ],
    );
    addTearDown(container.dispose);
    container.listen(routinesRiverpodProvider, (_, _) {});
    emissions.add([_sparseRow()]);
    await pumpEventQueue();

    // The dashboard hydrates online while the cache read is still in flight
    await container.read(routinesRiverpodProvider.notifier).fetchAndSetRoutineFull(_routineId);
    expect(currentRoutine(container)!.days.length, 3);

    // The cached copy (two days only) finally arrives
    store.gate!.complete();
    await pumpEventQueue();

    final routine = currentRoutine(container)!;
    expect(routine.isHydrated, isTrue);
    expect(routine.days.length, 3, reason: 'the server copy wins over the late cache');
    expect(store.reads, 1, reason: 'an applied copy is not looked up again');
  });

  test(
    'a copy for a routine that is not in the state yet is retried on the next emission',
    () async {
      final store = _MemoryStore()..gate = Completer<void>();
      final cache = await storedThirteenDaysAgo(store);

      final repo = MockRoutinesRepository();
      final emissions = StreamController<List<Routine>>();
      addTearDown(emissions.close);
      when(repo.watchAllDrift()).thenAnswer((_) => emissions.stream);

      final container = ProviderContainer.test(
        overrides: [
          networkStatusProvider.overrideWithValue(false),
          routinesRepositoryProvider.overrideWithValue(repo),
          planCacheProvider.overrideWithValue(cache),
          ...routineFormAmbientOverrides(),
        ],
      );
      addTearDown(container.dispose);
      container.listen(routinesRiverpodProvider, (_, _) {});
      emissions.add([_sparseRow()]);
      await pumpEventQueue();

      // The routine vanishes from the stream before the copy arrives
      emissions.add(const <Routine>[]);
      await pumpEventQueue();
      store.gate!.complete();
      await pumpEventQueue();

      expect(currentRoutine(container), isNull);
      expect(store.reads, 1, reason: 'the first lookup happened, but had nowhere to land');

      // The next emission brings the routine back: the copy is looked up again
      emissions.add([_sparseRow()]);
      await pumpEventQueue();

      final routine = currentRoutine(container)!;
      expect(routine.isHydrated, isTrue);
      expect(routine.days.length, 2, reason: 'the plan came from the cache');
      expect(store.reads, 2, reason: 'a copy that could not be applied is retried');
    },
  );

  test('offline, the restored copy is used as is: nothing is fetched or re-stamped', () async {
    final store = _MemoryStore();
    final cache = await storedThirteenDaysAgo(store);

    final repo = MockRoutinesRepository();
    when(repo.watchAllDrift()).thenAnswer((_) => Stream.value([_sparseRow()]));

    final container = ProviderContainer.test(
      overrides: [
        networkStatusProvider.overrideWithValue(false),
        routinesRepositoryProvider.overrideWithValue(repo),
        planCacheProvider.overrideWithValue(cache),
        ...routineFormAmbientOverrides(),
      ],
    );
    addTearDown(container.dispose);
    container.listen(routinesRiverpodProvider, (_, _) {});
    await pumpEventQueue();

    final routine = currentRoutine(container)!;
    expect(routine.isHydrated, isTrue);
    expect(routine.days.length, 2);
    verifyNever(repo.fetchAndSetRoutineFullServer(any));
    expect(savedPlan(store)['valid_until'], '2026-11-09T00:00:00.000-0300');
  });
}
