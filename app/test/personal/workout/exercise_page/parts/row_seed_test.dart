/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/personal/workout/exercise_page/parts/row_seed.dart';

const _kg = WeightUnit(id: 1, name: 'kg');
const _lb = WeightUnit(id: 2, name: 'lb');

Log _planned() => Log(
  exerciseId: 4,
  routineId: 7,
  iteration: 1,
  slotEntryId: 101,
  repetitions: 10,
  repetitionsTarget: 10,
  weight: 20,
  weightTarget: 20,
  weightUnitObj: _kg,
  rir: 2,
  rirTarget: 2,
);

Log _logged({required num reps, required num weight, WeightUnit unit = _kg, num? rir}) => Log(
  id: 'stored',
  exerciseId: 4,
  routineId: 3,
  iteration: 9,
  slotEntryId: 55,
  repetitions: reps,
  weight: weight,
  weightUnitId: unit.id,
  weightUnitObj: unit,
  rir: rir,
);

void main() {
  test('rows start with the planned values', () {
    final draft = seedDraft(planned: _planned(), sticky: false);

    expect(draft.repetitions, 10);
    expect(draft.weight, 20);
    expect(draft.rir, 2);
    expect(draft.weightUnitId, 1);
  });

  test('the load of the last checked set of the entry carries, reps and RiR stay', () {
    final draft = seedDraft(
      planned: _planned(),
      lastCheckedOfEntry: _logged(reps: 7, weight: 50, unit: _lb, rir: 0),
      sticky: false,
    );

    expect(draft.weight, 50);
    expect(draft.weightUnitId, 2);
    expect(draft.weightUnitObj?.name, 'lb');
    expect(draft.repetitions, 10);
    expect(draft.rir, 2);
  });

  test('sticky values start from the last logged set of the exercise', () {
    final draft = seedDraft(
      planned: _planned(),
      lastOfExercise: _logged(reps: 8, weight: 25, rir: 1),
      sticky: true,
    );

    expect(draft.repetitions, 8);
    expect(draft.weight, 25);
    expect(draft.rir, 1);
  });

  test('sticky values off starts from the plan', () {
    final draft = seedDraft(
      planned: _planned(),
      lastOfExercise: _logged(reps: 8, weight: 25, rir: 1),
      sticky: false,
    );

    expect(draft.repetitions, 10);
    expect(draft.weight, 20);
    expect(draft.rir, 2);
  });

  test('with sticky values the load of the entry wins over the one of the exercise', () {
    final draft = seedDraft(
      planned: _planned(),
      lastCheckedOfEntry: _logged(reps: 9, weight: 22),
      lastOfExercise: _logged(reps: 8, weight: 25, rir: 1),
      sticky: true,
    );

    expect(draft.weight, 22);
    expect(draft.repetitions, 8);
    expect(draft.rir, 1);
  });

  test('a seeded row is a new set of this workout, whatever it was copied from', () {
    final draft = seedDraft(
      planned: _planned(),
      lastCheckedOfEntry: _logged(reps: 9, weight: 22),
      lastOfExercise: _logged(reps: 8, weight: 25, rir: 1),
      sticky: true,
    );

    expect(draft.id, isNull);
    expect(draft.routineId, 7);
    expect(draft.iteration, 1);
    expect(draft.slotEntryId, 101);
  });

  test('a cleared RiR of the last set is copied as cleared', () {
    final draft = seedDraft(
      planned: _planned(),
      lastOfExercise: _logged(reps: 8, weight: 25),
      sticky: true,
    );

    expect(draft.rir, isNull);
  });
}
