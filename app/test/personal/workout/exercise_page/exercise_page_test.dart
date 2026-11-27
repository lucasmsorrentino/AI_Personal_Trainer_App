/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/widgets/gym_mode/timer.dart';
import 'package:wger/features/routines/widgets/gym_mode/workout_menu.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';

import '../../../../test_data/exercises.dart';
import 'exercise_page_harness.dart';

/// A Wednesday evening, a week after the earlier workouts of the tests
final _now = DateTime(2026, 11, 18, 18, 0);

const _checkTip = 'Marcar a série';
const _saveTip = 'Salvar';

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late ExercisePageHarness harness;

  /// Runs [body] with the database open, the clock fixed at [_now]
  void screenTest(String description, Future<void> Function(WidgetTester tester) body) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (tester) async {
      db = (await tester.runAsync(ExercisePageHarness.openDatabase))!;
      addTearDown(db.close);
      harness = ExercisePageHarness(db);
      await withClock(Clock.fixed(_now), () => body(tester));
      // The app goes away first, so the queries it watches end on the fake
      // clock of the test, before the database closes
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(seconds: 1));
    });
  }

  Finder field(String kind, String key) => find.descendant(
    of: find.byKey(ValueKey('$kind-$key')),
    matching: find.byType(EditableText),
    matchRoot: true,
  );

  String textOf(WidgetTester tester, String kind, String key) =>
      tester.widget<EditableText>(field(kind, key)).controller.text;

  Finder check(String key) => find.byKey(ValueKey('check-$key'));

  Future<void> type(WidgetTester tester, String kind, String key, String text) async {
    await tester.enterText(field(kind, key), text);
    await tester.pumpAndSettle();
  }

  /// Taps the check of the row [key] and waits until its recording settled:
  /// the row is marked done, or — when the test expects a refusal — the
  /// [refusal] it shows is on screen
  Future<void> tapCheck(WidgetTester tester, String key, {String? refusal}) async {
    await tester.ensureVisible(check(key));
    await tester.tap(check(key));
    await harness.waitUntil(
      tester,
      () =>
          tipOf(tester, key) == doneTip ||
          (refusal != null && find.text(refusal).evaluate().isNotEmpty),
      what: 'the check of $key settled: stored${refusal == null ? '' : ' or refused'}',
    );
    await tester.pumpAndSettle();
  }

  Future<void> openAt(WidgetTester tester, int page, {ExercisePageHooks? hooks}) async {
    await harness.open(tester, hooks ?? const ExercisePageHooks());
    await harness.jumpTo(tester, page);
  }

  double top(WidgetTester tester, Finder finder) => tester.getTopLeft(finder).dy;

  final s1 = setKey(squatsEntry, 1);
  final s2 = setKey(squatsEntry, 2);
  final s3 = setKey(squatsEntry, 3);

  screenTest('one screen per exercise with one row per set', (tester) async {
    await openAt(tester, squatsPage);

    expect(find.byType(ExercisePage), findsOneWidget);
    expect(find.text('Squats'), findsOneWidget);
    for (final key in [s1, s2, s3]) {
      expect(check(key), findsOneWidget, reason: key);
    }
    expect(check(setKey(squatsEntry, 4)), findsNothing);

    await harness.jumpTo(tester, squatsPage + 1);
    expect(find.text('Side raises'), findsOneWidget);
    expect(find.byType(TimerWidget), findsNothing);
    expect(find.byType(TimerCountdownWidget), findsNothing);
    expect(
      harness.gymState(tester).totalPages,
      6,
      reason: 'start, three exercises, session, summary',
    );
  });

  screenTest('rows start with the planned values', (tester) async {
    await openAt(tester, squatsPage);

    for (final key in [s1, s2, s3]) {
      expect(textOf(tester, 'reps', key), '10');
      expect(textOf(tester, 'load', key), '20');
      expect(textOf(tester, 'rir', key), '2');
    }
    expect(find.text('kg'), findsNWidgets(3));
  });

  screenTest('tapping the check stores the set with routine, entry and iteration', (tester) async {
    await openAt(tester, squatsPage);
    await type(tester, 'reps', s1, '9');

    await tapCheck(tester, s1);

    final stored = await harness.storedLogs(tester, testSquats.id);
    expect(stored, hasLength(1));
    final log = stored.single;
    expect(log.routineId, routineId);
    expect(log.slotEntryId, squatsEntry);
    expect(log.iteration, iteration);
    expect(log.repetitions, 9);
    expect(log.weight, 20);
    expect(log.weightUnitId, 1);
    expect(log.rir, 2);
    expect(log.sessionId, isNotNull);
  });

  screenTest('the checked row is marked and the others are not', (tester) async {
    await openAt(tester, squatsPage);
    expect([s1, s2, s3].map((k) => tipOf(tester, k)), [_checkTip, _checkTip, _checkTip]);

    await tapCheck(tester, s2);

    expect([s1, s2, s3].map((k) => tipOf(tester, k)), [_checkTip, doneTip, _checkTip]);
    final state = harness.gymState(tester);
    expect([s1, s2, s3].map((k) => state.progressOf(k).done), [false, true, false]);
  });

  screenTest('a row without reps and load is not stored and shows the upstream warning', (
    tester,
  ) async {
    await openAt(tester, squatsPage);
    await type(tester, 'reps', s1, '');
    await type(tester, 'load', s1, '');

    await tapCheck(tester, s1, refusal: 'Please enter a weight, repetitions, or both');

    expect(find.text('Please enter a weight, repetitions, or both'), findsOneWidget);
    expect(await harness.storedLogs(tester, testSquats.id), isEmpty);
    expect(tipOf(tester, s1), _checkTip);
    expect(harness.gymState(tester).progressOf(s1).done, isFalse);
  });

  screenTest('a failing write leaves the row unchecked', (tester) async {
    await tester.runAsync(
      () => db.customStatement(
        'CREATE TRIGGER no_space BEFORE INSERT ON ${db.workoutLogTable.actualTableName} '
        "BEGIN SELECT RAISE(ABORT, 'disk full'); END",
      ),
    );
    await openAt(tester, squatsPage);

    await tapCheck(tester, s1, refusal: 'Não deu para salvar a série. Tente de novo.');

    expect(find.text('Não deu para salvar a série. Tente de novo.'), findsOneWidget);
    expect(tipOf(tester, s1), _checkTip);
    expect(harness.gymState(tester).progressOf(s1).done, isFalse);
    expect(await harness.storedLogs(tester, testSquats.id), isEmpty);
  });

  screenTest('changing a checked row and tapping save updates the same set', (tester) async {
    await openAt(tester, squatsPage);
    await tapCheck(tester, s1);

    await type(tester, 'reps', s1, '8');
    expect(tipOf(tester, s1), _saveTip);
    await tapCheck(tester, s1);

    final stored = await harness.storedLogs(tester, testSquats.id);
    expect(stored, hasLength(1));
    expect(stored.single.repetitions, 8);
    expect(stored.single.weight, 20);
    expect(tipOf(tester, s1), doneTip);
    expect(textOf(tester, 'reps', s1), '8');
  });

  screenTest('the load of a checked set carries to the unchecked rows of the same entry', (
    tester,
  ) async {
    await openAt(tester, squatsPage);
    await type(tester, 'reps', s3, '7');
    await type(tester, 'load', s1, '22');

    await tapCheck(tester, s1);

    expect(textOf(tester, 'load', s2), '22');
    expect(textOf(tester, 'reps', s2), '10');
    expect(textOf(tester, 'rir', s2), '2');
    expect(textOf(tester, 'load', s3), '22');
    expect(textOf(tester, 'reps', s3), '7', reason: 'what was typed stays');
  });

  screenTest('the load carries only within its entry', (tester) async {
    await openAt(tester, sideRaisesPage);
    await type(tester, 'load', setKey(leftEntry, 1), '8');

    await tapCheck(tester, setKey(leftEntry, 1));

    expect(textOf(tester, 'load', setKey(leftEntry, 2)), '8');
    expect(textOf(tester, 'load', setKey(rightEntry, 1)), '6');
    expect(textOf(tester, 'load', setKey(rightEntry, 2)), '6');
  });

  screenTest('sticky values start from the last logged set of the exercise', (tester) async {
    await harness.addEarlierLog(
      tester,
      exerciseId: testSquats.id,
      date: DateTime(2026, 11, 11, 18, 30),
      reps: 8,
      weight: 25,
      rir: 1,
    );
    await tester.runAsync(() => harness.setStickySetValues(true));

    await openAt(tester, squatsPage);

    expect(textOf(tester, 'reps', s1), '8');
    expect(textOf(tester, 'load', s1), '25');
    expect(textOf(tester, 'rir', s1), '1');
  });

  screenTest('with sticky values, checking a set keeps the reps and RiR of the other rows', (
    tester,
  ) async {
    await harness.addEarlierLog(
      tester,
      exerciseId: testSquats.id,
      date: DateTime(2026, 11, 11, 18, 30),
      reps: 8,
      weight: 25,
      rir: 1,
    );
    await tester.runAsync(() => harness.setStickySetValues(true));
    await openAt(tester, squatsPage);
    await type(tester, 'reps', s1, '7');
    await type(tester, 'load', s1, '22');
    await type(tester, 'rir', s1, '0');

    await tapCheck(tester, s1);

    for (final key in [s2, s3]) {
      expect(textOf(tester, 'reps', key), '8', reason: key);
      expect(textOf(tester, 'rir', key), '1', reason: key);
      expect(textOf(tester, 'load', key), '22', reason: key);
    }
  });

  screenTest('with sticky values, the load carries only within its entry', (tester) async {
    await tester.runAsync(() => harness.setStickySetValues(true));
    await openAt(tester, sideRaisesPage);
    await type(tester, 'load', setKey(leftEntry, 1), '8');

    await tapCheck(tester, setKey(leftEntry, 1));

    expect(textOf(tester, 'load', setKey(leftEntry, 2)), '8');
    for (final key in [setKey(rightEntry, 1), setKey(rightEntry, 2)]) {
      expect(textOf(tester, 'load', key), '6', reason: key);
      expect(textOf(tester, 'reps', key), '12', reason: key);
      expect(textOf(tester, 'rir', key), '1', reason: key);
    }
  });

  screenTest('sticky values off starts from the plan', (tester) async {
    await harness.addEarlierLog(
      tester,
      exerciseId: testSquats.id,
      date: DateTime(2026, 11, 11, 18, 30),
      reps: 8,
      weight: 25,
      rir: 1,
    );
    await tester.runAsync(() => harness.setStickySetValues(false));

    await openAt(tester, squatsPage);

    expect(textOf(tester, 'reps', s1), '10');
    expect(textOf(tester, 'load', s1), '20');
    expect(textOf(tester, 'rir', s1), '2');
  });

  screenTest('left and right entries show Esq. and Dir. in execution order', (tester) async {
    await openAt(tester, sideRaisesPage);

    final labels = ['Esq. 1', 'Dir. 1', 'Esq. 2', 'Dir. 2'];
    for (final label in labels) {
      expect(find.text(label), findsOneWidget, reason: label);
    }
    final tops = labels.map((l) => top(tester, find.text(l))).toList();
    expect(tops, [...tops]..sort());
    expect(tops.toSet(), hasLength(4));
  });

  screenTest('a superset shows both names in the header and the exercise name on each row', (
    tester,
  ) async {
    await openAt(tester, supersetPage);

    expect(find.text('Curls + Dead Lift'), findsOneWidget);
    expect(find.text('Curls'), findsNWidgets(2));
    expect(find.text('Dead Lift'), findsNWidgets(2));
    expect(
      top(tester, find.text('Curls').first),
      lessThan(top(tester, field('reps', setKey(curlsEntry, 1)))),
    );
  });

  screenTest('the last time line shows the sets of the previous workout', (tester) async {
    for (final (date, reps) in [
      (DateTime(2026, 11, 4, 18, 0), 6),
      (DateTime(2026, 11, 11, 18, 0), 10),
      (DateTime(2026, 11, 11, 18, 5), 9),
    ]) {
      await harness.addEarlierLog(
        tester,
        exerciseId: testSquats.id,
        date: date,
        reps: reps,
        weight: 20,
      );
    }

    await openAt(tester, squatsPage);
    const line = 'Última vez (11/11): 10 × 20 kg · 9 × 20 kg';
    expect(find.text(line), findsOneWidget);

    await tapCheck(tester, s1);
    expect(find.text(line), findsOneWidget, reason: 'the sets of today are not the last time');
  });

  screenTest('the last time line is hidden without a previous workout', (tester) async {
    await openAt(tester, squatsPage);

    expect(find.textContaining('Última vez'), findsNothing);
  });

  /// A read that never ends, a new one each time it is asked
  Stream<T> Function() pending<T>() =>
      () => StreamController<T>().stream;

  /// A read that fails, a new one each time it is asked
  Stream<T> Function() failing<T>() =>
      () => Stream<T>.error(Exception('disk I/O error'));

  screenTest('the last time line says so while the past sets are read', (tester) async {
    await harness.open(
      tester,
      const ExercisePageHooks(),
      logRepository: harness.logReads(pending()),
    );
    await harness.jumpTo(tester, squatsPage);

    expect(find.text('Última vez: carregando…'), findsOneWidget);
  });

  screenTest('the last time line says when the past sets could not be read', (tester) async {
    await harness.open(
      tester,
      const ExercisePageHooks(),
      logRepository: harness.logReads(failing()),
    );
    await harness.jumpTo(tester, squatsPage);

    expect(find.text('Última vez: não deu para ler as séries anteriores.'), findsOneWidget);
    expect(textOf(tester, 'reps', s1), '10', reason: 'the rows do not depend on it');
  });

  screenTest('with sticky values, the rows wait for the last set before they can be checked', (
    tester,
  ) async {
    await tester.runAsync(() => harness.setStickySetValues(true));
    await harness.open(
      tester,
      const ExercisePageHooks(),
      logRepository: harness.logReads(pending()),
    );
    await harness.jumpTo(tester, squatsPage);

    expect(find.text('Carregando a última série…'), findsNWidgets(3));
    expect(field('reps', s1), findsNothing, reason: 'the plan is not what the row starts with');

    await tester.tap(check(s1));
    await tester.pumpAndSettle();
    expect(harness.gymState(tester).progressOf(s1).done, isFalse);
    expect(tipOf(tester, s1), _checkTip);
  });

  screenTest('with sticky values, a failed read of the last set starts from the plan and says so', (
    tester,
  ) async {
    await tester.runAsync(() => harness.setStickySetValues(true));
    await harness.open(
      tester,
      const ExercisePageHooks(),
      logRepository: harness.logReads(failing()),
    );
    await harness.jumpTo(tester, squatsPage);

    expect(
      find.text('Não deu para ler a última série; as linhas começam com o plano.'),
      findsOneWidget,
    );
    for (final key in [s1, s2, s3]) {
      expect(textOf(tester, 'reps', key), '10', reason: key);
      expect(textOf(tester, 'load', key), '20', reason: key);
      expect(textOf(tester, 'rir', key), '2', reason: key);
    }
  });

  screenTest('next exercise shows once every row is checked and goes to the next page', (
    tester,
  ) async {
    await openAt(tester, squatsPage);
    const next = 'Próximo exercício';

    await tapCheck(tester, s1);
    await tapCheck(tester, s2);
    expect(find.text(next), findsNothing);

    await tapCheck(tester, s3);
    expect(find.text(next), findsOneWidget);

    await tester.ensureVisible(find.text(next));
    await tester.tap(find.text(next));
    await tester.pumpAndSettle();

    expect(find.text('Side raises'), findsOneWidget);
    expect(harness.gymState(tester).currentPage, sideRaisesPage);
  });

  screenTest('reopening gym mode shows the checked rows with their stored values', (
    tester,
  ) async {
    await openAt(tester, squatsPage);
    await type(tester, 'reps', s1, '8');
    await type(tester, 'load', s1, '22,5');
    await tapCheck(tester, s1);

    // The app is closed and opened again: a new provider scope, the same
    // database and stored preferences
    await harness.open(tester, const ExercisePageHooks());

    expect(find.text('Squats'), findsOneWidget, reason: 'the workout goes on where it was');
    expect(tipOf(tester, s1), doneTip);
    expect(textOf(tester, 'reps', s1), '8');
    expect(textOf(tester, 'load', s1), '22,5');
    expect([s2, s3].map((k) => tipOf(tester, k)), [_checkTip, _checkTip]);

    await type(tester, 'reps', s1, '7');
    await tapCheck(tester, s1);
    final stored = await harness.storedLogs(tester, testSquats.id);
    expect(stored, hasLength(1), reason: 'a correction after reopening updates the same set');
    expect(stored.single.repetitions, 7);
  });

  screenTest('an exercise added from the workout menu shows up as a new screen with its rows', (
    tester,
  ) async {
    await openAt(tester, squatsPage);

    // What the «add exercise» of the workout menu calls
    harness
        .container(tester)
        .read(gymStateProvider.notifier)
        .addExerciseAfterPage(
          harness.gymState(tester).getPageByIndex(squatsPage)!.key,
          newExercise: testBenchPress,
        );
    await tester.pumpAndSettle();

    expect([s1, s2, s3].map((k) => check(k)), everyElement(findsOneWidget));
    await harness.jumpTo(tester, squatsPage + 1);
    expect(find.text('Bench press'), findsOneWidget);
    for (var n = 1; n <= 4; n++) {
      expect(check('added:1:log:$n'), findsOneWidget, reason: 'set $n');
    }
  });

  screenTest('replacing the exercise after typing stores the set of the new exercise', (
    tester,
  ) async {
    await openAt(tester, squatsPage);
    await type(tester, 'reps', s1, '9');

    // What the «replace exercise» of the workout menu calls
    harness
        .container(tester)
        .read(gymStateProvider.notifier)
        .replaceExercises(originalExerciseId: testSquats.id, newExercise: testBenchPress);
    await tester.pumpAndSettle();
    expect(find.text('Bench press'), findsOneWidget);
    expect(textOf(tester, 'reps', s1), '10', reason: 'what was typed was for squats');

    await tapCheck(tester, s1);

    expect(await harness.storedLogs(tester, testSquats.id), isEmpty);
    final stored = await harness.storedLogs(tester, testBenchPress.id);
    expect(stored, hasLength(1));
    expect(stored.single.exerciseId, testBenchPress.id);
    expect(stored.single.slotEntryId, squatsEntry);
    expect(stored.single.repetitions, 10);
  });

  screenTest('clearing values of a checked row updates the same set', (tester) async {
    await openAt(tester, squatsPage);
    await tapCheck(tester, s1);

    await type(tester, 'load', s1, '');
    await type(tester, 'rir', s1, '');
    await tapCheck(tester, s1);

    var stored = await harness.storedLogs(tester, testSquats.id);
    expect(stored, hasLength(1));
    expect(stored.single.repetitions, 10);
    expect(stored.single.weight, isNull);
    expect(stored.single.rir, isNull);

    await type(tester, 'load', s1, '20');
    await type(tester, 'reps', s1, '');
    await tapCheck(tester, s1);

    stored = await harness.storedLogs(tester, testSquats.id);
    expect(stored, hasLength(1));
    expect(stored.single.repetitions, isNull);
    expect(stored.single.weight, 20);
    expect(tipOf(tester, s1), doneTip);
  });

  screenTest('onSetChecked is called once for a new set and not for a correction', (tester) async {
    final calls = <String>[];
    void record(WidgetRef ref, {required PageEntry page, required SetRowInfo row}) =>
        calls.add('${page.key} ${row.key} ${row.number}');
    await openAt(tester, squatsPage, hooks: ExercisePageHooks(onSetChecked: record));

    await tapCheck(tester, s1);
    expect(calls, ['slot:$squatsEntry:1 $s1 1']);

    await type(tester, 'reps', s1, '8');
    await tapCheck(tester, s1);
    expect(calls, hasLength(1));
  });

  screenTest('the workout menu marks the exercise as done once every row is checked', (
    tester,
  ) async {
    Future<Finder> doneInMenu() async {
      await tester.tap(find.byIcon(Icons.menu));
      await tester.pumpAndSettle();
      final done = find.descendant(
        of: find.byType(NavigationTab),
        matching: find.widgetWithIcon(ListTile, Icons.check),
      );
      return done;
    }

    Future<void> closeMenu() async {
      await tester.tap(
        find.descendant(of: find.byType(AlertDialog), matching: find.byType(TextButton)).last,
      );
      await tester.pumpAndSettle();
    }

    await openAt(tester, squatsPage);
    await tapCheck(tester, s1);
    await tapCheck(tester, s2);
    expect(await doneInMenu(), findsNothing);
    await closeMenu();

    await tapCheck(tester, s3);
    final done = await doneInMenu();
    expect(done, findsOneWidget);
    expect(find.descendant(of: done, matching: find.text('Squats')), findsOneWidget);
  });
}
