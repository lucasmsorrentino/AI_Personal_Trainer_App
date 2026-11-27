/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:logging/logging.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/set_check.dart';

import '../../../../test_data/exercises.dart';
import 'exercise_page_harness.dart';

/// A Wednesday evening, a week after the earlier workouts of the tests
final _now = DateTime(2026, 11, 18, 18, 0);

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

  Finder check(String key) => find.byKey(ValueKey('check-$key'));

  Future<void> type(WidgetTester tester, String key, String text) async {
    await tester.enterText(
      find.descendant(
        of: find.byKey(ValueKey('reps-$key')),
        matching: find.byType(EditableText),
        matchRoot: true,
      ),
      text,
    );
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
          tester.widget<IconButton>(check(key)).tooltip == doneTip ||
          (refusal != null && find.text(refusal).evaluate().isNotEmpty),
      what: 'the check of $key settled: stored${refusal == null ? '' : ' or refused'}',
    );
    await tester.pumpAndSettle();
  }

  Future<void> openAt(WidgetTester tester, int page) async {
    await harness.open(tester, const ExercisePageHooks());
    await harness.jumpTo(tester, page);
  }

  /// Every record written by the logger of the set check, in order
  List<LogRecord> setCheckRecords(List<LogRecord> records) =>
      records.where((r) => r.loggerName == 'SetCheck').toList();

  final s1 = setKey(squatsEntry, 1);

  // The time of a stored set: the clock of the test, with its offset of the
  // machine. The day and the hour are literal; only the offset is the one of
  // the zone the test runs in.
  const storedAt = r'at 2026-11-18T18:00:00\.000[+-]\d{2}:\d{2}';

  screenTest(
    'a stored set logs INFO with its slot entry, its number, the time and that it is new',
    (
      tester,
    ) async {
      await openAt(tester, squatsPage);
      final records = <LogRecord>[];
      final sub = Logger.root.onRecord.listen(records.add);
      addTearDown(sub.cancel);

      await tapCheck(tester, s1);
      await tester.pump();

      final logged = setCheckRecords(records);
      expect(logged, hasLength(1));
      expect(logged.single.level, Level.INFO);
      expect(
        logged.single.message,
        matches(RegExp('^Set stored: slot entry $squatsEntry, set 1, $storedAt, new\$')),
      );
    },
  );

  screenTest('a changed stored set logs INFO as an edit, with the time of the edit', (
    tester,
  ) async {
    await openAt(tester, squatsPage);
    await tapCheck(tester, s1);
    await type(tester, s1, '8');
    expect(tester.widget<IconButton>(check(s1)).tooltip, _saveTip);
    final records = <LogRecord>[];
    final sub = Logger.root.onRecord.listen(records.add);
    addTearDown(sub.cancel);

    await tapCheck(tester, s1);
    await tester.pump();

    final logged = setCheckRecords(records);
    expect(logged, hasLength(1));
    expect(logged.single.level, Level.INFO);
    expect(
      logged.single.message,
      matches(RegExp('^Set stored: slot entry $squatsEntry, set 1, $storedAt, edit\$')),
    );
  });

  screenTest(
    'a failing write logs a WARNING with the slot entry, the number and the type of the error',
    (
      tester,
    ) async {
      await tester.runAsync(
        () => db.customStatement(
          'CREATE TRIGGER no_space BEFORE INSERT ON ${db.workoutLogTable.actualTableName} '
          "BEGIN SELECT RAISE(ABORT, 'disk full'); END",
        ),
      );
      await openAt(tester, squatsPage);
      final records = <LogRecord>[];
      final sub = Logger.root.onRecord.listen(records.add);
      addTearDown(sub.cancel);

      await tapCheck(tester, s1, refusal: 'Não deu para salvar a série. Tente de novo.');
      await tester.pump();

      final logged = setCheckRecords(records);
      expect(logged, hasLength(1));
      expect(logged.single.level, Level.WARNING);
      expect(
        logged.single.message,
        matches(
          RegExp('^Set write failed: slot entry $squatsEntry, set 1, error SqliteException\$'),
        ),
      );
    },
  );

  screenTest('a check repeated while the same set is being stored logs INFO and stores nothing', (
    tester,
  ) async {
    await openAt(tester, squatsPage);
    final state = harness.gymState(tester);
    final page = state.pages.firstWhere((p) => p.pageIndex == squatsPage);
    final row = rowsOf(page, state).firstWhere((r) => r.key == s1);
    final draft = Log(
      exerciseId: testSquats.id,
      slotEntryId: squatsEntry,
      routineId: routineId,
      iteration: iteration,
      repetitions: 10,
      weight: 20,
    );
    final container = harness.container(tester);
    final records = <LogRecord>[];
    final sub = Logger.root.onRecord.listen(records.add);
    addTearDown(sub.cancel);

    final second = await tester.runAsync(() async {
      final first = storeSet(container.read, page: page, row: row, draft: draft);
      final repeated = await storeSet(container.read, page: page, row: row, draft: draft);
      await first;
      return repeated;
    });
    await tester.pumpAndSettle();

    expect(second, isNull);
    expect(await harness.storedLogs(tester, testSquats.id), hasLength(1));
    final logged = setCheckRecords(records).where((r) => r.message.contains('ignored'));
    expect(logged, hasLength(1));
    expect(logged.single.level, Level.INFO);
    expect(
      logged.single.message,
      'Set check ignored: slot entry $squatsEntry, set 1, already being stored',
    );
  });
}
