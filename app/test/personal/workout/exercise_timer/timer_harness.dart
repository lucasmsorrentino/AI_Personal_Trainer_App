/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';

import '../../../../test_data/exercises.dart';
import '../exercise_page/exercise_page_harness.dart'
    show ExercisePageHarness, dayId, iteration, kg, repetitions, routineId, seconds;
import '../rest/rest_harness.dart' show RestHarness;

export '../exercise_page/exercise_page_harness.dart' show iteration, routineId, setKey;
export '../rest/rest_harness.dart' show repsField, top;

/// The old name of the `seconds` of the exercise page harness, kept for the
/// tests that import it from here
const secondsUnit = seconds;

/// Slot entries of the day: side raises in seconds, 20 to 30 (three sets),
/// curls on each side (two sets), dead lifts left and right (two sets each,
/// interleaved as wger sends them), crunches in seconds with a target and no
/// top (one set), bench press in repetitions (two sets) and squats
/// alternating (one set).
const plankEntry = 411;
const eachEntry = 421;
const leftEntry = 431;
const rightEntry = 432;
const noTopEntry = 441;
const repsEntry = 451;
const alternatingEntry = 461;

/// Page indexes with one screen per exercise
const plankPage = 1;
const eachPage = 2;
const sidesPage = 3;
const noTopPage = 4;
const repsPage = 5;
const alternatingPage = 6;

SetConfigData _set(
  Exercise exercise,
  int entry, {
  required num reps,
  num? maxReps,
  RepetitionUnit unit = seconds,
  num rest = 60,
  String comment = '',
}) => SetConfigData(
  exerciseId: exercise.id,
  exercise: exercise,
  slotEntryId: entry,
  nrOfSets: 1,
  repetitions: reps,
  maxRepetitions: maxReps,
  repetitionsUnitId: unit.id,
  repetitionsUnit: unit,
  weight: 0,
  weightUnitId: kg.id,
  weightUnit: kg,
  rir: 2,
  restTime: rest,
  comment: comment,
  textRepr: '$reps ${unit.name}',
);

/// The routine of the timer tests, built here so the shared fixture stays as
/// it is
Routine timerTestRoutine() {
  final day = Day(id: dayId, routineId: routineId, name: 'Estabilidade');

  List<SlotData> slots() => [
    SlotData(
      exerciseIds: [testSideRaises.id],
      setConfigs: [
        for (var i = 0; i < 3; i++)
          _set(testSideRaises, plankEntry, reps: 20, maxReps: 30, rest: 60),
      ],
    ),
    SlotData(
      exerciseIds: [testCurls.id],
      setConfigs: [
        for (var i = 0; i < 2; i++)
          _set(
            testCurls,
            eachEntry,
            reps: 20,
            maxReps: 30,
            rest: 45,
            comment: 'Cada lado · [média] Segure firme',
          ),
      ],
    ),
    SlotData(
      exerciseIds: [testDeadLift.id],
      setConfigs: [
        for (var i = 0; i < 2; i++) ...[
          _set(
            testDeadLift,
            leftEntry,
            reps: 20,
            maxReps: 30,
            rest: 0,
            comment: 'Esquerda · [média] Segure firme',
          ),
          _set(
            testDeadLift,
            rightEntry,
            reps: 20,
            maxReps: 30,
            rest: 45,
            comment: 'Direita · [média] Segure firme',
          ),
        ],
      ],
    ),
    SlotData(
      exerciseIds: [testCrunches.id],
      setConfigs: [_set(testCrunches, noTopEntry, reps: 45, rest: 30)],
    ),
    SlotData(
      exerciseIds: [testBenchPress.id],
      setConfigs: [
        for (var i = 0; i < 2; i++)
          _set(
            testBenchPress,
            repsEntry,
            reps: 10,
            unit: repetitions,
            rest: 90,
          ),
      ],
    ),
    SlotData(
      exerciseIds: [testSquats.id],
      setConfigs: [
        _set(
          testSquats,
          alternatingEntry,
          reps: 20,
          maxReps: 30,
          rest: 45,
          comment: 'Alternado · [média] Troque a cada repetição',
        ),
      ],
    ),
  ];

  DayData dayData() => DayData(
    iteration: iteration,
    date: DateTime(2026, 11, 19),
    day: day,
    slots: slots(),
  );

  return Routine(
    id: routineId,
    created: DateTime(2026, 11, 1),
    name: 'Rotina do timer',
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 31),
    days: [day],
    dayData: [dayData()],
    dayDataGym: [dayData()],
    isHydrated: true,
  );
}

/// The gym mode with the exercise screens and the rest, over the routine of
/// the timer, with the notice service doubled (see [RestHarness]).
class TimerHarness extends RestHarness {
  TimerHarness(DriftPowersyncDatabase db) : super(db, timerTestRoutine());

  /// A fresh database with the units of the server, «Seconds» among them
  /// with its real id (see [ExercisePageHarness.openDatabase])
  static Future<DriftPowersyncDatabase> openDatabase() => ExercisePageHarness.openDatabase();

  /// Stores a set in seconds of an earlier workout: the value «valores da
  /// última série» starts from
  Future<void> addEarlierSecondsLog(
    WidgetTester tester, {
    required int exerciseId,
    required int slotEntryId,
    required DateTime date,
    required num seconds,
  }) async {
    final log = Log(
      exerciseId: exerciseId,
      routineId: routineId,
      iteration: iteration,
      slotEntryId: slotEntryId,
      repetitions: seconds,
      repetitionsUnitId: secondsUnit.id,
      weight: 0,
      date: date,
    );
    await tester.runAsync(() => db.into(db.workoutLogTable).insert(log.toCompanion()));
  }
}
