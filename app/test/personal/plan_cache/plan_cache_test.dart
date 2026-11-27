/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:wger/core/network/base_provider.dart';
import 'package:wger/core/network/wger_base.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/providers/routines_repository.dart';
import 'package:wger/personal/plan_cache/plan_cache.dart';

import '../../fixtures/fixture_reader.dart';
import '../../helpers/in_memory_drift.dart';
import 'plan_cache_test.mocks.dart';

/// Keeps the cached plans in memory, standing in for the files on the device.
class _MemoryStore implements PlanCacheStore {
  final data = <int, String>{};

  @override
  Future<String?> read(int routineId) async => data[routineId];

  @override
  Future<void> write(int routineId, String value) async => data[routineId] = value;
}

const _routineId = 101;

/// Sunday, 8 November 2026, noon in São Paulo: the current week runs from
/// Monday 2 to Sunday 8, the next one from Monday 9 to Sunday 15.
final _sunday = DateTime.parse('2026-11-08T12:00:00-03:00');

@GenerateMocks([WgerBaseProvider])
void main() {
  late DriftPowersyncDatabase db;
  late MockWgerBaseProvider onlineBase;
  late MockWgerBaseProvider offlineBase;

  setUpAll(tzdata.initializeTimeZones);

  Uri uriFor(String objectMethod) =>
      Uri.https('wger.test', 'api/v2/routine/$_routineId/$objectMethod/');

  void stubUrls(MockWgerBaseProvider base) {
    for (final method in ['structure', 'date-sequence-display', 'date-sequence-gym']) {
      when(
        base.makeUrl('routine', objectMethod: method, id: _routineId),
      ).thenReturn(uriFor(method));
    }
  }

  setUp(() async {
    db = await openTestDatabase();

    onlineBase = MockWgerBaseProvider();
    stubUrls(onlineBase);
    final fixtures = {
      'structure': 'routines/routine_structure.json',
      'date-sequence-display': 'routines/routine_date_sequence_display.json',
      'date-sequence-gym': 'routines/routine_date_sequence_gym.json',
    };
    for (final entry in fixtures.entries) {
      when(
        onlineBase.fetch(uriFor(entry.key)),
      ).thenAnswer((_) async => jsonDecode(fixture(entry.value)));
    }

    offlineBase = MockWgerBaseProvider();
    stubUrls(offlineBase);
    when(
      offlineBase.fetch(any),
    ).thenAnswer((_) async => throw const SocketException('Network is unreachable'));
  });

  tearDown(() async {
    await db.close();
  });

  /// A repository as the app builds it, i.e. a fresh one per app process.
  RoutinesRepository repositoryWith(WgerBaseProvider base, PlanCache cache) {
    final container = ProviderContainer.test(
      overrides: [
        driftPowerSyncDatabase.overrideWithValue(db),
        wgerBaseProvider.overrideWith((ref) => base),
        planCacheProvider.overrideWithValue(cache),
      ],
    );
    return container.read(routinesRepositoryProvider);
  }

  Future<Routine> hydrateOnline(PlanCacheStore store, {DateTime? at}) {
    final cache = PlanCache(store, clock: () => at ?? _sunday);
    return repositoryWith(onlineBase, cache).fetchAndSetRoutineFullServer(_routineId);
  }

  Future<Routine> reopenOffline(PlanCacheStore store, {required DateTime at}) {
    final cache = PlanCache(store, clock: () => at);
    return repositoryWith(offlineBase, cache).fetchAndSetRoutineFullServer(_routineId);
  }

  Map<String, dynamic> savedPlan(_MemoryStore store) {
    expect(store.data.keys, contains(_routineId), reason: 'the plan was not stored');
    return jsonDecode(store.data[_routineId]!) as Map<String, dynamic>;
  }

  group('hydrating with network', () {
    test('stores the structure and the computed sequences on the device', () async {
      final store = _MemoryStore();

      await hydrateOnline(store);

      final saved = savedPlan(store);
      expect(saved['routine'], _routineId);
      expect(saved['structure'], jsonDecode(fixture('routines/routine_structure.json')));
      expect(
        saved['date_sequence_display'],
        jsonDecode(fixture('routines/routine_date_sequence_display.json')),
      );
      expect(
        saved['date_sequence_gym'],
        jsonDecode(fixture('routines/routine_date_sequence_gym.json')),
      );
    });

    test('dates the copy in São Paulo time, valid for this week and the next', () async {
      final store = _MemoryStore();

      await hydrateOnline(store);

      final saved = savedPlan(store);
      expect(saved['fetched_at'], '2026-11-08T12:00:00.000-0300');
      // Monday after the next week, exclusive
      expect(saved['valid_until'], '2026-11-16T00:00:00.000-0300');
    });

    test('a Monday starts a new current week', () async {
      final store = _MemoryStore();

      await hydrateOnline(store, at: DateTime.parse('2026-11-09T00:00:00-03:00'));

      final saved = savedPlan(store);
      expect(saved['valid_until'], '2026-11-23T00:00:00.000-0300');
    });

    test('Sunday night in São Paulo is still that week, although Monday in UTC', () async {
      final store = _MemoryStore();

      await hydrateOnline(store, at: DateTime.parse('2026-11-08T23:30:00-03:00'));

      final saved = savedPlan(store);
      expect(saved['valid_until'], '2026-11-16T00:00:00.000-0300');
    });
  });

  group('a new repository without network', () {
    test('reads the hydrated routine from the cache', () async {
      final store = _MemoryStore();
      await hydrateOnline(store);

      final offline = await reopenOffline(store, at: _sunday.add(const Duration(hours: 2)));

      expect(offline.isHydrated, isTrue);
      expect(offline.id, _routineId);
      expect(offline.days.length, 3);
      expect(offline.dayData.length, 32);
      expect(offline.dayDataGym.length, 32);
    });

    test('keeps the slot entries and iterations the logs are linked to', () async {
      final store = _MemoryStore();
      final online = await hydrateOnline(store);

      final offline = await reopenOffline(store, at: _sunday);

      List<(int, int, int?)> links(Routine routine) => [
        for (final day in routine.dayDataGym)
          for (final slot in day.slots)
            for (final config in slot.setConfigs) (day.iteration, config.slotEntryId, day.day?.id),
      ];
      expect(links(offline), isNotEmpty);
      expect(links(offline), links(online));
    });

    test('uses the cache up to the last second of the next week', () async {
      final store = _MemoryStore();
      await hydrateOnline(store);

      final offline = await reopenOffline(
        store,
        at: DateTime.parse('2026-11-15T23:59:59-03:00'),
      );

      expect(offline.isHydrated, isTrue);
    });

    test('does not use an expired cache', () async {
      final store = _MemoryStore();
      await hydrateOnline(store);

      expect(
        () => reopenOffline(store, at: DateTime.parse('2026-11-16T00:00:00-03:00')),
        throwsA(isA<SocketException>()),
      );
    });

    test('without a cache, the network error goes through', () async {
      expect(
        () => reopenOffline(_MemoryStore(), at: _sunday),
        throwsA(isA<SocketException>()),
      );
    });

    test('a server error that is not a network failure is not hidden by the cache', () async {
      final store = _MemoryStore();
      await hydrateOnline(store);
      final failing = MockWgerBaseProvider();
      stubUrls(failing);
      when(failing.fetch(any)).thenAnswer((_) async => throw StateError('bad payload'));

      final repo = repositoryWith(failing, PlanCache(store, clock: () => _sunday));

      expect(() => repo.fetchAndSetRoutineFullServer(_routineId), throwsStateError);
    });
  });

  group('PlanCache.load', () {
    test('returns null for a corrupt copy instead of throwing', () async {
      final store = _MemoryStore()..data[_routineId] = '{not json';

      expect(await PlanCache(store, clock: () => _sunday).load(_routineId), isNull);
    });

    test('ignores a copy stored for another routine', () async {
      final store = _MemoryStore();
      await hydrateOnline(store);
      store.data[7] = jsonEncode(savedPlan(store));

      expect(await PlanCache(store, clock: () => _sunday).load(7), isNull);
    });
  });

  group('FilePlanCacheStore', () {
    late Directory dir;

    setUp(() async {
      dir = await Directory.systemTemp.createTemp('plan_cache_test');
    });

    tearDown(() async {
      await dir.delete(recursive: true);
    });

    test('survives the process: a new instance reads what the old one wrote', () async {
      final before = PlanCache(FilePlanCacheStore(() async => dir), clock: () => _sunday);
      await before.store(
        _routineId,
        structure: jsonDecode(fixture('routines/routine_structure.json')),
        dayData: jsonDecode(fixture('routines/routine_date_sequence_display.json')),
        dayDataGym: jsonDecode(fixture('routines/routine_date_sequence_gym.json')),
      );

      final after = PlanCache(FilePlanCacheStore(() async => dir), clock: () => _sunday);
      final routine = await after.load(_routineId);

      expect(routine, isNotNull);
      expect(routine!.isHydrated, isTrue);
      expect(routine.dayDataGym.length, 32);
    });

    test('reads nothing when no plan was stored', () async {
      expect(await FilePlanCacheStore(() async => dir).read(_routineId), isNull);
    });
  });
}
