/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';

import '../../../../test_data/exercises.dart';
import 'rest_harness.dart';

/// The log repository of the app over the same in-memory database, with the
/// update of an already stored set slowed down: the write of a correction a
/// check of the row has to wait for. The first store of a set (an insert)
/// goes straight through.
class SlowUpdateLogRepository extends WorkoutLogRepository {
  SlowUpdateLogRepository(super.db);

  /// The order the events of the correction were seen in, from this
  /// repository and from the caller of the check: `stored` when the slowed
  /// down update landed, `returned` when the check of the row gave the
  /// caller back — the stored set first, or the check returned before its
  /// write
  final events = <String>[];

  @override
  Future<void> updateLocalDrift(Log log) async {
    // As slow as a write under load: the timer runs in the root zone, so
    // the fake clock of the test — a running rest included — does not move
    final done = Completer<void>();
    Zone.root.run(() => Timer(const Duration(milliseconds: 250), done.complete));
    await done.future;
    await super.updateLocalDrift(log);
    events.add('stored');
  }
}

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late RestHarness harness;

  /// The repository of the test that slows the update of a stored set down,
  /// brought back by the `build` of its `screenTest`
  SlowUpdateLogRepository? slowLogs;

  /// Runs [body] with the database open; the clock is the one of the test
  /// (`fakeAsync`), which `pump` with a duration moves. The harness is the
  /// one of this file's routine, unless [build] brings its own — with a log
  /// repository that slows a write down, for instance —, and brings the
  /// slowed down repository back with it
  void screenTest(
    String description,
    Future<void> Function(WidgetTester tester) body, {
    (RestHarness, SlowUpdateLogRepository?) Function(DriftPowersyncDatabase db)? build,
  }) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (tester) async {
      db = (await tester.runAsync(ExercisePageHarness.openDatabase))!;
      addTearDown(db.close);
      final built = build?.call(db);
      harness = built?.$1 ?? RestHarness(db, restTestRoutine());
      slowLogs = built?.$2;
      try {
        await body(tester);
      } finally {
        // An app out of view draws no frames, so the tree would never unmount:
        // come back first, even when an assertion above failed
        harness.comeBack(tester);
        // The app goes away first, so what it keeps alive ends before the
        // database closes, even when an assertion above failed
        await tester.pumpWidget(const SizedBox());
        await tester.pump(const Duration(seconds: 1));
      }
    });
  }

  Finder bar(String key) => find.byKey(ValueKey('rest-bar-$key'));

  Finder check(String key) => find.byKey(ValueKey('check-$key'));

  final s1 = setKey(strengthEntry, 1);
  final s2 = setKey(strengthEntry, 2);
  final s3 = setKey(strengthEntry, 3);

  Future<void> openOn(WidgetTester tester, int page) async {
    await harness.openWorkout(tester);
    await harness.jumpTo(tester, page);
  }

  /// Where the check of every set of the strength page is on the screen
  Map<String, Offset> checkCenters(WidgetTester tester) => {
    for (final key in [s1, s2, s3]) key: tester.getCenter(check(key)),
  };

  /// Lets the real time a write needs go by until [done] holds — the ten
  /// seconds `waitUntil` of the harness gives a check —, and does not fail
  /// when it never does: the caller is the one to say what was stored. For a
  /// tap that did not go through `checkSet` — it waits for the check —, like
  /// a finger that was already on its way to the next one.
  Future<void> timeForTheWrite(WidgetTester tester, bool Function() done) async {
    final deadline = DateTime.now().add(const Duration(seconds: 10));
    await tester.pump();
    while (!done() && DateTime.now().isBefore(deadline)) {
      // One turn of the real event loop, as `waitUntil` of the harness gives
      await tester.runAsync(() => Future<void>(() {}));
      await tester.pump();
    }
  }

  screenTest('checking a set shows the bar under that row only', (tester) async {
    await openOn(tester, strengthPage);

    await harness.checkSet(tester, s1);

    expect(bar(s1), findsOneWidget);
    expect(bar(s2), findsNothing);
    expect(bar(s3), findsNothing);
    expect(find.text('1:30'), findsOneWidget);
    expect(top(tester, bar(s1)), greaterThan(top(tester, find.byKey(ValueKey('check-$s1')))));
  });

  screenTest('the bar shows the time left from the clock', (tester) async {
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);

    await tester.pump(const Duration(seconds: 30));

    expect(find.text('1:00'), findsOneWidget);
    final progress = tester.widget<LinearProgressIndicator>(
      find.descendant(of: bar(s1), matching: find.byType(LinearProgressIndicator)),
    );
    expect(progress.value, closeTo(1 / 3, 0.01));
  });

  screenTest('the transition shows its label', (tester) async {
    await openOn(tester, strengthPage);

    await harness.checkSet(tester, s1);
    await harness.checkSet(tester, s2);
    await harness.checkSet(tester, s3);

    expect(bar(s3), findsOneWidget);
    expect(find.text('1:00'), findsOneWidget, reason: 'the transition rests 60 s');
    expect(find.text('Transição para o próximo exercício'), findsOneWidget);
  });

  screenTest('tapping the bar ends the rest without vibrating', (tester) async {
    final haptics = harness.installHaptics(tester);
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);

    await tester.tap(bar(s1));
    await tester.pump();

    expect(bar(s1), findsNothing);
    await tester.pump(const Duration(seconds: 90));
    expect(bar(s1), findsNothing);
    expect(haptics, isEmpty);
  });

  screenTest('checking another set restarts the rest on the new row', (tester) async {
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);
    await tester.pump(const Duration(seconds: 30));
    expect(find.text('1:00'), findsOneWidget);

    await harness.checkSet(tester, s2);

    expect(bar(s1), findsNothing);
    expect(bar(s2), findsOneWidget);
    expect(find.text('1:30'), findsOneWidget, reason: 'the rest restarts, it does not go on');
  });

  screenTest('a correction of a checked set does not restart the rest', (tester) async {
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);
    await tester.pump(const Duration(seconds: 30));

    await tester.enterText(repsField(s1), '8');
    await tester.pump();
    await harness.checkSet(tester, s1);

    expect(bar(s1), findsOneWidget);
    expect(find.text('1:00'), findsOneWidget, reason: 'the rest of the first check goes on');
  });

  screenTest(
    'the correction of a checked set is stored before checkSet returns',
    (tester) async {
      await openOn(tester, strengthPage);
      await harness.checkSet(tester, s1);
      await tester.pump(const Duration(seconds: 30));

      await tester.enterText(repsField(s1), '8');
      await tester.pump();

      // The write of the correction is slowed down now: the frames the check
      // asks for while it waits draw nothing new, and the clock of the test —
      // the rest included — does not move
      final checking = harness
          .checkSet(tester, s1)
          .whenComplete(() => slowLogs!.events.add('returned'));
      await checking;

      expect(
        slowLogs!.events,
        ['stored', 'returned'],
        reason: 'checkSet returns after the update of the correction landed',
      );
      expect(harness.gymState(tester).progressOf(s1).loggedEntry?.repetitions, 8);
      expect(
        find.text('1:00'),
        findsOneWidget,
        reason: 'the rest of the first check neither moved nor restarted',
      );
    },
    build: (db) {
      final slowLogs = SlowUpdateLogRepository(db);
      return (RestHarness(db, restTestRoutine(), logRepository: slowLogs), slowLogs);
    },
  );

  screenTest('checking a set with no rest ends the running rest without the alert', (tester) async {
    final haptics = harness.installHaptics(tester);
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);
    expect(bar(s1), findsOneWidget);

    // The first side of the unilateral exercise rests zero in the plan
    await harness.jumpTo(tester, unilateralPage);
    final left = setKey(leftEntry, 1);
    await harness.checkSet(tester, left);

    expect(bar(s1), findsNothing, reason: 'the rest of the strength set ends at once');
    expect(bar(left), findsNothing, reason: 'and the set with no rest starts none');
    await tester.pump(const Duration(seconds: 90));
    expect(haptics, isEmpty);
    harness.goBackground(tester);
    await tester.pump();
    verifyNever(
      harness.noticeService.schedule(any, any, title: anyNamed('title'), body: anyNamed('body')),
    );
  });

  // The bar coming and going must not move a check under the finger: a set
  // marked in a hurry is one tap where the check was when the person looked

  screenTest('checking a set does not move the check of the row below', (tester) async {
    await openOn(tester, strengthPage);
    final before = checkCenters(tester);

    await harness.checkSet(tester, s1);

    expect(bar(s1), findsOneWidget, reason: 'the rest started');
    expect(checkCenters(tester), before);
  });

  screenTest('checking a set with a rest already running does not move any check', (tester) async {
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s2);
    final before = checkCenters(tester);

    await harness.checkSet(tester, s1);

    expect(bar(s1), findsOneWidget, reason: 'the rest restarted on the set just checked');
    expect(bar(s2), findsNothing);
    expect(checkCenters(tester), before);
  });

  screenTest('ending the rest by tapping the bar does not move any check', (tester) async {
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);
    final before = checkCenters(tester);

    await tester.tap(bar(s1));
    await tester.pump();

    expect(bar(s1), findsNothing, reason: 'the rest ended');
    expect(checkCenters(tester), before);
  });

  screenTest('a rest that runs out does not move any check', (tester) async {
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);
    final before = checkCenters(tester);

    await tester.pump(const Duration(seconds: 90));

    expect(bar(s1), findsNothing, reason: 'the rest of the plan ran out');
    expect(checkCenters(tester), before);
  });

  screenTest('a tap where the lower check was checks that set', (tester) async {
    await openOn(tester, strengthPage);
    final was = tester.getCenter(check(s2));

    await harness.checkSet(tester, s1);
    // The finger was already on its way to the second check when the first
    // one was checked: it lands where that check was
    await tester.tapAt(was);
    await timeForTheWrite(tester, () => harness.gymState(tester).progressOf(s2).done);

    expect(await harness.storedLogs(tester, testSquats.id), hasLength(2));
    expect([s1, s2, s3].map((key) => harness.gymState(tester).progressOf(key).done), [
      true,
      true,
      false,
    ]);
  });

  screenTest('ending the transition does not move the next exercise button', (tester) async {
    await openOn(tester, strengthPage);
    await harness.checkSet(tester, s1);
    await harness.checkSet(tester, s2);
    await harness.checkSet(tester, s3);
    final next = find.byKey(const ValueKey('next-exercise'));
    final before = tester.getCenter(next);

    await tester.tap(bar(s3));
    await tester.pump();

    expect(bar(s3), findsNothing, reason: 'the transition ended');
    expect(tester.getCenter(next), before);
  });

  screenTest('with a large font, a rest that comes and goes moves no check', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 1.6;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await openOn(tester, strengthPage);
    final before = checkCenters(tester);

    await harness.checkSet(tester, s1);
    expect(checkCenters(tester), before);

    await tester.tap(bar(s1));
    await tester.pump();
    expect(checkCenters(tester), before);
  });
}
