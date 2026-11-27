/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';
import 'package:wger/personal/workout/rest/notice.dart';
import 'package:wger/personal/workout/rest/rest_hooks.dart';

import '../../../../test_data/exercises.dart';
import '../exercise_page/exercise_page_harness.dart';
import 'rest_harness.mocks.dart';

export '../exercise_page/exercise_page_harness.dart'
    show ExercisePageHarness, routineId, dayId, iteration, setKey;

/// Slot entries of the day: squats in the strength block (three sets, the
/// plan rest of the tests), side raises in the prep block (two sets), dead
/// lifts in a slot without a comment (a routine written by hand) and the
/// curls of the unilateral and stability block, left and right interleaved
/// (the first side rests zero in the plan, the second one 60 s).
const strengthEntry = 111;
const prepEntry = 121;
const unknownEntry = 131;
const leftEntry = 141;
const rightEntry = 142;

/// The tail of [restTestRoutine] with `withTail`: crunches in a prevention
/// block (the plan rest of 45 s is not the transition) and a last strength
/// exercise, so that the unilateral and the prevention exercises are not the
/// last of the day.
const preventionEntry = 151;
const lastEntry = 161;

/// Page indexes with one screen per exercise
const strengthPage = 1;
const prepPage = 2;
const unknownPage = 3;
const unilateralPage = 4;
const preventionPage = 5;

SetConfigData _set(
  Exercise exercise,
  int entry, {
  required num reps,
  required num weight,
  required num rir,
  required num rest,
  String comment = '',
}) => SetConfigData(
  exerciseId: exercise.id,
  exercise: exercise,
  slotEntryId: entry,
  nrOfSets: 1,
  repetitions: reps,
  repetitionsUnitId: repetitions.id,
  repetitionsUnit: repetitions,
  weight: weight,
  weightUnitId: kg.id,
  weightUnit: kg,
  rir: rir,
  restTime: rest,
  comment: comment,
  textRepr: '$reps × $weight kg',
);

/// The routine of the rest tests, built here so the shared fixture stays as
/// it is. [strengthRest] and [prepRest] replace the plan rest of their
/// blocks; [withTail] adds the prevention exercise and a last strength one
/// after the unilateral one.
Routine restTestRoutine({num strengthRest = 90, num prepRest = 150, bool withTail = false}) {
  final day = Day(id: dayId, routineId: routineId, name: 'Força A');
  const sideNote = '[completa] Devagar na descida';

  List<SlotData> slots() => [
    SlotData(
      comment: 'Força',
      exerciseIds: [testSquats.id],
      setConfigs: [
        for (var i = 0; i < 3; i++)
          _set(testSquats, strengthEntry, reps: 10, weight: 20, rir: 2, rest: strengthRest),
      ],
    ),
    SlotData(
      comment: 'Preparo',
      exerciseIds: [testSideRaises.id],
      setConfigs: [
        for (var i = 0; i < 2; i++)
          _set(testSideRaises, prepEntry, reps: 12, weight: 6, rir: 1, rest: prepRest),
      ],
    ),
    SlotData(
      // Without a comment, like a routine written by hand
      comment: '',
      exerciseIds: [testDeadLift.id],
      setConfigs: [
        for (var i = 0; i < 2; i++)
          _set(testDeadLift, unknownEntry, reps: 5, weight: 60, rir: 3, rest: 120),
      ],
    ),
    SlotData(
      comment: 'Unilateral e estabilidade',
      exerciseIds: [testCurls.id],
      setConfigs: [
        for (var i = 0; i < 2; i++) ...[
          _set(
            testCurls,
            leftEntry,
            reps: 8,
            weight: 12,
            rir: 2,
            rest: 0,
            comment: 'Esquerda · $sideNote',
          ),
          _set(
            testCurls,
            rightEntry,
            reps: 8,
            weight: 12,
            rir: 2,
            rest: 60,
            comment: 'Direita · $sideNote',
          ),
        ],
      ],
    ),
    if (withTail) ...[
      SlotData(
        comment: 'Prevenção',
        exerciseIds: [testCrunches.id],
        setConfigs: [
          for (var i = 0; i < 2; i++)
            _set(testCrunches, preventionEntry, reps: 15, weight: 0, rir: 3, rest: 45),
        ],
      ),
      SlotData(
        comment: 'Força',
        exerciseIds: [testBenchPress.id],
        setConfigs: [_set(testBenchPress, lastEntry, reps: 6, weight: 40, rir: 2, rest: 90)],
      ),
    ],
  ];

  DayData dayData() =>
      DayData(iteration: iteration, date: DateTime(2026, 11, 18), day: day, slots: slots());

  return Routine(
    id: routineId,
    created: DateTime(2026, 11, 1),
    name: 'Rotina do descanso',
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 31),
    days: [day],
    dayData: [dayData()],
    dayDataGym: [dayData()],
    isHydrated: true,
  );
}

@GenerateMocks([NoticeService])
class RestHarness extends ExercisePageHarness {
  RestHarness(super.db, this.restRoutine, {super.logRepository}) {
    routine = restRoutine;
    when(
      noticeService.schedule(any, any, title: anyNamed('title'), body: anyNamed('body')),
    ).thenAnswer((_) async {});
    when(noticeService.cancel(any)).thenAnswer((_) async {});
  }

  /// The routine gym mode opens
  final Routine restRoutine;

  /// The notice service of the rest, recording every call
  final noticeService = MockNoticeService();

  /// Opens gym mode for the day with the exercise screens and the rest of
  /// this ticket installed.
  Future<void> openWorkout(WidgetTester tester) => openGym(
    tester,
    hooks: (ref) => CompositeWorkoutHooks([const ExercisePageHooks(), RestHooks(ref)]),
    extraOverrides: [noticeServiceProvider.overrideWithValue(noticeService)],
  );

  /// Shows the page at [index] without moving the clock of the test
  @override
  Future<void> jumpTo(WidgetTester tester, int index) async {
    tester.widget<PageView>(find.byType(PageView)).controller!.jumpToPage(index);
    await tester.pump();
    await tester.pump();
  }

  /// Stores the set [key] by its check, without moving the clock of the test
  /// (no `pumpAndSettle`: with the rest bar alive it walks the clock as far
  /// as its once-a-second timer keeps a frame scheduled). Waits until the
  /// write landed: also the write of a correction, whose check only says
  /// «Série feita» again — not «Salvar», the change still being saved —
  /// after it
  Future<void> checkSet(WidgetTester tester, String key) async {
    await tester.ensureVisible(find.byKey(ValueKey('check-$key')));
    await tester.tap(find.byKey(ValueKey('check-$key')));
    await waitUntil(
      tester,
      () => tipOf(tester, key) == doneTip,
      what: 'the set of $key stored by its check',
    );
    await tester.pump();
    await tester.pump();
  }

  /// Records the vibration calls of the test
  List<MethodCall> installHaptics(WidgetTester tester) {
    final haptics = <MethodCall>[];
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (
      call,
    ) async {
      if (call.method == 'HapticFeedback.vibrate') {
        haptics.add(call);
      }
      return null;
    });
    addTearDown(
      () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        SystemChannels.platform,
        null,
      ),
    );
    return haptics;
  }

  /// The app leaves the view, like a phone screen turned off
  void goBackground(WidgetTester tester) {
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
  }

  /// The app comes back to the view
  void comeBack(WidgetTester tester) {
    // hidden → resumed directly is not a transition the framework allows
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
  }
}

/// The top of [finder] on the screen, to tell what is above what
double top(WidgetTester tester, Finder finder) => tester.getTopLeft(finder).dy;

/// The reps field of the set [key]
Finder repsField(String key) => find.descendant(
  of: find.byKey(ValueKey('reps-$key')),
  matching: find.byType(EditableText),
  matchRoot: true,
);
