/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/exercises/widgets/autocompleter.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/alternatives/other_exercise_page.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';
import 'package:wger/personal/workout/intro/exercise_details_sheet.dart';

import '../../../../test_data/exercises.dart';
import '../exercise_page/exercise_page_harness.dart';
import '../exercise_timer/timer_harness.dart' show TimerHarness, secondsUnit;
import 'alternatives_harness.dart';

final _now = DateTime(2026, 11, 19, 18, 0);

/// The instruction of the plan, written by hand from the routine of the
/// swap tests: three sets of 10 repetitions without rest
const _repsInstruction = '3 séries de 10 repetições. Entre as séries não há descanso.';

/// The same three sets, «Cada lado»
const _eachSideInstruction =
    '3 séries. Em cada série, faça 10 repetições com um lado e, logo em seguida, 10 com o outro '
    'lado: 20 repetições por série. Entre um lado e o outro não há descanso. Entre as séries não '
    'há descanso.';

/// Three sets of 30 seconds without rest
const _secondsInstruction = '3 séries de 30 segundos. Entre as séries não há descanso.';

const _goblin = 'Agachamento taça com halter';
const _question = 'Agachamento taça com halter é feito do mesmo jeito que Squats?';
const _yes = 'Sim, do mesmo jeito';
const _no = 'Não, é diferente';
const _noTarget =
    'O plano não tem alvo para Agachamento taça com halter. Faça do jeito dele e, em cada '
    'série, escreva o que você fez antes de marcar.';
const _fromPlan = 'Do plano, para Squats';
const _coachNote = 'Desça devagar';

/// The page of the curls, the third one, in the routine with `withCurls`
const curlsPage = 3;

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late SwapHarness harness;

  /// Runs [body] with the gym mode of the swap routine open on the squats,
  /// written with [squatsNote], in [squatsUnit] ([squatsReps] of them); with
  /// [withCurls] the routine has a third page, of curls
  void screenTest(
    String description,
    Future<void> Function(WidgetTester tester) body, {
    bool withCurls = false,
    String squatsNote = squatsComment,
    RepetitionUnit squatsUnit = repetitions,
    num squatsReps = 10,
  }) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (tester) async {
      // The database of the timer knows the unit «Seconds» with its real id
      db = (await tester.runAsync(TimerHarness.openDatabase))!;
      addTearDown(db.close);
      harness = SwapHarness(
        db,
        withCurls: withCurls,
        squatsNote: squatsNote,
        squatsUnit: squatsUnit,
        squatsReps: squatsReps,
      );
      await withClock(Clock.fixed(_now), () async {
        await harness.open(
          tester,
          CompositeWorkoutHooks([const ExercisePageHooks(), AlternativesHooks()]),
        );
        await harness.jumpTo(tester, squatsPage);
        await body(tester);
      });
      // The app goes away first, so the queries it watches end on the fake
      // clock of the test, before the database closes
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(seconds: 1));
    });
  }

  /// [screenTest] with the squats in seconds (30 of them) and a note of the
  /// Coach besides the alternatives
  void secondsTest(String description, Future<void> Function(WidgetTester tester) body) =>
      screenTest(
        description,
        body,
        squatsNote: '$squatsComment · $_coachNote',
        squatsUnit: secondsUnit,
        squatsReps: 30,
      );

  final s1 = setKey(squatsEntry, 1);
  final s2 = setKey(squatsEntry, 2);
  final s3 = setKey(squatsEntry, 3);

  Finder check(String key) => find.byKey(ValueKey('check-$key'));

  /// Taps the check of the row [key] and waits until the write it starts
  /// landed: the row is marked done only after it
  Future<void> tapCheck(WidgetTester tester, String key) async {
    await tester.ensureVisible(check(key));
    await tester.tap(check(key));
    await harness.waitUntil(
      tester,
      () => tipOf(tester, key) == doneTip,
      what: 'the set of $key stored by its check',
    );
    await tester.pumpAndSettle();
  }

  /// Types in the search of the page, taps the result [exerciseId] and, with
  /// [answer], says it is done the same way as the exercise of the
  /// plan (T-142)
  Future<void> searchAndPick(
    WidgetTester tester,
    List<int> found,
    int exerciseId, {
    bool answer = true,
  }) async {
    await harness.choose(tester, found, exerciseId);
    if (answer) {
      await harness.answer(tester, 'Sim, do mesmo jeito');
    }
  }

  ProviderContainer containerOf(WidgetTester tester) => harness.container(tester);

  /// The exercise ids of the log rows of the page [index], by the gym state;
  /// read with the search page over the workout too
  List<int> exerciseIdsOfPage(WidgetTester tester, int index) {
    final container = ProviderScope.containerOf(
      tester.element(find.byType(PageView, skipOffstage: false)),
    );
    return [
      for (final slotPage in container.read(gymStateProvider).pages[index].slotPages)
        if (slotPage.type == SlotPageType.log) slotPage.setConfigData!.exerciseId,
    ];
  }

  /// The exercise ids of the log rows of the squats page, by the gym state
  List<int> exerciseIdsOfSquatsPage(WidgetTester tester) => exerciseIdsOfPage(tester, squatsPage);

  Map<int, int> swapsOf(WidgetTester tester) => {
    for (final swap in containerOf(tester).read(swappedExercisesProvider).entries)
      swap.key: swap.value.id,
  };

  screenTest('tapping the alternative in the sheet swaps the exercise', (tester) async {
    await harness.tapAlternative(tester, 'Agachamento taça com halter');

    expect(exerciseIdsOfSquatsPage(tester), [412, 412, 412]);
    expect(find.byType(ExerciseDetailsSheet), findsNothing);
    expect(find.text('Agachamento taça com halter'), findsOneWidget, reason: 'the name on screen');
    expect(find.text('Squats'), findsNothing);
  });

  screenTest('the unchecked rows of the exercise are swapped too', (tester) async {
    await tapCheck(tester, s1);

    await harness.tapAlternative(tester, 'Agachamento taça com halter');

    expect(check(s2), findsOneWidget);
    expect(check(s3), findsOneWidget);
    final state = harness.gymState(tester);
    expect(state.progressOf(s1).done, isTrue, reason: 'the checked row stays checked');
    expect(state.progressOf(s2).done, isFalse);
    expect(state.progressOf(s3).done, isFalse);
    expect(
      exerciseIdsOfSquatsPage(tester),
      [412, 412, 412],
      reason: 'the rows still to do are the new exercise',
    );
    // The set already logged stays stored with the old exercise
    expect((await harness.storedLogs(tester, testSquats.id)).single.slotEntryId, squatsEntry);
    expect(await harness.storedLogs(tester, 412), isEmpty);
  });

  screenTest('the swap shows the notice with the new name and undo', (tester) async {
    await harness.tapAlternative(tester, 'Agachamento taça com halter');

    expect(find.text('Trocado por Agachamento taça com halter.'), findsOneWidget);
    expect(find.widgetWithText(SnackBarAction, 'Desfazer'), findsOneWidget);
    expect(
      tester.widget<SnackBar>(find.byType(SnackBar)).duration,
      const Duration(seconds: 6),
    );
    expect(swapsOf(tester), {412: testSquats.id});
  });

  screenTest('undo brings the original exercise back and forgets the swap', (tester) async {
    await harness.tapAlternative(tester, 'Agachamento taça com halter');

    await tester.tap(find.text('Desfazer'));
    await tester.pumpAndSettle();

    expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
    expect(find.text('Squats'), findsOneWidget);
    expect(swapsOf(tester), isEmpty);
  });

  screenTest('a swap of a swap undoes to the first original', (tester) async {
    await harness.tapAlternative(tester, 'Agachamento taça com halter');
    await harness.tapOtherExercise(tester);
    await searchAndPick(tester, [testCurls.id], testCurls.id);

    expect(exerciseIdsOfSquatsPage(tester), [4, 4, 4]);
    expect(swapsOf(tester), {testCurls.id: testSquats.id}, reason: 'curls came from squats');

    await tester.tap(find.text('Desfazer'));
    await tester.pumpAndSettle();

    expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
    expect(swapsOf(tester), isEmpty);
  });

  screenTest('swapping to an exercise already in the workout shows the notice without undo', (
    tester,
  ) async {
    await harness.tapAlternative(tester, 'Elevação lateral');

    expect(exerciseIdsOfSquatsPage(tester), [6, 6, 6], reason: 'the swap happens');
    expect(find.text('Trocado por Side raises.'), findsOneWidget);
    expect(find.text('Desfazer'), findsNothing);
    expect(swapsOf(tester), isEmpty);
  });

  screenTest('an alternative missing from the local database shows the warning and swaps nothing', (
    tester,
  ) async {
    await harness.tapAlternative(tester, 'Leg press');

    expect(find.text('Exercício alternativo não encontrado neste aparelho.'), findsOneWidget);
    expect(find.byType(SnackBarAction), findsNothing);
    expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
    expect(swapsOf(tester), isEmpty);
  });

  screenTest('no swap once every set of the exercise is logged', (tester) async {
    for (final key in [s1, s2, s3]) {
      await tapCheck(tester, key);
    }
    const warning = 'As séries deste exercício já foram registradas.';

    await harness.tapAlternative(tester, 'Agachamento taça com halter');

    expect(find.text(warning), findsOneWidget);
    expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
    expect(swapsOf(tester), isEmpty);

    ScaffoldMessenger.of(tester.element(find.byType(Scaffold).first)).clearSnackBars();
    await tester.pumpAndSettle();
    expect(find.text(warning), findsNothing);

    await harness.tapOtherExercise(tester);

    expect(find.text(warning), findsOneWidget);
    expect(find.text('Qual exercício você fez?'), findsNothing, reason: 'the page does not open');
    expect(find.byType(ExerciseAutocompleter), findsNothing);
    expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
  });

  screenTest(
    'the other-exercise button opens the search page with the name of the current exercise',
    (tester) async {
      await harness.tapOtherExercise(tester);

      expect(find.text('Qual exercício você fez?'), findsOneWidget);
      expect(find.text('No lugar de: Squats'), findsOneWidget);
      expect(find.byType(ExerciseAutocompleter), findsOneWidget);
      expect(find.text('A troca vale só para este treino. O plano não muda.'), findsOneWidget);
    },
  );

  screenTest('picking an exercise in the search swaps it and closes the page', (tester) async {
    await harness.tapOtherExercise(tester);

    await searchAndPick(tester, [412], 412);

    expect(find.text('Qual exercício você fez?'), findsNothing);
    expect(exerciseIdsOfSquatsPage(tester), [412, 412, 412]);
    expect(find.text('Agachamento taça com halter'), findsOneWidget, reason: 'the name on screen');
    expect(find.text('Trocado por Agachamento taça com halter.'), findsOneWidget);
    expect(find.widgetWithText(SnackBarAction, 'Desfazer'), findsOneWidget);
    expect(swapsOf(tester), {412: testSquats.id});
  });

  screenTest('closing the search page swaps nothing', (tester) async {
    await harness.tapOtherExercise(tester);

    await tester.tap(find.byIcon(Icons.close));
    await tester.pumpAndSettle();

    expect(find.text('Qual exercício você fez?'), findsNothing);
    expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
    expect(find.byType(SnackBar), findsNothing);
    expect(swapsOf(tester), isEmpty);
  });

  screenTest('picking the same exercise changes nothing and shows no notice', (tester) async {
    await harness.tapOtherExercise(tester);

    await searchAndPick(tester, [testSquats.id], testSquats.id, answer: false);

    expect(find.text('Qual exercício você fez?'), findsNothing, reason: 'the page closes');
    expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
    expect(find.byType(SnackBar), findsNothing);
    expect(swapsOf(tester), isEmpty);
  });

  screenTest('two origins that end on the same exercise leave nothing to undo', (tester) async {
    await harness.tapAlternative(tester, 'Agachamento taça com halter');
    expect(swapsOf(tester), {412: testSquats.id});

    await harness.jumpTo(tester, sideRaisesPage);
    await harness.tapOtherExercise(tester);
    await searchAndPick(tester, [412], 412);

    expect(exerciseIdsOfPage(tester, squatsPage), [412, 412, 412]);
    expect(exerciseIdsOfPage(tester, sideRaisesPage), [412, 412]);
    expect(find.text('Trocado por Agachamento taça com halter.'), findsOneWidget);
    expect(find.text('Desfazer'), findsNothing);
    expect(swapsOf(tester), isEmpty, reason: 'undoing 412 would confuse the two pages');
  });

  screenTest('the swap after two origins converged undoes to the shared exercise', (tester) async {
    await harness.tapAlternative(tester, 'Agachamento taça com halter');
    await harness.jumpTo(tester, sideRaisesPage);
    await harness.tapOtherExercise(tester);
    await searchAndPick(tester, [412], 412);

    await harness.tapOtherExercise(tester);
    await searchAndPick(tester, [testCurls.id], testCurls.id);

    expect(exerciseIdsOfPage(tester, squatsPage), [4, 4, 4]);
    expect(exerciseIdsOfPage(tester, sideRaisesPage), [4, 4]);
    expect(swapsOf(tester), {testCurls.id: 412});

    await tester.tap(find.text('Desfazer'));
    await tester.pumpAndSettle();

    expect(exerciseIdsOfPage(tester, squatsPage), [412, 412, 412]);
    expect(exerciseIdsOfPage(tester, sideRaisesPage), [412, 412]);
    expect(swapsOf(tester), isEmpty);
  });

  screenTest(
    'a collision of two origins keeps the undo of the swaps of other exercises',
    (tester) async {
      // Curls (4) become dead lift (3) on their own page, and stay undoable
      await harness.jumpTo(tester, curlsPage);
      await harness.tapOtherExercise(tester);
      await searchAndPick(tester, [testDeadLift.id], testDeadLift.id);
      expect(swapsOf(tester), {testDeadLift.id: testCurls.id});

      // Squats (5) and side raises (6) end on the same exercise (412)
      await harness.jumpTo(tester, squatsPage);
      await harness.tapAlternative(tester, 'Agachamento taça com halter');
      await harness.jumpTo(tester, sideRaisesPage);
      await harness.tapOtherExercise(tester);
      await searchAndPick(tester, [412], 412);

      expect(exerciseIdsOfPage(tester, squatsPage), [412, 412, 412]);
      expect(exerciseIdsOfPage(tester, sideRaisesPage), [412, 412]);
      expect(find.text('Trocado por Agachamento taça com halter.'), findsOneWidget);
      expect(find.text('Desfazer'), findsNothing);
      expect(
        swapsOf(tester),
        {testDeadLift.id: testCurls.id},
        reason: 'only the collided exercise is forgotten, the other swap stays',
      );

      // The next swap of the dead lift still undoes to the curls
      await harness.jumpTo(tester, curlsPage);
      await harness.tapOtherExercise(tester);
      await searchAndPick(tester, [testBenchPress.id], testBenchPress.id);
      expect(exerciseIdsOfPage(tester, curlsPage), [1, 1]);
      expect(swapsOf(tester), {testBenchPress.id: testCurls.id});

      await tester.tap(find.text('Desfazer'));
      await tester.pumpAndSettle();

      expect(exerciseIdsOfPage(tester, curlsPage), [4, 4]);
      expect(exerciseIdsOfPage(tester, squatsPage), [412, 412, 412]);
      expect(exerciseIdsOfPage(tester, sideRaisesPage), [412, 412]);
      expect(swapsOf(tester), isEmpty);
    },
    withCurls: true,
  );

  screenTest('the remembered swaps are cleared when the workout ends', (tester) async {
    await harness.tapAlternative(tester, 'Agachamento taça com halter');
    expect(swapsOf(tester), {412: testSquats.id});

    containerOf(tester).read(gymStateProvider.notifier).clear();
    await tester.pumpAndSettle();

    expect(swapsOf(tester), isEmpty);
  });

  group('after a swap: instruction, explanations and timer (T-142)', () {
    final rows = [s1, s2, s3];

    Finder timerButton(String key) => find.byKey(ValueKey('timer-start-$key'));

    Finder onSearchPage(String text) =>
        find.descendant(of: find.byType(OtherExercisePage), matching: find.text(text));

    /// The top of the first widget [finder] finds
    double topOf(WidgetTester tester, Finder finder) => tester.getTopLeft(finder.first).dy;

    Future<void> closeSheet(WidgetTester tester) async {
      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();
      expect(find.byType(ExerciseDetailsSheet), findsNothing);
    }

    Future<void> undo(WidgetTester tester) async {
      await tester.tap(find.text('Desfazer'));
      await tester.pumpAndSettle();
    }

    /// The screen of the squats with the instruction of the plan and the timer
    /// of every row: what the plan asks
    void expectPlanInstructionWithTimer(WidgetTester tester) {
      expect(find.text(_secondsInstruction), findsOneWidget);
      expect(find.text(_noTarget), findsNothing);
      for (final key in rows) {
        expect(timerButton(key), findsOneWidget, reason: 'the timer of $key');
      }
    }

    group('swap for an alternative of the plan', () {
      screenTest('an exercise «Cada lado» keeps the instruction of the plan, with the new name', (
        tester,
      ) async {
        await harness.tapAlternative(tester, _goblin);

        expect(exerciseIdsOfSquatsPage(tester), [412, 412, 412]);
        expect(find.text(_goblin), findsOneWidget, reason: 'the name on screen');
        expect(find.text(_eachSideInstruction), findsOneWidget);
      }, squatsNote: 'Cada lado · $squatsComment');

      secondsTest('an exercise in seconds keeps the instruction of the plan and the timer', (
        tester,
      ) async {
        await harness.tapAlternative(tester, _goblin);

        expect(exerciseIdsOfSquatsPage(tester), [412, 412, 412]);
        expect(find.text(_goblin), findsOneWidget, reason: 'the name on screen');
        expectPlanInstructionWithTimer(tester);
      });
    });

    group('swap by the search', () {
      screenTest('the chosen exercise brings the question with the instruction of the plan', (
        tester,
      ) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);

        expect(onSearchPage(_question), findsOneWidget);
        expect(onSearchPage(_repsInstruction), findsOneWidget);
        expect(
          topOf(tester, onSearchPage(_question)),
          lessThan(topOf(tester, onSearchPage(_repsInstruction))),
          reason: 'the instruction right below the question',
        );
        expect(onSearchPage(_yes), findsOneWidget);
        expect(onSearchPage(_no), findsOneWidget);
        expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5], reason: 'nothing swapped yet');
      });

      screenTest('closing the page without an answer swaps nothing', (tester) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);
        expect(onSearchPage(_question), findsOneWidget);

        await tester.tap(find.byIcon(Icons.close));
        await tester.pumpAndSettle();

        expect(find.byType(OtherExercisePage), findsNothing);
        expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
        expect(find.byType(SnackBar), findsNothing);
        expect(find.text(_repsInstruction), findsOneWidget);
      });

      secondsTest('«Sim, do mesmo jeito» leaves the screen as the swap for an alternative', (
        tester,
      ) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);

        await harness.answer(tester, _yes);

        expect(find.byType(OtherExercisePage), findsNothing);
        expect(exerciseIdsOfSquatsPage(tester), [412, 412, 412]);
        expect(find.text(_goblin), findsOneWidget, reason: 'the name on screen');
        expect(find.text('Trocado por Agachamento taça com halter.'), findsOneWidget);
        expectPlanInstructionWithTimer(tester);
      });

      secondsTest('«Não, é diferente» says there is no target and takes the timer away', (
        tester,
      ) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);

        await harness.answer(tester, _no);

        expect(find.byType(OtherExercisePage), findsNothing);
        expect(exerciseIdsOfSquatsPage(tester), [412, 412, 412]);
        expect(find.text(_goblin), findsOneWidget, reason: 'the name on screen');
        expect(find.text(_noTarget), findsOneWidget);
        expect(find.text(_secondsInstruction), findsNothing);
        for (final key in rows) {
          expect(timerButton(key), findsNothing, reason: 'no timer on $key');
          expect(find.byKey(ValueKey('reps-$key')), findsOneWidget, reason: 'the field stays');
        }

        // Checking by hand still logs the set
        await tapCheck(tester, rows.first);
        expect(harness.gymState(tester).progressOf(rows.first).done, isTrue);
      });
    });

    group('a count of the plan already running at a swap done another way', () {
      Finder stopButton(String key) => find.byKey(ValueKey('timer-stop-$key'));

      Finder loadField(String key) => find.descendant(
        of: find.byKey(ValueKey('load-$key')),
        matching: find.byType(EditableText),
        matchRoot: true,
      );

      /// Taps ▶ of the row [key]: the count of the plan runs
      Future<void> startCount(WidgetTester tester, String key) async {
        await tester.ensureVisible(timerButton(key));
        await tester.tap(timerButton(key));
        await tester.pump();
        expect(stopButton(key), findsOneWidget, reason: 'the count runs');
      }

      /// Swaps the squats for the goblet squat by the search, «Não, é diferente»
      Future<void> swapDoneAnotherWay(WidgetTester tester) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);
        await harness.answer(tester, _no);
        expect(find.text(_noTarget), findsOneWidget);
      }

      secondsTest('stops, and the set of the new exercise waits for the check by hand', (
        tester,
      ) async {
        final key = rows.first;
        await startCount(tester, key);

        await swapDoneAnotherWay(tester);

        expect(stopButton(key), findsNothing, reason: 'the count of the plan is gone');
        expect(timerButton(key), findsNothing);
        expect(find.byKey(ValueKey('reps-$key')), findsOneWidget, reason: 'the field is back');

        // The load the user did with the new exercise, written while the count
        // of the plan would still be running
        await tester.enterText(loadField(key), '25');
        await tester.testTextInput.receiveAction(TextInputAction.done);
        await tester.pump();
        // Past the end of the count of the plan: preparation and 30 seconds.
        // The count was cancelled by the swap, so nothing is in flight
        await tester.pump(const Duration(seconds: 36));
        await tester.pumpAndSettle();

        expect(harness.gymState(tester).progressOf(key).done, isFalse, reason: 'not checked');
        expect(await harness.storedLogs(tester, 412), isEmpty);

        // Checking by hand logs the set, with what the user wrote
        await tapCheck(tester, key);
        expect(harness.gymState(tester).progressOf(key).done, isTrue);
        expect((await harness.storedLogs(tester, 412)).single.weight, 25);
      });

      secondsTest('«Desfazer» brings back the start of the count, not the old count', (
        tester,
      ) async {
        await startCount(tester, rows.first);
        await swapDoneAnotherWay(tester);

        await undo(tester);

        expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
        expect(stopButton(rows.first), findsNothing);
        expectPlanInstructionWithTimer(tester);
      });
    });

    group('explanations after a swap', () {
      secondsTest('the note and the alternatives of the plan come under the title of the plan', (
        tester,
      ) async {
        await harness.openExplanations(tester);
        expect(find.text(_fromPlan), findsNothing, reason: 'no title before a swap');
        await closeSheet(tester);

        await harness.tapAlternative(tester, _goblin);
        await harness.openExplanations(tester);

        expect(find.text(_fromPlan), findsOneWidget);
        expect(topOf(tester, find.text(_fromPlan)), lessThan(topOf(tester, find.text(_coachNote))));
        expect(
          topOf(tester, find.text(_fromPlan)),
          lessThan(topOf(tester, find.text('Máquina ocupada? Troque por:'))),
        );
        expect(
          find.textContaining('Segure o halter junto ao peito.', findRichText: true),
          findsOneWidget,
          reason: 'the description of the new exercise',
        );
      });

      secondsTest('a swap by the search done another way brings the title too', (tester) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);
        await harness.answer(tester, _no);

        await harness.openExplanations(tester);

        expect(find.text(_fromPlan), findsOneWidget);
        expect(topOf(tester, find.text(_fromPlan)), lessThan(topOf(tester, find.text(_coachNote))));
      });
    });

    secondsTest('«Desfazer» after a swap done another way brings everything back', (tester) async {
      await harness.tapOtherExercise(tester);
      await harness.choose(tester, [412], 412);
      await harness.answer(tester, _no);
      expect(find.text(_noTarget), findsOneWidget);

      await undo(tester);

      expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
      expectPlanInstructionWithTimer(tester);
      await harness.openExplanations(tester);
      expect(find.text(_fromPlan), findsNothing);
      expect(find.text(_coachNote), findsOneWidget);
    });

    group('a new swap after one done another way', () {
      secondsTest('the alternative of the plan brings the instruction of the plan back', (
        tester,
      ) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [testCurls.id], testCurls.id);
        await harness.answer(tester, _no);
        expect(find.text(_noTarget.replaceAll(_goblin, 'Curls')), findsOneWidget);

        await harness.tapAlternative(tester, _goblin);

        expect(exerciseIdsOfSquatsPage(tester), [412, 412, 412]);
        expectPlanInstructionWithTimer(tester);
      });

      secondsTest('the search asks again, about the exercise of the plan', (tester) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);
        await harness.answer(tester, _no);

        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [testCurls.id], testCurls.id);

        expect(onSearchPage('Curls é feito do mesmo jeito que Squats?'), findsOneWidget);
        expect(onSearchPage(_secondsInstruction), findsOneWidget);

        await harness.answer(tester, _yes);

        expect(exerciseIdsOfSquatsPage(tester), [4, 4, 4]);
        expectPlanInstructionWithTimer(tester);
      });

      secondsTest('the explanations after a second swap still name the exercise of the plan', (
        tester,
      ) async {
        await harness.tapAlternative(tester, _goblin);
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [testCurls.id], testCurls.id);
        await harness.answer(tester, _yes);

        await harness.openExplanations(tester);

        expect(find.text(_fromPlan), findsOneWidget);
        expect(find.text('Do plano, para $_goblin'), findsNothing);
      });

      secondsTest('«Desfazer» after a second swap brings the plan back, timer included', (
        tester,
      ) async {
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [412], 412);
        await harness.answer(tester, _no);
        await harness.tapOtherExercise(tester);
        await harness.choose(tester, [testCurls.id], testCurls.id);
        await harness.answer(tester, _yes);

        await undo(tester);

        expect(exerciseIdsOfSquatsPage(tester), [5, 5, 5]);
        expectPlanInstructionWithTimer(tester);
      });
    });
  });
}
