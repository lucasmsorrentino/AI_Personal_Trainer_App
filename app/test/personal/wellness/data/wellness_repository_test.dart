/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:drift/drift.dart' show TableUpdateQuery, UpdateKind;
import 'package:flutter_test/flutter_test.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/measurements/models/measurement_category.dart';
import 'package:wger/features/measurements/models/measurement_entry.dart';
import 'package:wger/features/measurements/providers/measurement_repository.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';
import 'package:wger/personal/wellness/data/wellness_repository.dart';

import '../../../helpers/in_memory_drift.dart';

// The ids below were computed once, by hand, with UUID v5 over the namespace
// 7d3c2a10-5b64-5e1f-8a92-3c4d5e6f7a81 and the names of the contract
// (`<userId>:personal:<key>` and
// `<userId>:<key>:<moment>:<routine>:<day>:<date>:<index>`), for the user
// `user-1`, routine 7, day 3.
const _sleepCategory = 'bbedb4af-d66d-5bd0-8e30-04d1542b51d2';
const _energyCategory = '20f622af-ca9e-53ee-8f81-8234afccf85b';
const _painCategory = '6e7b60b7-bf56-5adf-8295-2d03f76b9b97';
const _effortCategory = 'b0c0c084-e15f-51ab-bca0-96c9ffaa1ec7';

// sleep:pre:7:3:2026-11-18:0
const _sleepRow = 'ffe53a63-a139-5ced-bb59-6480a18ce595';
// energy:pre:7:3:2026-11-18:0
const _energyRow = 'c52b461a-41e5-5e7e-848d-52d4e189ad73';
// pain:pre:7:3:2026-11-18:0
const _prePain0Row = 'bd8085fc-d83d-58b5-aa68-6120a8b963ac';
// effort:post:7:3:2026-11-18:0
const _effortRow = 'c6d24da9-24e3-5f33-8a62-c6c674a2a196';
// pain:post:7:3:2026-11-18:0
const _postPain0Row = '2bb3bb3c-bbf8-501c-a4ab-d0609f70f6f0';
// sleep:pre:7:3:2026-11-19:0
const _sleepNextDayRow = '08f2b286-b3b6-5f8b-9431-993f700c8f06';

const _routineId = 7;
const _dayId = 3;

void main() {
  late DriftPowersyncDatabase db;
  late MeasurementRepository measurements;
  late WellnessRepository wellness;

  final at = DateTime(2026, 11, 18, 9, 30);
  final nextDay = DateTime(2026, 11, 19, 9, 30);

  setUp(() async {
    db = await openTestDatabase();
    measurements = MeasurementRepository(db);
    wellness = WellnessRepository(measurements, userId: 'user-1');
  });

  tearDown(() async {
    await db.close();
  });

  Future<List<MeasurementEntry>> rowsOf(String categoryId) =>
      measurements.watchEntries(categoryId, limit: 100).first;

  Future<void> checkIn(CheckIn value, {DateTime? when}) =>
      wellness.saveCheckIn(value, at: when ?? at, routineId: _routineId, dayId: _dayId);

  Future<void> closing(Closing value, {DateTime? when}) =>
      wellness.saveClosing(value, at: when ?? at, routineId: _routineId, dayId: _dayId);

  Map<String, dynamic> extra(String moment, {String? region, String? side}) => {
    'personal': 1,
    'moment': moment,
    'routine': _routineId,
    'day': _dayId,
    'region': ?region,
    'side': ?side,
  };

  const kneePain = Pain(
    intensity: 6,
    region: BodyRegion.knee,
    side: BodySide.right,
    note: 'pontada ao agachar',
  );
  const shoulderPain = Pain(
    intensity: 3,
    region: BodyRegion.shoulder,
    side: BodySide.both,
  );

  group('categories', () {
    test(
      'the first check-in creates the three categories with the contract names and units',
      () async {
        await checkIn(const CheckIn(sleep: 4, energy: 3, pains: [kneePain]));

        final categories = {for (final c in await measurements.getCategoriesOnce()) c.name: c};

        expect(categories.keys, unorderedEquals(['Check-in: sono', 'Check-in: energia', 'Dor']));
        expect(categories['Check-in: sono']!.unit, '1–5');
        expect(categories['Check-in: energia']!.unit, '1–5');
        expect(categories['Dor']!.unit, '0–10');
        expect(categories.values.map((c) => c.metricType), everyElement(MetricType.custom));
      },
    );

    test('category ids are the deterministic ones', () async {
      await checkIn(const CheckIn(sleep: 4, energy: 3, pains: [kneePain]));
      await closing(const Closing(effort: 8));

      final byName = {for (final c in await measurements.getCategoriesOnce()) c.name: c};

      expect(byName['Check-in: sono']!.id, _sleepCategory);
      expect(byName['Check-in: energia']!.id, _energyCategory);
      expect(byName['Dor']!.id, _painCategory);
      expect(byName['Esforço da sessão']!.id, _effortCategory);
      expect(byName['Esforço da sessão']!.unit, '0–10');
    });
  });

  group('check-in', () {
    test('writes each category before its first measurement', () async {
      final writes = <String>[];
      final categoriesSubscription = db
          .tableUpdates(TableUpdateQuery.onTable(db.measurementCategoryTable))
          .listen((updates) => writes.addAll(List.filled(updates.length, 'category')));
      final entriesSubscription = db
          .tableUpdates(TableUpdateQuery.onTable(db.measurementEntryTable))
          .listen((updates) => writes.addAll(List.filled(updates.length, 'measurement')));

      await checkIn(const CheckIn(sleep: 4, energy: 3, pains: [kneePain]));
      await pumpEventQueue();
      await categoriesSubscription.cancel();
      await entriesSubscription.cancel();

      expect(writes.where((write) => write == 'category'), hasLength(3));
      expect(writes.where((write) => write == 'measurement'), hasLength(3));
      final firstMeasurement = writes.indexOf('measurement');
      expect(
        writes.take(firstMeasurement).where((write) => write == 'category'),
        hasLength(3),
      );
    });

    test('a full check-in writes sleep, energy and one pain row with region and side', () async {
      await checkIn(const CheckIn(sleep: 4, energy: 3, pains: [kneePain]));

      final sleep = await rowsOf(_sleepCategory);
      final energy = await rowsOf(_energyCategory);
      final pain = await rowsOf(_painCategory);

      expect(sleep, hasLength(1));
      expect(sleep.single.id, _sleepRow);
      expect(sleep.single.value, 4);
      expect(sleep.single.notes, '');
      expect(sleep.single.source, 'user');
      expect(sleep.single.extraData, extra('pre'));
      expect(sleep.single.date.isAtSameMomentAs(at), isTrue);

      expect(energy, hasLength(1));
      expect(energy.single.id, _energyRow);
      expect(energy.single.value, 3);
      expect(energy.single.extraData, extra('pre'));

      expect(pain, hasLength(1));
      expect(pain.single.id, _prePain0Row);
      expect(pain.single.value, 6);
      expect(pain.single.notes, 'pontada ao agachar');
      expect(pain.single.source, 'user');
      expect(pain.single.extraData, extra('pre', region: 'joelho', side: 'direito'));
    });

    test('no pain writes a single pain row with value zero and no region', () async {
      await checkIn(const CheckIn(sleep: 4, energy: 3, pains: []));

      final pain = await rowsOf(_painCategory);

      expect(pain, hasLength(1));
      expect(pain.single.id, _prePain0Row);
      expect(pain.single.value, 0);
      expect(pain.single.notes, '');
      expect(pain.single.extraData, extra('pre'));
    });

    test('an unanswered item writes nothing', () async {
      await checkIn(const CheckIn(sleep: 4));

      expect(await rowsOf(_sleepCategory), hasLength(1));
      expect(await rowsOf(_energyCategory), isEmpty);
      expect(await rowsOf(_painCategory), isEmpty);
    });

    test('saving the same check-in again replaces the rows', () async {
      await checkIn(const CheckIn(sleep: 4, pains: [kneePain, shoulderPain]));
      expect(await rowsOf(_painCategory), hasLength(2));

      await checkIn(
        const CheckIn(sleep: 4, pains: [shoulderPain]),
        when: at.add(const Duration(minutes: 5)),
      );

      final pain = await rowsOf(_painCategory);
      expect(pain, hasLength(1));
      expect(pain.single.id, _prePain0Row);
      expect(pain.single.value, 3);
      expect(pain.single.extraData, extra('pre', region: 'ombro', side: 'ambos'));
      expect(await rowsOf(_sleepCategory), hasLength(1));
    });

    test('saving again updates the stored rows in place', () async {
      await checkIn(const CheckIn(sleep: 4, energy: 3, pains: [kneePain]));

      final writes = <UpdateKind?>[];
      final subscription = db
          .tableUpdates(TableUpdateQuery.onTable(db.measurementEntryTable))
          .listen((updates) => writes.addAll(updates.map((u) => u.kind)));

      await checkIn(const CheckIn(sleep: 2, energy: 3, pains: [kneePain]));
      await pumpEventQueue();
      await subscription.cancel();

      expect(writes, isNotEmpty);
      expect(writes, everyElement(UpdateKind.update));
      final sleep = await rowsOf(_sleepCategory);
      expect(sleep.single.id, _sleepRow);
      expect(sleep.single.value, 2);
    });

    test('a pain that loses its region is stored without region and side', () async {
      await checkIn(const CheckIn(pains: [kneePain]));

      await checkIn(const CheckIn(pains: []));

      final pain = await rowsOf(_painCategory);
      expect(pain, hasLength(1));
      expect(pain.single.value, 0);
      expect(pain.single.notes, '');
      expect(pain.single.extraData, extra('pre'));
    });

    test('clearing the pains from a list to no pain keeps a single zero row', () async {
      await checkIn(const CheckIn(pains: [kneePain, shoulderPain]));

      await checkIn(const CheckIn(pains: []));

      final pain = await rowsOf(_painCategory);
      expect(pain, hasLength(1));
      expect(pain.single.id, _prePain0Row);
      expect(pain.single.value, 0);
    });

    test('saving a check-in leaves the rows of another day alone', () async {
      await checkIn(const CheckIn(sleep: 5), when: nextDay);

      await checkIn(const CheckIn(sleep: 4));

      final sleep = await rowsOf(_sleepCategory);
      expect(sleep.map((e) => e.id), unorderedEquals([_sleepRow, _sleepNextDayRow]));
      expect(sleep.firstWhere((e) => e.id == _sleepNextDayRow).value, 5);
    });
  });

  group('closing', () {
    test('a closing on the same day does not touch the check-in rows', () async {
      await checkIn(const CheckIn(sleep: 4, pains: [kneePain]));

      await closing(const Closing(effort: 8, pains: [shoulderPain]));

      final pain = await rowsOf(_painCategory);
      expect(pain.map((e) => e.id), unorderedEquals([_prePain0Row, _postPain0Row]));
      final pre = pain.firstWhere((e) => e.id == _prePain0Row);
      expect(pre.value, 6);
      expect(pre.extraData, extra('pre', region: 'joelho', side: 'direito'));
      expect(await rowsOf(_sleepCategory), hasLength(1));
    });

    test('the closing writes effort and pains with moment post', () async {
      await closing(const Closing(effort: 8, pains: [shoulderPain]));

      final effort = await rowsOf(_effortCategory);
      final pain = await rowsOf(_painCategory);

      expect(effort, hasLength(1));
      expect(effort.single.id, _effortRow);
      expect(effort.single.value, 8);
      expect(effort.single.notes, '');
      expect(effort.single.source, 'user');
      expect(effort.single.extraData, extra('post'));
      expect(effort.single.date.isAtSameMomentAs(at), isTrue);

      expect(pain, hasLength(1));
      expect(pain.single.id, _postPain0Row);
      expect(pain.single.value, 3);
      expect(pain.single.extraData, extra('post', region: 'ombro', side: 'ambos'));
    });
  });

  group('validation', () {
    final tooLongNote = List.filled(101, 'a').join();
    final longestNote = List.filled(100, 'a').join();
    final cases = <String, Future<void> Function()>{
      'sleep 0': () => checkIn(const CheckIn(sleep: 0, pains: [kneePain])),
      'sleep 6': () => checkIn(const CheckIn(sleep: 6, pains: [kneePain])),
      'energy 0': () => checkIn(const CheckIn(sleep: 4, energy: 0)),
      'energy 6': () => checkIn(const CheckIn(sleep: 4, energy: 6)),
      'effort 11': () => closing(const Closing(effort: 11, pains: [kneePain])),
      'effort -1': () => closing(const Closing(effort: -1)),
      'pain intensity 0': () => checkIn(
        const CheckIn(
          sleep: 4,
          pains: [
            kneePain,
            Pain(intensity: 0, region: BodyRegion.hip, side: BodySide.left),
          ],
        ),
      ),
      'pain intensity 11': () => closing(
        const Closing(
          effort: 5,
          pains: [Pain(intensity: 11, region: BodyRegion.hip, side: BodySide.left)],
        ),
      ),
      'pain note with 101 characters': () => checkIn(
        CheckIn(
          sleep: 4,
          pains: [
            Pain(
              intensity: 5,
              region: BodyRegion.hip,
              side: BodySide.left,
              note: tooLongNote,
            ),
          ],
        ),
      ),
    };

    test('out of range values throw before anything is written', () async {
      for (final entry in cases.entries) {
        await expectLater(entry.value(), throwsA(isA<ArgumentError>()), reason: entry.key);
      }

      expect(await measurements.getCategoriesOnce(), isEmpty);
      for (final id in [_sleepCategory, _energyCategory, _painCategory, _effortCategory]) {
        expect(await rowsOf(id), isEmpty, reason: id);
      }
    });

    test('values on the edges of the ranges are accepted', () async {
      await checkIn(
        CheckIn(
          sleep: 1,
          energy: 5,
          pains: [
            Pain(
              intensity: 10,
              region: BodyRegion.hip,
              side: BodySide.left,
              note: longestNote,
            ),
          ],
        ),
      );
      await closing(const Closing(effort: 0));

      expect((await rowsOf(_effortCategory)).single.value, 0);
      expect((await rowsOf(_painCategory)).single.value, 10);
    });
  });
}
