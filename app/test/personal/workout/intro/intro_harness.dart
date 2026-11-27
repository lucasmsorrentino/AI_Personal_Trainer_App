/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/exercises/providers/exercise_repository.dart';
import 'package:wger/features/exercises/providers/exercises_notifier.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/parts/exercise_intro.dart';
import 'package:wger/personal/workout/intro/alternative_action.dart';
import 'package:wger/personal/workout/intro/exercise_details_sheet.dart';

import '../../../../test_data/exercises.dart';
import 'intro_harness.mocks.dart';

@GenerateMocks([ExerciseRepository])
const introRepetitions = RepetitionUnit(id: 1, name: 'Repetitions');

/// The unit «Seconds» of the server, with the id the plan really carries:
/// 3, written out so a wrong id in the code under test is not copied to
/// the fixture
const introSeconds = RepetitionUnit(id: 3, name: 'Seconds');

const _dayId = 3;
const _iteration = 1;
final _date = DateTime(2026, 11, 19);

SetConfigData introConfig(
  Exercise exercise,
  int entry, {
  String comment = '',
  num? reps,
  num? maxReps,
  num? rest,
  RepetitionUnit unit = introRepetitions,
}) => SetConfigData(
  exerciseId: exercise.id,
  exercise: exercise,
  slotEntryId: entry,
  repetitions: reps,
  maxRepetitions: maxReps,
  restTime: rest,
  repetitionsUnitId: unit.id,
  repetitionsUnit: unit,
  comment: comment,
);

SlotPageEntry introLog(String key, SetConfigData config) => SlotPageEntry(
  type: SlotPageType.log,
  pageIndex: 1,
  setIndex: 0,
  key: key,
  setConfigData: config,
);

PageEntry introPage(List<SlotPageEntry> slotPages, {String key = 'slot:101:1'}) =>
    PageEntry(type: PageType.set, pageIndex: 1, key: key, slotPages: slotPages);

SlotData introSlot(String comment, List<SetConfigData> configs) => SlotData(
  comment: comment,
  exerciseIds: {for (final config in configs) config.exerciseId}.toList(),
  setConfigs: configs,
);

/// The gym state of a day whose slots are [slots]; the intro reads the slot
/// comment of its page from here.
GymModeState introState({List<SlotData> slots = const []}) {
  final day = Day(id: _dayId, routineId: 7, name: 'Pernas');
  final dayData = DayData(iteration: _iteration, date: _date, day: day, slots: slots);
  final routine = Routine(
    id: 7,
    name: 'Rotina do intro',
    created: DateTime(2026, 11, 1),
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 31),
    days: [day],
    dayData: [dayData],
    dayDataGym: [dayData],
    isHydrated: true,
  );
  return GymModeState(routine: routine, dayId: _dayId, iteration: _iteration);
}

/// The exercise catalogue through its own boundary, the repository: the real
/// `Exercises` notifier reads it, the test catalogue answers
MockExerciseRepository _catalogueRepo() {
  final repo = MockExerciseRepository();
  when(repo.watchAllDrift()).thenAnswer((_) => Stream.value(ExerciseState(getTestExercises())));
  return repo;
}

/// Mounts [ExerciseIntro] of [page] in [locale], over the gym state [state]
Future<void> pumpIntro(
  WidgetTester tester, {
  required PageEntry page,
  GymModeState? state,
  Locale locale = const Locale('pt'),
}) async {
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        gymStateProvider.overrideWithValue(state ?? introState()),
        exerciseRepositoryProvider.overrideWithValue(_catalogueRepo()),
      ],
      child: MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: SingleChildScrollView(child: ExerciseIntro(page: page)),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

/// Taps «Explicações» on a mounted intro and waits for the sheet
Future<void> openExplanations(WidgetTester tester) async {
  expect(find.text('Explicações'), findsOneWidget, reason: 'the explanations button');
  await tester.tap(find.text('Explicações'));
  await tester.pumpAndSettle();
  expect(find.byType(ExerciseDetailsSheet), findsOneWidget);
}

/// A screen whose only button opens the details sheet of [rows] — the seam
/// the tests use to hand the actions to the sheet. [onHostContext] hands
/// over the context that opens the sheet, so a test can demand the actions
/// receive that same context.
class IntroSheetHost extends StatelessWidget {
  const IntroSheetHost({
    super.key,
    required this.rows,
    this.onAlternative,
    this.onOtherExercise,
    this.onHostContext,
  });

  final List<SetRowInfo> rows;
  final AlternativePick? onAlternative;
  final OtherExercisePick? onOtherExercise;
  final void Function(BuildContext context)? onHostContext;

  @override
  Widget build(BuildContext context) {
    onHostContext?.call(context);
    return Scaffold(
      body: Center(
        child: FilledButton(
          key: const ValueKey('open-sheet'),
          onPressed: () => showExerciseDetailsSheet(
            context: context,
            rows: rows,
            onAlternative: onAlternative,
            onOtherExercise: onOtherExercise,
          ),
          child: const Text('abrir'),
        ),
      ),
    );
  }
}

Future<void> pumpSheetHost(
  WidgetTester tester, {
  required List<SetRowInfo> rows,
  AlternativePick? onAlternative,
  OtherExercisePick? onOtherExercise,
  void Function(BuildContext context)? onHostContext,
}) async {
  await tester.pumpWidget(
    ProviderScope(
      overrides: [exerciseRepositoryProvider.overrideWithValue(_catalogueRepo())],
      child: MaterialApp(
        locale: const Locale('pt'),
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: IntroSheetHost(
          rows: rows,
          onAlternative: onAlternative,
          onOtherExercise: onOtherExercise,
          onHostContext: onHostContext,
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  await tester.tap(find.byKey(const ValueKey('open-sheet')));
  await tester.pumpAndSettle();
  expect(find.byType(ExerciseDetailsSheet), findsOneWidget);
}

/// The rows of [sets] sets of one entry, as the exercise screen shows them
List<SetRowInfo> introRows(
  SetConfigData config,
  int sets, {
  PlanSide side = PlanSide.none,
}) => [
  for (var n = 1; n <= sets; n++)
    SetRowInfo(
      key: 'log:${config.slotEntryId}:$n',
      config: config,
      number: n,
      side: side,
      showExerciseName: false,
      done: false,
    ),
];
