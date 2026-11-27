/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/exercises/models/translation.dart';
import 'package:wger/features/exercises/providers/exercises_notifier.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/personal/workout/intro/exercise_details_sheet.dart';

import '../../../../test_data/exercises.dart';
import '../exercise_page/exercise_page_harness.dart';

/// The alternative of the squats the entry comment names, with the id the
/// Coach wrote in it. Not one of the exercises of the shared fixture.
final goblinSquat = Exercise(
  id: 412,
  uuid: '0b8f6f0e-6a53-4b3b-8c43-0f1d2d3c9a12',
  created: DateTime(2026, 1, 1),
  lastUpdate: DateTime(2026, 1, 1),
  category: testCategoryLegs,
  equipment: const [testEquipmentDumbbell],
  muscles: const [tMuscle1],
  musclesSecondary: const [tMuscle2],
  translations: [
    Translation(
      id: 412,
      uuid: '5d0e3b3c-5a77-4d49-9f77-0a4f2f1b7e10',
      created: DateTime(2026, 1, 1),
      name: 'Agachamento taça com halter',
      description: 'Segure o halter junto ao peito.',
      descriptionSource: 'Segure o halter junto ao peito.',
      exerciseId: 412,
      language: testEnglish,
    ),
  ],
);

/// The entry comment of the squats: three alternatives, the second one is
/// already in the workout (side raises, 6) and the third one is not in the
/// local database (999).
const squatsComment =
    '[curta] Alt.: Agachamento taça com halter (412) ou Elevação lateral (6) ou '
    'Leg press (999)';

/// The routine of the swap tests: squats (three sets of 10 repetitions, with
/// alternatives) and side raises (two sets). With [withCurls], a third page
/// of curls (two sets), for the tests that need an exercise unrelated to the
/// other two. [squatsNote] is the entry comment of the squats and
/// [squatsUnit] the unit of their repetitions, with [squatsReps] of them.
Routine buildSwapRoutine({
  bool withCurls = false,
  String squatsNote = squatsComment,
  RepetitionUnit squatsUnit = repetitions,
  num squatsReps = 10,
}) {
  final day = Day(id: dayId, routineId: routineId, name: 'Pernas');

  SetConfigData set(
    Exercise exercise,
    int entry,
    String comment, {
    RepetitionUnit unit = repetitions,
    num reps = 10,
  }) => SetConfigData(
    exerciseId: exercise.id,
    exercise: exercise,
    slotEntryId: entry,
    nrOfSets: 1,
    repetitions: reps,
    repetitionsUnitId: unit.id,
    repetitionsUnit: unit,
    weight: 20,
    weightUnitId: kg.id,
    weightUnit: kg,
    rir: 2,
    comment: comment,
    textRepr: '10 × 20 kg',
  );

  DayData dayData() => DayData(
    iteration: iteration,
    date: DateTime(2026, 11, 19),
    day: day,
    slots: [
      SlotData(
        exerciseIds: [testSquats.id],
        setConfigs: [
          for (var i = 0; i < 3; i++)
            set(testSquats, squatsEntry, squatsNote, unit: squatsUnit, reps: squatsReps),
        ],
      ),
      SlotData(
        exerciseIds: [testSideRaises.id],
        setConfigs: [for (var i = 0; i < 2; i++) set(testSideRaises, leftEntry, '')],
      ),
      if (withCurls)
        SlotData(
          exerciseIds: [testCurls.id],
          setConfigs: [for (var i = 0; i < 2; i++) set(testCurls, curlsEntry, '')],
        ),
    ],
  );

  return Routine(
    id: routineId,
    created: DateTime(2026, 11, 1),
    name: 'Rotina da troca',
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 31),
    days: [day],
    dayData: [dayData()],
    dayDataGym: [dayData()],
    isHydrated: true,
  );
}

/// The gym mode of [ExercisePageHarness] over the routine of the swap tests,
/// with the alternative in the local exercise database, and a doubled search
/// of the wger server that answers [searchResult].
class SwapHarness extends ExercisePageHarness {
  SwapHarness(
    super.db, {
    bool withCurls = false,
    String squatsNote = squatsComment,
    RepetitionUnit squatsUnit = repetitions,
    num squatsReps = 10,
  }) : _swapRoutine = buildSwapRoutine(
         withCurls: withCurls,
         squatsNote: squatsNote,
         squatsUnit: squatsUnit,
         squatsReps: squatsReps,
       ) {
    repetitionUnits = [
      repetitions,
      seconds,
      if (squatsUnit.id != repetitions.id && squatsUnit.id != seconds.id) squatsUnit,
    ];
    when(
      exerciseRepo.watchAllDrift(),
    ).thenAnswer((_) => Stream.value(ExerciseState([...getTestExercises(), goblinSquat])));
    when(
      exerciseRepo.searchExerciseServerWithSearchMode(
        any,
        languageCode: anyNamed('languageCode'),
        searchLanguage: anyNamed('searchLanguage'),
        searchMode: anyNamed('searchMode'),
        categories: anyNamed('categories'),
      ),
    ).thenAnswer((_) async => searchResult);
  }

  final Routine _swapRoutine;

  /// The harness reads `routine` lazily, so the getter's value is the one used
  @override
  Routine get routine => _swapRoutine;

  /// The ids the doubled search of the wger server finds
  List<int> searchResult = const [];

  /// Opens «Explicações» of the exercise on screen
  Future<void> openExplanations(WidgetTester tester) async {
    await tester.ensureVisible(find.text('Explicações'));
    await tester.tap(find.text('Explicações'));
    await tester.pumpAndSettle();
    expect(find.byType(ExerciseDetailsSheet), findsOneWidget);
  }

  /// Taps the alternative called [name] in the explanations
  Future<void> tapAlternative(WidgetTester tester, String name) async {
    await openExplanations(tester);
    await tester.tap(find.text(name));
    await tester.pumpAndSettle();
  }

  /// Taps «Fiz outro exercício» in the explanations: the search opens
  Future<void> tapOtherExercise(WidgetTester tester) async {
    await openExplanations(tester);
    await tester.tap(find.text('Fiz outro exercício'));
    await tester.pumpAndSettle();
  }

  /// Types in the search of the page and taps the result [exerciseId], which
  /// the doubled search finds among [found]
  Future<void> choose(WidgetTester tester, List<int> found, int exerciseId) async {
    searchResult = found;
    await tester.enterText(
      find.descendant(
        of: find.byKey(const Key('field-typeahead')),
        matching: find.byType(EditableText),
      ),
      'agachamento',
    );
    await tester.pump(const Duration(milliseconds: 600));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(Key('exercise-$exerciseId')));
    await tester.pumpAndSettle();
  }

  /// Taps the button with [label] (an answer of the search)
  Future<void> answer(WidgetTester tester, String label) async {
    expect(find.text(label), findsOneWidget, reason: 'the answer «$label» on screen');
    await tester.ensureVisible(find.text(label));
    await tester.tap(find.text(label));
    await tester.pumpAndSettle();
  }
}
