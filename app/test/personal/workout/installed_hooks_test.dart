/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/core/app_settings_notifier.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/shared_preferences.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/exercises/providers/exercises_notifier.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/widgets/forms/session.dart';
import 'package:wger/features/routines/widgets/gym_mode/exercise_overview.dart';
import 'package:wger/features/routines/widgets/gym_mode/log_page.dart';
import 'package:wger/features/routines/widgets/gym_mode/summary.dart';
import 'package:wger/features/routines/widgets/gym_mode/timer.dart';
import 'package:wger/personal/wellness/checkin/checkin_hooks.dart';
import 'package:wger/personal/wellness/checkin/checkin_providers.dart';
import 'package:wger/personal/wellness/closing/closing_hooks.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';
import 'package:wger/personal/wellness/data/wellness_repository.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';
import 'package:wger/personal/workout/rest/notice.dart';
import 'package:wger/personal/workout/rest/rest_hooks.dart';
import 'package:wger/personal/workout/version/version_hooks.dart';

import '../../../test_data/exercises.dart';
import 'alternatives/alternatives_harness.dart' show goblinSquat;
import 'exercise_page/exercise_page_harness.dart';
import 'exercise_timer/timer_harness.dart' show TimerHarness, secondsUnit;
import 'rest/rest_harness.dart';

/// Slot entries of the plan day: side raises (prep, `[curta]`), squats
/// (strength, `[curta]` with an alternative), curls left and right (unilateral
/// and stability, `[média]`, the left one without rest) and crunches
/// (prevention, `[completa]`).
const raisesEntry = 11;
const squatsEntry = 21;
const curlsLeftEntry = 31;
const curlsRightEntry = 32;
const crunchesEntry = 41;

/// The plank (dead lift, in the fixture) of [planRoutine] with `withPlank`:
/// one set in seconds, the only one of the day
const plankEntry = 51;

SetConfigData _config(
  Exercise exercise,
  int entry, {
  required num reps,
  required num rest,
  String comment = '',
  RepetitionUnit unit = repetitions,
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
  restTime: rest,
  comment: comment,
  textRepr: unit == repetitions ? '$reps × 20 kg' : '$reps ${unit.name}',
);

Routine _routineOf(List<SlotData> slots) {
  final day = Day(id: dayId, routineId: routineId, name: 'Força A');
  DayData dayData() => DayData(
    iteration: iteration,
    date: DateTime(2026, 11, 18),
    day: day,
    slots: slots,
  );
  return Routine(
    id: routineId,
    created: DateTime(2026, 11, 1),
    name: 'Rotina do plano',
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 31),
    days: [day],
    dayData: [dayData()],
    dayDataGym: [dayData()],
    isHydrated: true,
  );
}

/// A routine in the format of the plan: the block in the slot comment, the
/// version (and the alternative) in the entry comment. Four exercises, one
/// per block; short has the first two, medium the first three. The squats
/// name their alternative with its id, as the Coach writes it. With
/// [withPlank] a fifth exercise, one set in seconds, closes the day.
Routine planRoutine({bool withPlank = false}) => _routineOf([
  SlotData(
    comment: 'Preparo',
    exerciseIds: [testSideRaises.id],
    setConfigs: [
      for (var i = 0; i < 2; i++)
        _config(
          testSideRaises,
          raisesEntry,
          reps: 12,
          rest: 30,
          comment: '[curta]',
        ),
    ],
  ),
  SlotData(
    comment: 'Força',
    exerciseIds: [testSquats.id],
    setConfigs: [
      for (var i = 0; i < 3; i++)
        _config(
          testSquats,
          squatsEntry,
          reps: 10,
          rest: 90,
          comment: '[curta] Alt.: Agachamento taça com halter (412)',
        ),
    ],
  ),
  SlotData(
    comment: 'Unilateral e estabilidade',
    exerciseIds: [testCurls.id],
    setConfigs: [
      for (var i = 0; i < 2; i++) ...[
        _config(
          testCurls,
          curlsLeftEntry,
          reps: 8,
          rest: 0,
          comment: 'Esquerda · [média]',
        ),
        _config(
          testCurls,
          curlsRightEntry,
          reps: 8,
          rest: 60,
          comment: 'Direita · [média]',
        ),
      ],
    ],
  ),
  SlotData(
    comment: 'Prevenção',
    exerciseIds: [testCrunches.id],
    setConfigs: [
      for (var i = 0; i < 2; i++)
        _config(
          testCrunches,
          crunchesEntry,
          reps: 15,
          rest: 45,
          comment: '[completa]',
        ),
    ],
  ),
  if (withPlank)
    SlotData(
      comment: 'Estabilidade',
      exerciseIds: [testDeadLift.id],
      setConfigs: [
        _config(
          testDeadLift,
          plankEntry,
          reps: 30,
          rest: 0,
          comment: '[completa]',
          unit: secondsUnit,
        ),
      ],
    ),
]);

/// A routine written by hand: no comment in the slot nor in the entry
Routine plainRoutine() => _routineOf([
  SlotData(
    comment: '',
    exerciseIds: [testSquats.id],
    setConfigs: [
      for (var i = 0; i < 3; i++) _config(testSquats, squatsEntry, reps: 10, rest: 90),
    ],
  ),
]);

/// The page indexes of the plan day with all four exercises
const raisesPage = 1;
const squatsPage = 2;
const curlsPage = 3;
const crunchesPage = 4;

/// With `withPlank` the plank is the fifth exercise, and the session follows
const plankPage = 5;
const sessionPage = 5;
const plankSessionPage = 6;

/// One call of `saveCheckIn` or `saveClosing`
class SavedWellness {
  final Object answers;
  final DateTime at;
  final int routineId;
  final int dayId;

  SavedWellness(this.answers, this.at, this.routineId, this.dayId);
}

/// The wellness repository at the edge of the workout: writes down what it is
/// asked to save.
class RecordingWellnessRepository extends Fake implements WellnessRepository {
  final checkIns = <SavedWellness>[];
  final closings = <SavedWellness>[];

  @override
  Future<void> saveCheckIn(
    CheckIn checkIn, {
    required DateTime at,
    required int routineId,
    required int dayId,
  }) async => checkIns.add(SavedWellness(checkIn, at, routineId, dayId));

  @override
  Future<void> saveClosing(
    Closing closing, {
    required DateTime at,
    required int routineId,
    required int dayId,
  }) async => closings.add(SavedWellness(closing, at, routineId, dayId));
}

/// The gym mode with the hooks the app installs: no hooks of its own —
/// [openGym] brings none, so `workoutHooksProvider` stays as installed —,
/// the notice service doubled by [RestHarness] and the wellness repository
/// of the check-in and of the closing recorded.
class InstalledHarness extends RestHarness {
  InstalledHarness(super.db, super.restRoutine) {
    // The units of the server, «Seconds» with the id the plan really carries
    repetitionUnits = const [repetitions, secondsUnit];
    when(exerciseRepo.watchAllDrift()).thenAnswer(
      (_) => Stream.value(ExerciseState([...getTestExercises(), goblinSquat])),
    );
    when(sessionRepo.addLocalDrift(any)).thenAnswer((call) async => call.positionalArguments[0]);
    when(sessionRepo.editLocalDrift(any)).thenAnswer((_) async {});
  }

  /// The wellness repository the check-in and the closing save through
  final wellness = RecordingWellnessRepository();

  /// Opens the gym mode on its start page
  Future<void> openStartPage(WidgetTester tester) => openGym(
    tester,
    extraOverrides: [
      noticeServiceProvider.overrideWithValue(noticeService),
      wellnessRepositoryProvider.overrideWith((ref) async => wellness),
    ],
  );

  /// Opens the gym mode and taps the start button
  Future<void> startWorkout(WidgetTester tester) async {
    await openStartPage(tester);
    await tester.tap(find.widgetWithText(FilledButton, 'Começar'));
    await tester.pumpAndSettle();
  }
}

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late InstalledHarness harness;

  // The tests look at the hooks the app installs, not at the empty list the
  // test setup gives the wger tests
  setUp(() => debugInstalledWorkoutHooks = null);
  tearDown(() => debugInstalledWorkoutHooks = const []);

  /// Runs [body] with the database open; the clock is the one of the test
  /// (`fakeAsync`), which `pump` with a duration moves
  void screenTest(
    String description,
    Future<void> Function(WidgetTester tester) body, {
    Routine? routine,
  }) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (
      tester,
    ) async {
      db = (await tester.runAsync(TimerHarness.openDatabase))!;
      addTearDown(db.close);
      harness = InstalledHarness(db, routine ?? planRoutine());
      try {
        await body(tester);
      } finally {
        // The app goes away first, so what it keeps alive ends before the
        // database closes, even when an assertion above failed
        await tester.pumpWidget(const SizedBox());
        await tester.pump(const Duration(seconds: 1));
      }
    });
  }

  Finder row(int entry, int number) => find.byKey(ValueKey('row-${setKey(entry, number)}'));
  Finder bar(int entry, int number) => find.byKey(ValueKey('rest-bar-${setKey(entry, number)}'));
  final anyRow = find.byWidgetPredicate(
    (widget) =>
        widget.key is ValueKey<String> &&
        (widget.key! as ValueKey<String>).value.startsWith('row-'),
  );

  test('the installed hooks are the six, in this order', () {
    final installed = ProviderContainer.test().read(workoutHooksProvider);

    expect(installed, isA<CompositeWorkoutHooks>());
    expect(
      (installed as CompositeWorkoutHooks).hooks.map(
        (hook) => hook.runtimeType,
      ),
      [
        VersionHooks,
        ExercisePageHooks,
        RestHooks,
        AlternativesHooks,
        CheckInHooks,
        ClosingHooks,
      ],
    );
  });

  screenTest('the start page shows the version selector', (tester) async {
    await harness.openStartPage(tester);

    expect(find.text('Versão do treino'), findsOneWidget);
    expect(find.text('Curta · 2 exercícios'), findsOneWidget);
    expect(find.text('Média · 3 exercícios'), findsOneWidget);
    expect(find.text('Completa · 4 exercícios'), findsOneWidget);
  });

  screenTest(
    'choosing short leaves only the short exercises as screens and in the workout menu',
    (tester) async {
      await harness.openStartPage(tester);
      await tester.tap(find.text('Curta · 2 exercícios'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton, 'Começar'));
      await tester.pumpAndSettle();

      await harness.jumpTo(tester, raisesPage);
      expect(row(raisesEntry, 1), findsOneWidget);
      await harness.jumpTo(tester, squatsPage);
      expect(row(squatsEntry, 1), findsOneWidget);
      await harness.jumpTo(tester, curlsPage);
      expect(
        anyRow,
        findsNothing,
        reason: 'the third screen is not an exercise of the short version',
      );
      expect(find.text('Curls'), findsNothing);

      await tester.tap(find.byIcon(Icons.menu));
      await tester.pumpAndSettle();
      final menu = find.byType(ListTile);
      expect(
        find.descendant(of: menu, matching: find.text('Side raises')),
        findsOneWidget,
      );
      expect(
        find.descendant(of: menu, matching: find.text('Squats')),
        findsOneWidget,
      );
      expect(
        find.descendant(of: menu, matching: find.text('Curls')),
        findsNothing,
      );
      expect(
        find.descendant(of: menu, matching: find.text('Crunches')),
        findsNothing,
      );
    },
  );

  screenTest('each exercise is one screen with one row per set', (
    tester,
  ) async {
    await harness.startWorkout(tester);

    await harness.jumpTo(tester, raisesPage);
    expect(row(raisesEntry, 1), findsOneWidget);
    expect(row(raisesEntry, 2), findsOneWidget);
    expect(anyRow, findsNWidgets(2));

    await harness.jumpTo(tester, squatsPage);
    expect(row(squatsEntry, 1), findsOneWidget);
    expect(row(squatsEntry, 2), findsOneWidget);
    expect(row(squatsEntry, 3), findsOneWidget);
    expect(anyRow, findsNWidgets(3));

    // No overview, set or rest screen of wger between the exercises
    for (final page in [raisesPage, squatsPage, curlsPage, crunchesPage]) {
      await harness.jumpTo(tester, page);
      expect(find.byType(ExerciseOverview), findsNothing, reason: 'page $page');
      expect(find.byType(LogPage), findsNothing, reason: 'page $page');
      expect(find.byType(TimerWidget), findsNothing, reason: 'page $page');
      expect(
        find.byType(TimerCountdownWidget),
        findsNothing,
        reason: 'page $page',
      );
      expect(anyRow, findsWidgets, reason: 'page $page is an exercise screen');
    }
  });

  screenTest('the screen shows the block, the instruction and no raw tags', (
    tester,
  ) async {
    await harness.startWorkout(tester);
    await harness.jumpTo(tester, squatsPage);

    expect(find.text('Força'), findsOneWidget);
    expect(find.textContaining('3 séries de 10 repetições'), findsOneWidget);
    expect(find.text('Explicações'), findsOneWidget);
    for (final raw in ['[curta]', '[média]', '[completa]', 'Alt.:']) {
      expect(find.textContaining(raw), findsNothing, reason: raw);
    }
  });

  screenTest(
    'checking a set with rest shows the bar under its row, with zero rest shows none',
    (tester) async {
      await harness.startWorkout(tester);
      await harness.jumpTo(tester, curlsPage);

      // The left side rests zero in the plan
      await harness.checkSet(tester, setKey(curlsLeftEntry, 1));
      expect(bar(curlsLeftEntry, 1), findsNothing);

      // The right side rests 60 s
      await harness.checkSet(tester, setKey(curlsRightEntry, 1));
      expect(bar(curlsRightEntry, 1), findsOneWidget);
      expect(find.text('1:00'), findsOneWidget);
      expect(
        top(tester, bar(curlsRightEntry, 1)),
        greaterThan(
          top(
            tester,
            find.byKey(ValueKey('check-${setKey(curlsRightEntry, 1)}')),
          ),
        ),
        reason: 'the bar is under the row of the set',
      );
      expect(bar(curlsLeftEntry, 1), findsNothing);
    },
  );

  screenTest(
    'the set that completes a strength exercise shows the sixty second transition',
    (tester) async {
      await harness.startWorkout(tester);
      await harness.jumpTo(tester, squatsPage);

      await harness.checkSet(tester, setKey(squatsEntry, 1));
      expect(
        find.text('1:30'),
        findsOneWidget,
        reason: 'the plan rest of the set',
      );
      expect(find.text('Transição para o próximo exercício'), findsNothing);

      await harness.checkSet(tester, setKey(squatsEntry, 2));
      await harness.checkSet(tester, setKey(squatsEntry, 3));

      expect(bar(squatsEntry, 3), findsOneWidget);
      expect(
        find.text('1:00'),
        findsOneWidget,
        reason: 'the transition rests 60 s, not the 90 s',
      );
      expect(find.text('Transição para o próximo exercício'), findsOneWidget);
    },
  );

  screenTest(
    'a routine without plan notes still gets the exercise screen, without block and selector',
    (tester) async {
      await harness.openStartPage(tester);
      expect(find.text('Versão do treino'), findsNothing);
      for (final version in ['short', 'medium', 'full']) {
        expect(
          find.byKey(ValueKey('version-choice-$version')),
          findsNothing,
          reason: version,
        );
      }

      await tester.tap(find.widgetWithText(FilledButton, 'Começar'));
      await tester.pumpAndSettle();
      await harness.jumpTo(tester, 1);

      expect(row(squatsEntry, 1), findsOneWidget);
      expect(row(squatsEntry, 2), findsOneWidget);
      expect(row(squatsEntry, 3), findsOneWidget);
      expect(find.textContaining('3 séries de 10 repetições'), findsOneWidget);
      expect(find.text('Explicações'), findsOneWidget);
      for (final block in [
        'Preparo',
        'Força',
        'Unilateral e estabilidade',
        'Prevenção',
      ]) {
        expect(find.text(block), findsNothing, reason: block);
      }
      expect(find.byType(LogPage), findsNothing);
    },
    routine: plainRoutine(),
  );

  screenTest(
    'the start page stacks the version selector and the check-in card',
    (tester) async {
      await harness.openStartPage(tester);

      expect(find.text('Versão do treino'), findsOneWidget);
      expect(find.text('Check-in (opcional)'), findsOneWidget);
      expect(
        top(tester, find.text('Versão do treino')),
        lessThan(top(tester, find.text('Check-in (opcional)'))),
        reason: 'the sections come in the order of the list',
      );
    },
  );

  Finder startButton(String key) => find.byKey(ValueKey('timer-start-$key'));
  final anyStartButton = find.byWidgetPredicate(
    (widget) =>
        widget.key is ValueKey<String> &&
        (widget.key! as ValueKey<String>).value.startsWith('timer-start-'),
  );

  screenTest('rows in seconds have the start button, rows in reps do not', (
    tester,
  ) async {
    await harness.startWorkout(tester);

    await harness.jumpTo(tester, plankPage);
    expect(startButton(setKey(plankEntry, 1)), findsOneWidget);

    await harness.jumpTo(tester, squatsPage);
    expect(row(squatsEntry, 1), findsOneWidget);
    expect(anyStartButton, findsNothing);
  }, routine: planRoutine(withPlank: true));

  Future<void> openExplanations(WidgetTester tester) async {
    await tester.ensureVisible(find.text('Explicações'));
    await tester.tap(find.text('Explicações'));
    await tester.pumpAndSettle();
  }

  screenTest(
    'tapping an alternative with an id in the sheet swaps the exercise',
    (tester) async {
      await harness.startWorkout(tester);
      await harness.jumpTo(tester, squatsPage);
      expect(find.text('Squats'), findsOneWidget);

      await openExplanations(tester);
      await tester.tap(find.text('Agachamento taça com halter'));
      await tester.pumpAndSettle();

      expect(
        find.text('Agachamento taça com halter'),
        findsOneWidget,
        reason: 'the name on screen',
      );
      expect(find.text('Squats'), findsNothing);
    },
  );

  screenTest('the other-exercise button in the sheet opens the search page', (
    tester,
  ) async {
    await harness.startWorkout(tester);
    await harness.jumpTo(tester, squatsPage);

    await openExplanations(tester);
    await tester.tap(find.text('Fiz outro exercício'));
    await tester.pumpAndSettle();

    expect(find.text('Qual exercício você fez?'), findsOneWidget);
  });

  screenTest(
    'the session page shows the closing section above the session form',
    (tester) async {
      await harness.startWorkout(tester);
      await harness.jumpTo(tester, sessionPage);

      expect(find.text('Esforço geral'), findsOneWidget);
      expect(find.byKey(const ValueKey('save-button')), findsOneWidget);
      expect(
        top(tester, find.text('Esforço geral')),
        lessThan(top(tester, find.byType(SessionForm))),
        reason: 'the section is above the form of wger',
      );
    },
  );

  screenTest(
    'a whole short workout reaches the summary with both sets and both wellness saves',
    (tester) async {
      await tester.runAsync(
        () => PreferenceHelper.asyncPref.setString(PREFS_USER_LOCALE, 'pt'),
      );
      await harness.openStartPage(tester);
      await harness.container(tester).read(appSettingsProvider.future);

      // The check-in, saved before the start
      await tester.tap(find.text('Check-in (opcional)'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('checkin-sleep-4')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('checkin-energy-3')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Sem dor'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton, 'Salvar check-in'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton, 'Começar'));
      await tester.pumpAndSettle();

      // A set in reps, by the check of the row
      await harness.jumpTo(tester, squatsPage);
      await harness.checkSet(tester, setKey(squatsEntry, 1));

      // A set in seconds, by the timer: five of get-ready, then thirty
      await harness.jumpTo(tester, plankPage);
      await tester.ensureVisible(startButton(setKey(plankEntry, 1)));
      await tester.tap(startButton(setKey(plankEntry, 1)));
      await tester.pump();
      await tester.pump(const Duration(seconds: 5));
      await tester.pump(const Duration(seconds: 30));
      await harness.waitUntil(
        tester,
        () => harness.gymState(tester).progressOf(setKey(plankEntry, 1)).done,
        what: 'the set of the plank stored by the end of its count',
      );
      await tester.pump();
      await tester.pump();

      // The closing, saved with the session
      await harness.jumpTo(tester, plankSessionPage);
      await tester.tap(find.byKey(const ValueKey('closing-effort-7')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('save-button')));
      await tester.pumpAndSettle();

      expect(find.byType(WorkoutSummary), findsOneWidget);
      final squatLogs = await harness.storedLogs(tester, testSquats.id);
      expect(squatLogs.map((log) => log.repetitions), [10]);
      final plankLogs = await harness.storedLogs(tester, testDeadLift.id);
      expect(plankLogs.map((log) => log.repetitions), [30]);
      expect(harness.wellness.checkIns, hasLength(1));
      expect((harness.wellness.checkIns.single.answers as CheckIn).sleep, 4);
      expect(harness.wellness.closings, hasLength(1));
      expect((harness.wellness.closings.single.answers as Closing).effort, 7);
    },
    routine: planRoutine(withPlank: true),
  );

  screenTest(
    'ending the workout without coming back keeps the set of the count',
    (tester) async {
      await harness.startWorkout(tester);

      // The count starts, and the user goes to the session page before its end
      await harness.jumpTo(tester, plankPage);
      await tester.ensureVisible(startButton(setKey(plankEntry, 1)));
      await tester.tap(startButton(setKey(plankEntry, 1)));
      await tester.pump();
      await tester.pump(const Duration(seconds: 10));
      await harness.jumpTo(tester, plankSessionPage);
      await tester.pump(const Duration(seconds: 30));
      await harness.waitUntil(
        tester,
        () => harness.gymState(tester).progressOf(setKey(plankEntry, 1)).done,
        what: 'the set of the plank stored by the end of its count',
      );
      await tester.pump();
      await tester.pump();

      await tester.tap(find.byKey(const ValueKey('save-button')));
      await tester.pumpAndSettle();

      expect(find.byType(WorkoutSummary), findsOneWidget);
      final plankLogs = await harness.storedLogs(tester, testDeadLift.id);
      expect(plankLogs.map((log) => log.repetitions), [30]);
    },
    routine: planRoutine(withPlank: true),
  );

  screenTest(
    'a routine without plan notes still offers the check-in and the closing',
    (tester) async {
      await harness.openStartPage(tester);
      expect(find.text('Check-in (opcional)'), findsOneWidget);
      expect(find.text('Versão do treino'), findsNothing);

      await tester.tap(find.widgetWithText(FilledButton, 'Começar'));
      await tester.pumpAndSettle();
      await harness.jumpTo(tester, 2);

      expect(find.text('Esforço geral'), findsOneWidget);
      expect(find.text('Dores depois do treino'), findsOneWidget);
    },
    routine: plainRoutine(),
  );
}
