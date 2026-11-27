/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/core/app_settings_notifier.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/shared_preferences.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_notice.dart';
import 'package:wger/personal/workout/repetition_units.dart';
import 'package:wger/personal/workout/rest/rest_notice.dart';

import '../../../../test_data/exercises.dart';
import '../exercise_page/exercise_page_harness.dart'
    show ExercisePageHarness, dayId, kg, lb, repetitions;
import 'timer_harness.dart';

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late TimerHarness harness;

  void screenTest(
    String description,
    Future<void> Function(WidgetTester tester) body,
  ) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (
      tester,
    ) async {
      db = (await tester.runAsync(TimerHarness.openDatabase))!;
      addTearDown(db.close);
      harness = TimerHarness(db);
      // A test that fails before coming back from the background would leave
      // this one hidden
      harness.comeBack(tester);
      // The notices have no screen: they take their language from the app
      // settings, which the harness store has to say
      await tester.runAsync(
        () => PreferenceHelper.asyncPref.setString(PREFS_USER_LOCALE, 'pt'),
      );
      try {
        await body(tester);
      } finally {
        // An app out of view draws no frames, so the tree would never unmount:
        // come back first, even when an assertion above failed
        harness.comeBack(tester);
        await tester.pumpWidget(const SizedBox());
        await tester.pump(const Duration(seconds: 1));
      }
    });
  }

  // The three side raises (20 to 30 s), the two curls on each side, the left
  // and right dead lifts, the crunches without a top and the bench press
  final p1 = setKey(plankEntry, 1);
  final p2 = setKey(plankEntry, 2);
  final e1 = setKey(eachEntry, 1);
  final l1 = setKey(leftEntry, 1);
  final r1 = setKey(rightEntry, 1);
  final n1 = setKey(noTopEntry, 1);
  final b1 = setKey(repsEntry, 1);
  final a1 = setKey(alternatingEntry, 1);

  Future<void> openOn(WidgetTester tester, int page) async {
    await harness.openWorkout(tester);
    await harness.jumpTo(tester, page);
    // The notices take their language from the app settings, which load
    // asynchronously: wait for them
    await harness.container(tester).read(appSettingsProvider.future);
    await tester.pump();
  }

  Finder startButton(String key) => find.byKey(ValueKey('timer-start-$key'));
  Finder stopButton(String key) => find.byKey(ValueKey('timer-stop-$key'));
  Finder countText(String key) => find.byKey(ValueKey('timer-count-$key'));

  /// The number the row counts down, as the row shows it
  String countOf(WidgetTester tester, String key) => tester.widget<Text>(countText(key)).data!;

  /// What the field of the row holds
  String fieldOf(WidgetTester tester, String key) =>
      tester.widget<EditableText>(repsField(key)).controller.text;

  /// Taps ▶ of the row; the moment it was tapped
  Future<DateTime> start(WidgetTester tester, String key) async {
    final at = clock.now();
    await tester.ensureVisible(startButton(key));
    await tester.tap(startButton(key));
    await tester.pump();
    return at;
  }

  /// Lets the write of a set that the code started on its own (the end of a
  /// count) finish, without moving the clock of the test: [stored] holds
  /// once the write landed — the row checked, or carrying the values of its
  /// update. Without [stored] nothing was stored: only the frames are drawn.
  Future<void> settle(WidgetTester tester, {bool Function()? stored}) async {
    if (stored != null) {
      await harness.waitUntil(tester, stored, what: 'the set the count stored');
    }
    await tester.pump();
    await tester.pump();
  }

  Finder restBar(String key) => find.byKey(ValueKey('rest-bar-$key'));

  test('the public constant of the seconds unit is the id 3 of wger', () {
    expect(repetitionUnitSecondsId, 3);
  });

  screenTest('the start button only shows on rows in seconds', (tester) async {
    await openOn(tester, plankPage);
    expect(startButton(p1), findsOneWidget);
    expect(startButton(p2), findsOneWidget);
    expect(startButton(setKey(plankEntry, 3)), findsOneWidget);

    await harness.jumpTo(tester, repsPage);
    expect(find.byKey(ValueKey('reps-$b1')), findsOneWidget);
    expect(
      fieldOf(tester, b1),
      '10',
      reason: 'a row in repetitions stays as it was',
    );
    expect(startButton(b1), findsNothing);
    expect(find.byIcon(Icons.play_arrow), findsNothing);
  });

  /// The routine of the test below: side raises in seconds whose unit
  /// object is not loaded — the rows carry only the id 3 of the server's
  /// «Seconds», and the server list does not carry the unit either
  Routine secondsIdOnlyRoutine() {
    final day = Day(id: dayId, routineId: routineId, name: 'Estabilidade');
    SetConfigData set() => SetConfigData(
      exerciseId: testSideRaises.id,
      exercise: testSideRaises,
      slotEntryId: 511,
      nrOfSets: 1,
      repetitions: 20,
      maxRepetitions: 30,
      repetitionsUnitId: 3,
      weight: 0,
      weightUnitId: kg.id,
      weightUnit: kg,
      rir: 2,
      restTime: 60,
      textRepr: '20 Seconds',
    );
    final dayData = DayData(
      iteration: iteration,
      date: DateTime(2026, 11, 19),
      day: day,
      slots: [
        SlotData(
          exerciseIds: [testSideRaises.id],
          setConfigs: [for (var n = 1; n <= 3; n++) set()],
        ),
      ],
    );
    return Routine(
      id: routineId,
      created: DateTime(2026, 11, 1),
      name: 'Rotina do id 3',
      start: DateTime(2026, 11, 1),
      end: DateTime(2026, 12, 31),
      days: [day],
      dayData: [dayData],
      dayDataGym: [dayData],
      isHydrated: true,
    );
  }

  screenTest('a row in seconds gets both the seconds sentence and the start button', (
    tester,
  ) async {
    // One rule for the sentence and for the button, read from the id alone:
    // the unit object is not loaded
    harness.repetitionUnits = const [repetitions];
    harness.routine = secondsIdOnlyRoutine();

    await openOn(tester, 1);

    expect(
      find.text('3 séries de 20 a 30 segundos. Entre as séries, descanse 60 segundos.'),
      findsOneWidget,
    );
    expect(startButton(setKey(511, 1)), findsOneWidget);
  });

  screenTest('a row in seconds starts at the top of the range', (tester) async {
    await openOn(tester, plankPage);

    expect(fieldOf(tester, p1), '30');
    expect(fieldOf(tester, p2), '30');
  });

  screenTest('a value typed in the field stays when the page is opened again', (
    tester,
  ) async {
    await openOn(tester, plankPage);
    await tester.enterText(repsField(p1), '20');
    await tester.pump();

    await harness.jumpTo(tester, repsPage);
    await harness.jumpTo(tester, plankPage);

    expect(fieldOf(tester, p1), '20');
  });

  screenTest(
    'start counts five seconds of get-ready and then down from the field value',
    (tester) async {
      final haptics = harness.installHaptics(tester);
      await openOn(tester, plankPage);

      await start(tester, p1);
      expect(find.text('Prepare-se'), findsOneWidget);
      expect(countOf(tester, p1), '5');
      expect(
        repsField(p1),
        findsNothing,
        reason: 'the countdown takes the place of the field',
      );
      expect(stopButton(p1), findsOneWidget);
      expect(haptics, isEmpty);

      await tester.pump(const Duration(seconds: 1));
      expect(countOf(tester, p1), '4');

      // 10:00:05 of the example: the get-ready is over, the count starts
      await tester.pump(const Duration(seconds: 4));
      expect(find.text('Prepare-se'), findsNothing);
      expect(countOf(tester, p1), '30');
      expect(haptics, hasLength(1), reason: 'one short vibration at the start');

      await tester.pump(const Duration(seconds: 12));
      expect(countOf(tester, p1), '18');
    },
  );

  screenTest('finishing checks the row and stores thirty seconds', (
    tester,
  ) async {
    final haptics = harness.installHaptics(tester);
    await openOn(tester, plankPage);

    final at = await start(tester, p1);
    await tester.pump(const Duration(seconds: 5));
    await tester.pump(const Duration(seconds: 30));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);

    // 10:00:35 of the example
    expect(clock.now(), at.add(const Duration(seconds: 35)));
    final logs = await harness.storedLogs(tester, testSideRaises.id);
    expect(logs, hasLength(1));
    expect(logs.single.repetitions, 30);
    expect(logs.single.repetitionsUnitId, 3, reason: 'the id of «Seconds» in wger');
    expect(logs.single.routineId, routineId);
    expect(logs.single.slotEntryId, plankEntry);
    expect(logs.single.iteration, iteration);
    expect(
      restBar(p1),
      findsOneWidget,
      reason: 'the check starts the rest, as any set',
    );
    expect(haptics, hasLength(2), reason: 'one at the start, one at the end');
    expect(startButton(p1), findsOneWidget);
    expect(stopButton(p1), findsNothing);
    verifyNever(
      harness.noticeService.schedule(
        exerciseTimerNoticeId,
        any,
        title: anyNamed('title'),
        body: anyNamed('body'),
      ),
    );
  });

  screenTest('each side runs twice with a five second switch and stores once', (
    tester,
  ) async {
    final haptics = harness.installHaptics(tester);
    await openOn(tester, eachPage);

    await start(tester, e1);
    await tester.pump(const Duration(seconds: 5));
    expect(countOf(tester, e1), '30');
    expect(find.text('Lado 1 de 2'), findsOneWidget);

    await tester.pump(const Duration(seconds: 30));
    await settle(tester);
    expect(find.text('Troque de lado'), findsOneWidget);
    expect(countOf(tester, e1), '5');
    expect(await harness.storedLogs(tester, testCurls.id), isEmpty);

    await tester.pump(const Duration(seconds: 5));
    expect(find.text('Troque de lado'), findsNothing);
    expect(find.text('Lado 2 de 2'), findsOneWidget);
    expect(countOf(tester, e1), '30');

    await tester.pump(const Duration(seconds: 29));
    await settle(tester);
    expect(countOf(tester, e1), '1');
    expect(await harness.storedLogs(tester, testCurls.id), isEmpty);

    await tester.pump(const Duration(seconds: 1));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(e1).done);
    final logs = await harness.storedLogs(tester, testCurls.id);
    expect(logs, hasLength(1));
    expect(logs.single.repetitions, 30);
    expect(haptics, hasLength(4), reason: 'a start and an end for each side');
  });

  screenTest('left or right rows run once', (tester) async {
    await openOn(tester, sidesPage);

    await start(tester, l1);
    await tester.pump(const Duration(seconds: 5));
    expect(countOf(tester, l1), '30');
    expect(find.text('Lado 1 de 2'), findsNothing);
    await tester.pump(const Duration(seconds: 30));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(l1).done);
    expect(find.text('Troque de lado'), findsNothing);
    expect(await harness.storedLogs(tester, testDeadLift.id), hasLength(1));

    await start(tester, r1);
    await tester.pump(const Duration(seconds: 35));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(r1).done);
    expect(find.text('Troque de lado'), findsNothing);
    expect(await harness.storedLogs(tester, testDeadLift.id), hasLength(2));
  });

  screenTest('stop fills the elapsed seconds and does not check the row', (
    tester,
  ) async {
    final haptics = harness.installHaptics(tester);
    await openOn(tester, plankPage);

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 5 + 12));
    await tester.tap(stopButton(p1));
    await tester.pump();

    expect(fieldOf(tester, p1), '12');
    expect(startButton(p1), findsOneWidget);
    expect(stopButton(p1), findsNothing);
    expect(countText(p1), findsNothing);

    // The end of the cancelled count passes without checking anything
    await tester.pump(const Duration(seconds: 60));
    await settle(tester);
    expect(await harness.storedLogs(tester, testSideRaises.id), isEmpty);
    expect(restBar(p1), findsNothing);
    expect(haptics, hasLength(1), reason: 'only the start: stopping is silent');
  });

  screenTest('stop during the get-ready puts zero seconds in the field', (
    tester,
  ) async {
    await openOn(tester, plankPage);

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 3));
    await tester.tap(stopButton(p1));
    await tester.pump();

    expect(fieldOf(tester, p1), '0');
    expect(await harness.storedLogs(tester, testSideRaises.id), isEmpty);
  });

  screenTest('stop on the second side keeps the lower of the two sides', (
    tester,
  ) async {
    await openOn(tester, eachPage);

    await start(tester, e1);
    // 30 s of the first side, 5 s of switch, 7 s of the second side
    await tester.pump(const Duration(seconds: 5 + 30 + 5 + 7));
    expect(find.text('Lado 2 de 2'), findsOneWidget);
    await tester.tap(stopButton(e1));
    await tester.pump();

    expect(fieldOf(tester, e1), '7');
    expect(await harness.storedLogs(tester, testCurls.id), isEmpty);
  });

  screenTest('stop before the second side started puts zero in the field', (
    tester,
  ) async {
    await openOn(tester, eachPage);

    await start(tester, e1);
    await tester.pump(const Duration(seconds: 5 + 12));
    await tester.tap(stopButton(e1));
    await tester.pump();

    expect(fieldOf(tester, e1), '0');
    expect(await harness.storedLogs(tester, testCurls.id), isEmpty);
  });

  screenTest(
    'checking by hand cancels the running countdown and stores the field value',
    (tester) async {
      final haptics = harness.installHaptics(tester);
      await openOn(tester, plankPage);

      await start(tester, p1);
      await tester.pump(const Duration(seconds: 5 + 12));
      await harness.checkSet(tester, p1);

      final logs = await harness.storedLogs(tester, testSideRaises.id);
      expect(logs, hasLength(1));
      expect(
        logs.single.repetitions,
        30,
        reason: 'the value of the field, not the seconds counted',
      );
      expect(restBar(p1), findsOneWidget);
      expect(countText(p1), findsNothing);
      expect(startButton(p1), findsOneWidget);

      // The end of the cancelled count passes without a second check
      await tester.pump(const Duration(seconds: 30));
      await settle(tester);
      expect(await harness.storedLogs(tester, testSideRaises.id), hasLength(1));
      expect(
        haptics,
        hasLength(1),
        reason: 'only the start: no vibration of the cancelled end',
      );
    },
  );

  screenTest('coming back to the page shows the time that is really left', (
    tester,
  ) async {
    await openOn(tester, plankPage);

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 15));
    await harness.jumpTo(tester, repsPage);
    await tester.pump(const Duration(seconds: 8));
    await harness.jumpTo(tester, plankPage);

    // 23 s after the start, 18 of them counted
    expect(countOf(tester, p1), '12');
    expect(stopButton(p1), findsOneWidget);
  });

  screenTest('a count that ends on another page stores the set once', (
    tester,
  ) async {
    await openOn(tester, plankPage);
    await tester.enterText(
      find.descendant(
        of: find.byKey(ValueKey('rir-$p1')),
        matching: find.byType(EditableText),
      ),
      '1',
    );
    // The keyboard closes: a focused field would keep the page alive
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pump();

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 15));
    await harness.jumpTo(tester, repsPage);
    expect(startButton(p1), findsNothing, reason: 'the row is not on screen');
    // 10:00:35 of the example, on the bench press page
    await tester.pump(const Duration(seconds: 20));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);

    final logs = await harness.storedLogs(tester, testSideRaises.id);
    expect(logs, hasLength(1));
    expect(logs.single.repetitions, 30);
    expect(logs.single.rir, 1, reason: 'the values of the row');
    expect(logs.single.repetitionsUnitId, 3);
    expect(logs.single.routineId, routineId);
    expect(logs.single.slotEntryId, plankEntry);
    expect(logs.single.iteration, iteration);

    await tester.pump(const Duration(seconds: 30));
    await settle(tester);
    expect(await harness.storedLogs(tester, testSideRaises.id), hasLength(1));
  });

  screenTest('coming back after the end does not store the set again', (
    tester,
  ) async {
    await openOn(tester, plankPage);

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 15));
    await harness.jumpTo(tester, repsPage);
    // The count ends 20 s into the 40 s away
    await tester.pump(const Duration(seconds: 40));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);
    expect(
      await harness.storedLogs(tester, testSideRaises.id),
      hasLength(1),
      reason: 'stored at the end of the count, away from the page',
    );

    await harness.jumpTo(tester, plankPage);
    await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);

    final logs = await harness.storedLogs(tester, testSideRaises.id);
    expect(logs, hasLength(1));
    expect(logs.single.repetitions, 30);
    expect(restBar(p1), findsOneWidget);
    expect(
      find.descendant(of: restBar(p1), matching: find.text('0:40')),
      findsOneWidget,
      reason: 'the 60 s of rest started at the end of the count, 20 s ago',
    );
  });

  screenTest('a rest that ran out while away does not start on coming back', (
    tester,
  ) async {
    await openOn(tester, plankPage);

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 15));
    await harness.jumpTo(tester, repsPage);
    // The count ends at 35 s and its 60 s of rest at 95 s
    await tester.pump(const Duration(seconds: 90));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);
    await harness.jumpTo(tester, plankPage);
    await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);

    expect(await harness.storedLogs(tester, testSideRaises.id), hasLength(1));
    expect(restBar(p1), findsNothing);
  });

  /// The server unit of the text load (RF-20)
  const textoUnit = WeightUnit(id: 90, name: 'texto');

  /// The server list and the database carry the unit `texto`; before opening
  Future<void> withTextUnit(WidgetTester tester) async {
    await tester.runAsync(
      () => db
          .into(db.routineWeightUnitTable)
          .insert(
            RoutineWeightUnitTableCompanion.insert(id: textoUnit.id, name: textoUnit.name),
          ),
    );
    harness.weightUnits = const [kg, lb, textoUnit];
  }

  Finder loadField(String key) => find.descendant(
    of: find.byKey(ValueKey('load-$key')),
    matching: find.byType(EditableText),
    matchRoot: true,
  );

  /// Writes [text] in the load of the row and closes the keyboard: a focused
  /// field would keep the page alive
  Future<void> typeLoad(WidgetTester tester, String key, String text) async {
    await tester.enterText(loadField(key), text);
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pump();
  }

  /// Gives the row [key] the load `texto` «elástico verde»
  Future<void> textLoadOn(WidgetTester tester, String key) async {
    await tester.tap(find.byKey(ValueKey('load-unit-$key')));
    await tester.pumpAndSettle();
    // The only `texto` on screen is the item of the open menu
    await tester.tap(find.text('texto'));
    await tester.pumpAndSettle();
    await typeLoad(tester, key, 'elástico verde');
  }

  screenTest('clearing the text load during the count stores no set at its end', (
    tester,
  ) async {
    await withTextUnit(tester);
    await openOn(tester, plankPage);
    await textLoadOn(tester, p1);

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 10));
    await typeLoad(tester, p1, '');
    // 10:00:35 of the example: the end of the count
    await tester.pump(const Duration(seconds: 25));
    await settle(tester);

    expect(await harness.storedLogs(tester, testSideRaises.id), isEmpty);
    expect(
      find.text('Escreva a carga ou troque a unidade.'),
      findsOneWidget,
      reason: 'the warning of the check, as checking by hand shows it',
    );
    expect(restBar(p1), findsNothing);
    expect(startButton(p1), findsOneWidget);
  });

  screenTest('a count that ends on another page with an empty text load stores nothing', (
    tester,
  ) async {
    await withTextUnit(tester);
    await openOn(tester, plankPage);
    await textLoadOn(tester, p1);

    await start(tester, p1);
    await tester.pump(const Duration(seconds: 10));
    await typeLoad(tester, p1, '');
    await harness.jumpTo(tester, repsPage);
    // The count ends 25 s into the 40 s away
    await tester.pump(const Duration(seconds: 40));
    await settle(tester);
    expect(await harness.storedLogs(tester, testSideRaises.id), isEmpty);

    await harness.jumpTo(tester, plankPage);
    await settle(tester);
    expect(restBar(p1), findsNothing);
    expect(
      tester.widget<EditableText>(loadField(p1)).controller.text,
      '',
      reason: 'the row keeps its values, to be corrected',
    );

    await typeLoad(tester, p1, 'elástico azul');
    await harness.checkSet(tester, p1);
    final logs = await harness.storedLogs(tester, testSideRaises.id);
    expect(logs, hasLength(1));
    expect(logs.single.weightText, 'elástico azul');
    expect(logs.single.weightUnitId, textoUnit.id);
    expect(logs.single.repetitions, 30);
  });

  /// Runs [body] with the clock of the phone: the clock of the test plus the
  /// time the process slept, set by [sleep]. While the process sleeps the
  /// clock moves and no timer fires, so the next one wakes late.
  Future<void> withSleepingProcess(
    Future<void> Function(void Function(Duration slept) sleep) body,
  ) {
    final awake = clock;
    var slept = Duration.zero;
    return withClock(
      Clock(() => awake.now().add(slept)),
      () => body((duration) => slept += duration),
    );
  }

  screenTest('an end that wakes late counts the rest from the end of the count', (
    tester,
  ) async {
    await withSleepingProcess((sleep) async {
      await openOn(tester, plankPage);

      await start(tester, p1);
      await tester.pump(const Duration(seconds: 15));
      await harness.jumpTo(tester, repsPage);
      // The count ends at 35 s; the process sleeps 20 s and wakes at 55 s
      sleep(const Duration(seconds: 20));
      await tester.pump(const Duration(seconds: 20));
      await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);
      await harness.jumpTo(tester, plankPage);
      await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);

      final logs = await harness.storedLogs(tester, testSideRaises.id);
      expect(logs, hasLength(1));
      expect(logs.single.repetitions, 30);
      expect(
        find.descendant(of: restBar(p1), matching: find.text('0:40')),
        findsOneWidget,
        reason: 'the 60 s of rest count from the end of the count, not from the wake',
      );
    });
  });

  screenTest('an end that wakes after its rest would be over starts no rest', (
    tester,
  ) async {
    final haptics = harness.installHaptics(tester);
    await withSleepingProcess((sleep) async {
      await openOn(tester, plankPage);

      await start(tester, p1);
      await tester.pump(const Duration(seconds: 15));
      await harness.jumpTo(tester, repsPage);
      // The count ends at 35 s and its rest at 95 s; the process wakes at 105 s
      sleep(const Duration(seconds: 70));
      await tester.pump(const Duration(seconds: 20));
      await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);
      await harness.jumpTo(tester, plankPage);
      await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);

      expect(await harness.storedLogs(tester, testSideRaises.id), hasLength(1));
      expect(restBar(p1), findsNothing);
      expect(
        haptics,
        hasLength(1),
        reason: 'only the start: no vibration of an end or of a rest long gone',
      );
    });
  });

  screenTest(
    'in the background the end is scheduled as a notice and coming back cancels it',
    (tester) async {
      final haptics = harness.installHaptics(tester);
      await openOn(tester, plankPage);

      final at = await start(tester, p1);
      await tester.pump(const Duration(seconds: 8));
      harness.goBackground(tester);
      await tester.pump();

      verify(
        harness.noticeService.schedule(
          exerciseTimerNoticeId,
          at.add(const Duration(seconds: 35)),
          title: 'Tempo!',
          body: 'Side raises',
        ),
      ).called(1);
      expect(exerciseTimerNoticeId, isNot(anyOf(1, restNoticeId)));

      // The app is alive in the background when the count runs out: the notice
      // scheduled for this very moment is what says it
      await tester.pump(const Duration(seconds: 30));
      await settle(tester, stored: () => harness.gymState(tester).progressOf(p1).done);
      verifyNever(harness.noticeService.cancel(exerciseTimerNoticeId));
      expect(
        haptics,
        hasLength(1),
        reason: 'no vibration of the end out of view',
      );

      harness.comeBack(tester);
      await tester.pump();
      verify(harness.noticeService.cancel(exerciseTimerNoticeId)).called(greaterThanOrEqualTo(1));
    },
  );

  screenTest('turning the screen off keeps only one notice for the same countdown', (tester) async {
    await openOn(tester, plankPage);
    final at = await start(tester, p1);
    await tester.pump(const Duration(seconds: 8));

    harness.goBackground(tester);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    await tester.pump();

    verify(
      harness.noticeService.schedule(
        exerciseTimerNoticeId,
        at.add(const Duration(seconds: 35)),
        title: 'Tempo!',
        body: 'Side raises',
      ),
    ).called(1);
  });

  screenTest('the background notice follows the countdown that ends first', (tester) async {
    await openOn(tester, plankPage);
    await tester.enterText(repsField(p1), '45');
    await tester.pump();
    await start(tester, p1);
    await tester.pump(const Duration(seconds: 8));
    final secondStart = await start(tester, p2);

    harness.goBackground(tester);
    await tester.pump();

    verify(
      harness.noticeService.schedule(
        exerciseTimerNoticeId,
        secondStart.add(const Duration(seconds: 35)),
        title: 'Tempo!',
        body: 'Side raises',
      ),
    ).called(1);
  });

  screenTest('a row without a top counts down from the target', (tester) async {
    await openOn(tester, noTopPage);
    expect(fieldOf(tester, n1), '45');

    await start(tester, n1);
    await tester.pump(const Duration(seconds: 5));

    expect(countOf(tester, n1), '45');
  });

  screenTest('running the timer on a checked row updates the same set', (
    tester,
  ) async {
    await openOn(tester, plankPage);
    await harness.checkSet(tester, p1);
    final first = (await harness.storedLogs(tester, testSideRaises.id)).single;
    expect(first.repetitions, 30);

    await tester.enterText(repsField(p1), '25');
    await tester.pump();
    await start(tester, p1);
    await tester.pump(const Duration(seconds: 5));
    expect(countOf(tester, p1), '25');
    await tester.pump(const Duration(seconds: 25));
    await settle(
      tester,
      stored: () => harness.gymState(tester).progressOf(p1).loggedEntry?.repetitions == 25,
    );

    final logs = await harness.storedLogs(tester, testSideRaises.id);
    expect(logs, hasLength(1), reason: 'no second set');
    expect(logs.single.id, first.id);
    expect(logs.single.repetitions, 25);
  });

  screenTest('an alternating row runs once, ends five seconds after thirty and stores once', (
    tester,
  ) async {
    final haptics = harness.installHaptics(tester);
    await openOn(tester, alternatingPage);

    final at = await start(tester, a1);
    await tester.pump(const Duration(seconds: 5));
    expect(countOf(tester, a1), '30');
    expect(find.text('Lado 1 de 2'), findsNothing);

    await tester.pump(const Duration(seconds: 29));
    await settle(tester);
    expect(countOf(tester, a1), '1');
    expect(await harness.storedLogs(tester, testSquats.id), isEmpty);

    await tester.pump(const Duration(seconds: 1));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(a1).done);
    expect(clock.now(), at.add(const Duration(seconds: 35)));
    expect(find.text('Troque de lado'), findsNothing);
    expect(await harness.storedLogs(tester, testSquats.id), hasLength(1));
    expect(haptics, hasLength(2), reason: 'one start and one end, no second side');

    await tester.pump(const Duration(seconds: 60));
    await settle(tester, stored: () => harness.gymState(tester).progressOf(a1).done);
    final logs = await harness.storedLogs(tester, testSquats.id);
    expect(logs, hasLength(1), reason: 'no second count after the first');
    expect(logs.single.repetitions, 30);
  });

  screenTest(
    'in the background each side schedules the notice for the end of both sides',
    (tester) async {
      await openOn(tester, eachPage);

      final at = await start(tester, e1);
      await tester.pump(const Duration(seconds: 8));
      harness.goBackground(tester);
      await tester.pump();

      // 5 s of get-ready, 30 s, 5 s to switch, 30 s: 70 s after the start
      verify(
        harness.noticeService.schedule(
          exerciseTimerNoticeId,
          at.add(const Duration(seconds: 70)),
          title: 'Tempo!',
          body: 'Curls',
        ),
      ).called(1);
      verifyNever(
        harness.noticeService.schedule(
          exerciseTimerNoticeId,
          at.add(const Duration(seconds: 35)),
          title: anyNamed('title'),
          body: anyNamed('body'),
        ),
      );
    },
  );

  screenTest('with the last set values on, a row in seconds still opens at the top', (
    tester,
  ) async {
    await harness.addEarlierSecondsLog(
      tester,
      exerciseId: testSideRaises.id,
      slotEntryId: plankEntry,
      date: DateTime(2026, 11, 11, 18, 30),
      seconds: 25,
    );
    await tester.runAsync(() => harness.setStickySetValues(true));

    await openOn(tester, plankPage);

    expect(fieldOf(tester, p1), '30', reason: 'not the 25 of the last time');
    expect(fieldOf(tester, p2), '30');
  });

  screenTest('with the last set values on, a row without a top opens at the target', (
    tester,
  ) async {
    await harness.addEarlierSecondsLog(
      tester,
      exerciseId: testCrunches.id,
      slotEntryId: noTopEntry,
      date: DateTime(2026, 11, 11, 18, 30),
      seconds: 40,
    );
    await tester.runAsync(() => harness.setStickySetValues(true));

    await openOn(tester, noTopPage);

    expect(fieldOf(tester, n1), '45', reason: 'not the 40 of the last time');
  });

  screenTest('with the last set values on, a value typed after opening stays', (
    tester,
  ) async {
    await harness.addEarlierSecondsLog(
      tester,
      exerciseId: testSideRaises.id,
      slotEntryId: plankEntry,
      date: DateTime(2026, 11, 11, 18, 30),
      seconds: 25,
    );
    await tester.runAsync(() => harness.setStickySetValues(true));
    await openOn(tester, plankPage);
    await tester.enterText(repsField(p1), '22');
    await tester.pump();

    await harness.jumpTo(tester, repsPage);
    await harness.jumpTo(tester, plankPage);

    expect(fieldOf(tester, p1), '22');
  });
}
