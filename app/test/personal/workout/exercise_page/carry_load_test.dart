/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:clock/clock.dart';
import 'package:drift/drift.dart' show ApplyInterceptor, QueryExecutor, QueryInterceptor;
import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';

import 'exercise_page_harness.dart';

/// A Wednesday evening, a week after the earlier workouts of the tests
final _now = DateTime(2026, 11, 18, 18, 0);

const _checkTip = 'Marcar a série';

/// The carry of the load of a checked set (T-199): what a person typed in a
/// row that is not checked yet is never replaced by the load of the set
/// they just checked — the carried load reaches the rows without a draft,
/// through their seed, and the drafts whose edit was repetitions or RiR
/// only. The oracle is the hand-written loads.
void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late ExercisePageHarness harness;

  /// Runs [body] with the database open, the clock fixed at [_now]; [open]
  /// replaces the database the harness opens, for the test that holds the
  /// writes of the log table back
  void screenTest(
    String description,
    Future<void> Function(WidgetTester tester) body, {
    Future<DriftPowersyncDatabase> Function()? open,
  }) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (tester) async {
      db = (await tester.runAsync(open ?? ExercisePageHarness.openDatabase))!;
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
  /// the row is marked done
  Future<void> tapCheck(WidgetTester tester, String key) async {
    await tester.ensureVisible(check(key));
    await tester.tap(check(key));
    await harness.waitUntil(
      tester,
      () => tipOf(tester, key) == doneTip,
      what: 'the check of $key settled',
    );
    await tester.pumpAndSettle();
  }

  /// A fresh database like the harness opens, with the writes of the log
  /// table held back by [gate]: the one double of the test is the database
  /// itself, a boundary outside the app — the repository on top of it and
  /// everything the app does around the write are real
  Future<DriftPowersyncDatabase> openHeldBack(Completer<void> gate) async {
    final db = DriftPowersyncDatabase(
      NativeDatabase.memory().interceptWith(_HeldBackLogWrites(gate)),
    );
    await db.customStatement('PRAGMA foreign_keys = OFF');
    await db.createMigrator().createAll();
    // The units of the server, as the database of the harness has them
    for (final unit in [repetitions, seconds]) {
      await db
          .into(db.routineRepetitionUnitTable)
          .insert(RoutineRepetitionUnitTableCompanion.insert(id: unit.id, name: unit.name));
    }
    for (final unit in [kg, lb]) {
      await db
          .into(db.routineWeightUnitTable)
          .insert(RoutineWeightUnitTableCompanion.insert(id: unit.id, name: unit.name));
    }
    return db;
  }

  final s1 = setKey(squatsEntry, 1);
  final s2 = setKey(squatsEntry, 2);
  final s3 = setKey(squatsEntry, 3);

  screenTest('a typed load on an unchecked row is kept', (tester) async {
    await harness.open(tester, const ExercisePageHooks());
    await harness.jumpTo(tester, squatsPage);
    await type(tester, 'load', s1, '16');
    await type(tester, 'load', s2, '26');
    await type(tester, 'load', s3, '46');

    await tapCheck(tester, s1);

    expect(textOf(tester, 'load', s1), '16', reason: s1);
    expect(textOf(tester, 'load', s2), '26', reason: s2);
    expect(textOf(tester, 'load', s3), '46', reason: s3);
  });

  screenTest('a row without draft still takes the checked load', (tester) async {
    await harness.open(tester, const ExercisePageHooks());
    await harness.jumpTo(tester, squatsPage);
    await type(tester, 'load', s1, '22');

    await tapCheck(tester, s1);

    expect(textOf(tester, 'load', s2), '22', reason: s2);
    expect(textOf(tester, 'load', s3), '22', reason: s3);
  });

  final saving = Completer<void>();
  screenTest('a load typed while the set above is saving is kept', (tester) async {
    await harness.open(tester, const ExercisePageHooks());
    await harness.jumpTo(tester, squatsPage);
    await type(tester, 'load', s1, '16');

    await tester.ensureVisible(check(s1));
    await tester.tap(check(s1));
    await tester.pump();
    expect(tipOf(tester, s1), _checkTip, reason: 'the write of $s1 is still out');

    await type(tester, 'load', s2, '26');

    saving.complete();
    await harness.waitUntil(
      tester,
      () => tipOf(tester, s1) == doneTip,
      what: 'the write of $s1 to end',
    );
    await tester.pump();

    expect(textOf(tester, 'load', s2), '26', reason: s2);
  }, open: () => openHeldBack(saving));
}

/// The gate of `openHeldBack`: an insert into the log table waits for the
/// completer the test holds, so the check of the row above is still running
/// when the row below is typed into; every other statement runs straight
/// through
class _HeldBackLogWrites extends QueryInterceptor {
  _HeldBackLogWrites(this._gate);

  final Completer<void> _gate;

  @override
  Future<int> runInsert(
    QueryExecutor executor,
    String statement,
    List<Object?> args,
  ) => _held(executor, statement, () => executor.runInsert(statement, args));

  @override
  Future<List<Map<String, Object?>>> runSelect(
    QueryExecutor executor,
    String statement,
    List<Object?> args,
  ) => _held(executor, statement, () => executor.runSelect(statement, args));

  /// The insert that returns its row (`RETURNING`, the write of a new set)
  /// runs through a select, drift sends it as one; the reads of the table
  /// carry no INSERT and pass
  Future<T> _held<T>(
    QueryExecutor executor,
    String statement,
    Future<T> Function() run,
  ) {
    if (statement.contains('INSERT') && statement.contains('manager_workoutlog')) {
      return _gate.future.then((_) => run());
    }
    return run();
  }
}
