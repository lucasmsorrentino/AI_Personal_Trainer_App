/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/personal/text_load/form/text_load_field.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/exercise_page/parts/row_seed.dart';

import '../../../../test_data/exercises.dart';
import '../../workout/exercise_page/exercise_page_harness.dart';

/// A Wednesday evening, a week after the earlier workouts of the tests
final _now = DateTime(2026, 11, 18, 18, 0);

const _checkTip = 'Marcar a série';

/// The server unit of the text load (RF-20), as the tests ship it in the list
const textoUnit = WeightUnit(id: 90, name: 'texto');

const elastic = 'elástico verde';

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late ExercisePageHarness harness;

  /// Runs [body] with the database open, the clock fixed at [_now]. With
  /// [withTextUnit] the server list and the database carry the unit `texto`.
  void rowTest(
    String description,
    Future<void> Function(WidgetTester tester) body, {
    bool withTextUnit = true,
  }) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (tester) async {
      db = (await tester.runAsync(ExercisePageHarness.openDatabase))!;
      addTearDown(db.close);
      if (withTextUnit) {
        await tester.runAsync(() async {
          await db
              .into(db.routineWeightUnitTable)
              .insert(
                RoutineWeightUnitTableCompanion.insert(id: textoUnit.id, name: textoUnit.name),
              );
        });
      }
      harness = ExercisePageHarness(db);
      if (withTextUnit) {
        harness.weightUnits = const [kg, lb, textoUnit];
      }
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

  /// The item of the open unit menu named [name]
  Finder unitItem(String name) => find.descendant(
    of: find.byType(PopupMenuItem<WeightUnit>),
    matching: find.text(name),
  );

  /// Opens the unit menu of the row [key] and chooses [unit]
  Future<void> chooseUnit(WidgetTester tester, String key, WeightUnit unit) async {
    await tester.tap(find.byKey(ValueKey('load-unit-$key')));
    await tester.pumpAndSettle();
    await tester.tap(unitItem(unit.name));
    await tester.pumpAndSettle();
  }

  Future<void> openAt(WidgetTester tester, int page) async {
    await harness.open(tester, const ExercisePageHooks());
    await harness.jumpTo(tester, page);
  }

  /// Stores a set of an earlier workout with the load in text
  Future<void> addEarlierTextLog(
    WidgetTester tester, {
    required int exerciseId,
    required DateTime date,
    required String text,
    num reps = 8,
    num? rir = 1,
  }) async {
    final log = Log(
      exerciseId: exerciseId,
      routineId: routineId,
      iteration: iteration,
      slotEntryId: squatsEntry,
      repetitions: reps,
      rir: rir,
      weightUnitId: textoUnit.id,
      weightUnitObj: textoUnit,
      weightText: text,
      date: date,
    );
    await tester.runAsync(() => db.into(db.workoutLogTable).insert(log.toCompanion()));
  }

  final s1 = setKey(squatsEntry, 1);
  final s2 = setKey(squatsEntry, 2);
  final s3 = setKey(squatsEntry, 3);

  group('the field of the row', () {
    rowTest('the load cell is numeric for kilos and text for the texto unit', (tester) async {
      await openAt(tester, squatsPage);

      expect(find.byType(TextLoadField), findsNothing, reason: 'kilos is a numeric field');
      expect(
        tester.widget<EditableText>(field('load', s1)).keyboardType,
        const TextInputType.numberWithOptions(decimal: true),
      );

      await chooseUnit(tester, s1, textoUnit);

      expect(find.byType(TextLoadField), findsOneWidget);
      expect(tester.widget<EditableText>(field('load', s1)).keyboardType, TextInputType.text);
      expect(
        find.descendant(of: find.byKey(ValueKey('load-unit-$s1')), matching: find.text('texto')),
        findsOneWidget,
        reason: 'the unit stays beside the field',
      );
      expect(check(s1), findsOneWidget, reason: 'the row can still be checked');
    });

    rowTest('choosing texto clears the weight and opens the text field', (tester) async {
      await openAt(tester, squatsPage);
      expect(textOf(tester, 'load', s1), '20');

      await chooseUnit(tester, s1, textoUnit);
      expect(textOf(tester, 'load', s1), '');

      // The weight of the plan does not come back with the numeric field
      await chooseUnit(tester, s1, kg);
      expect(textOf(tester, 'load', s1), '');
      expect(textOf(tester, 'reps', s1), '10', reason: 'only the load changed');
    });

    rowTest('the text field starts with the last text used for the exercise', (tester) async {
      await addEarlierTextLog(
        tester,
        exerciseId: testSquats.id,
        date: DateTime(2026, 11, 11, 18, 30),
        text: elastic,
      );
      await openAt(tester, squatsPage);

      await chooseUnit(tester, s1, textoUnit);

      expect(textOf(tester, 'load', s1), elastic);
    });

    rowTest('going back to kilos clears the text', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, elastic);

      await chooseUnit(tester, s1, kg);
      await chooseUnit(tester, s1, textoUnit);

      expect(textOf(tester, 'load', s1), '');
    });
  });

  group('the check', () {
    rowTest('checking stores the text, a null weight and the texto unit', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, elastic);

      await tapCheck(tester, s1);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(1));
      expect(stored.single.weightText, elastic);
      expect(stored.single.weight, isNull);
      expect(stored.single.weightUnitId, textoUnit.id);
      expect(stored.single.repetitions, 10);
      expect(tipOf(tester, s1), doneTip);
    });

    rowTest('checking with an empty text shows the message and stores nothing', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);

      await tapCheck(tester, s1, refusal: 'Escreva a carga ou troque a unidade.');

      expect(find.text('Escreva a carga ou troque a unidade.'), findsOneWidget);
      expect(await harness.storedLogs(tester, testSquats.id), isEmpty);
      expect(tipOf(tester, s1), _checkTip);
      expect(harness.gymState(tester).progressOf(s1).done, isFalse);
    });

    rowTest('a text of sixty one characters cannot be typed or stored', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);

      await type(tester, 'load', s1, 'a' * (Log.maxWeightTextChars + 1));

      expect(textOf(tester, 'load', s1), 'a' * Log.maxWeightTextChars);
      await tapCheck(tester, s1);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(1));
      expect(stored.single.weightText, 'a' * Log.maxWeightTextChars);
    });

    rowTest('a text of sixty characters is stored', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, 'a' * Log.maxWeightTextChars);

      await tapCheck(tester, s1);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(1));
      expect(stored.single.weightText, 'a' * Log.maxWeightTextChars);
    });

    rowTest('a text of thirty one symbols outside the basic plane is stored', (tester) async {
      // U+1F7E2 is one code point, two UTF-16 units: 31 symbols are 31
      // characters for Python and Postgres, so under the cap of sixty
      final greens = '\u{1F7E2}' * 31;
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, greens);
      expect(textOf(tester, 'load', s1), greens);

      await tapCheck(tester, s1);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(1));
      expect(stored.single.weightText, greens);
      expect(stored.single.weight, isNull);
      expect(stored.single.weightUnitId, textoUnit.id);
    });

    rowTest('an overlong text seeded from the last set is rejected and stores nothing', (
      tester,
    ) async {
      await addEarlierTextLog(
        tester,
        exerciseId: testSquats.id,
        date: DateTime(2026, 11, 11, 18, 30),
        text: 'a' * (Log.maxWeightTextChars + 1),
      );
      await tester.runAsync(() => harness.setStickySetValues(true));
      await openAt(tester, squatsPage);

      await tapCheck(tester, s1, refusal: 'A carga em texto tem no máximo 60 caracteres.');

      expect(find.text('A carga em texto tem no máximo 60 caracteres.'), findsOneWidget);
      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(1), reason: 'only the historical set stays');
      expect(stored.single.weightText, 'a' * (Log.maxWeightTextChars + 1));
      expect(tipOf(tester, s1), _checkTip);
      expect(harness.gymState(tester).progressOf(s1).done, isFalse);
    });

    rowTest('a text of only spaces is rejected like an empty one', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, '   ');

      await tapCheck(tester, s1, refusal: 'Escreva a carga ou troque a unidade.');

      expect(find.text('Escreva a carga ou troque a unidade.'), findsOneWidget);
      expect(await harness.storedLogs(tester, testSquats.id), isEmpty);
      expect(tipOf(tester, s1), _checkTip);
    });

    rowTest('a numeric check after a typed text stores no text', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, elastic);

      await chooseUnit(tester, s1, kg);
      await type(tester, 'load', s1, '22');

      await tapCheck(tester, s1);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(1));
      expect(stored.single.weightText, isNull);
      expect(stored.single.weight, 22);
      expect(stored.single.weightUnitId, kg.id);
    });

    rowTest('editing a stored text set back to kilos removes the stored text', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, elastic);

      await tapCheck(tester, s1);

      var stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored.single.weightText, elastic, reason: 'the set is first stored with the text');

      await chooseUnit(tester, s1, kg);
      await type(tester, 'load', s1, '22');

      await tapCheck(tester, s1);

      stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(1), reason: 'the correction updates the set, does not add another');
      expect(stored.single.weightText, isNull);
      expect(stored.single.weight, 22);
      expect(stored.single.weightUnitId, kg.id);
    });
  });

  group('the server list', () {
    // Guarda: sem a unidade «texto» na lista do servidor, nada muda na tela
    rowTest('without the texto unit in the list the cell is the numeric one', (tester) async {
      await openAt(tester, squatsPage);

      expect(find.byType(TextLoadField), findsNothing);
      expect(textOf(tester, 'load', s1), '20');

      await tester.tap(find.byKey(ValueKey('load-unit-$s1')));
      await tester.pumpAndSettle();
      expect(unitItem('texto'), findsNothing);
    }, withTextUnit: false);
  });

  group('one touch to repeat', () {
    rowTest('a row starts with the text of the last set of the exercise', (tester) async {
      await addEarlierTextLog(
        tester,
        exerciseId: testSquats.id,
        date: DateTime(2026, 11, 11, 18, 30),
        text: elastic,
      );
      await tester.runAsync(() => harness.setStickySetValues(true));
      await openAt(tester, squatsPage);

      expect(find.byType(TextLoadField), findsNWidgets(3));
      expect(textOf(tester, 'load', s1), elastic);
      expect(textOf(tester, 'reps', s1), '8', reason: 'the sticky values of the last set');

      // Um toque no check grava o mesmo texto
      await tapCheck(tester, s1);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored.last.weightText, elastic);
      expect(stored.last.weightUnitId, textoUnit.id);
      expect(stored.last.weight, isNull);
    });

    rowTest('with sticky off the text of the last set seeds the row and one check stores it', (
      tester,
    ) async {
      await addEarlierTextLog(
        tester,
        exerciseId: testSquats.id,
        date: DateTime(2026, 11, 11, 18, 30),
        text: elastic,
      );
      await tester.runAsync(() => harness.setStickySetValues(false));
      await openAt(tester, squatsPage);

      expect(find.byType(TextLoadField), findsNWidgets(3));
      expect(textOf(tester, 'load', s1), elastic);
      expect(textOf(tester, 'reps', s1), '10', reason: 'sticky off: the repetitions of the plan');
      expect(textOf(tester, 'rir', s1), '2', reason: 'sticky off: the RiR of the plan');

      await tapCheck(tester, s1);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored.last.weightText, elastic);
      expect(stored.last.weightUnitId, textoUnit.id);
      expect(stored.last.weight, isNull);
      expect(stored.last.repetitions, 10);
    });

    // Guarda: com a opção desligada, a carga numérica continua a do plano
    rowTest('with sticky off a numeric last set keeps the plan target', (tester) async {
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

      expect(find.byType(TextLoadField), findsNothing);
      expect(textOf(tester, 'load', s1), '20');
      expect(textOf(tester, 'reps', s1), '10');
      expect(textOf(tester, 'rir', s1), '2');
    });

    rowTest('the text of a checked set carries to the unchecked rows of the same entry', (
      tester,
    ) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, 'elástico azul');

      await tapCheck(tester, s1);

      for (final key in [s2, s3]) {
        expect(textOf(tester, 'load', key), 'elástico azul', reason: key);
        expect(
          tester.widget(find.byKey(ValueKey('load-$key'))),
          isA<TextLoadField>(),
          reason: 'the unit carried too: $key',
        );
        expect(textOf(tester, 'reps', key), '10', reason: 'the plan stays: $key');
      }
    });

    rowTest('the text carried to an already edited row is stored with it', (tester) async {
      await openAt(tester, squatsPage);
      await type(tester, 'reps', s2, '9');
      await chooseUnit(tester, s1, textoUnit);
      await type(tester, 'load', s1, 'elástico azul');

      await tapCheck(tester, s1);

      expect(tester.widget(find.byKey(ValueKey('load-$s2'))), isA<TextLoadField>());
      expect(textOf(tester, 'load', s2), 'elástico azul');
      expect(textOf(tester, 'reps', s2), '9', reason: 'the repetitions typed before stay');

      await tapCheck(tester, s2);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(2));
      final edited = stored.firstWhere((log) => log.repetitions == 9);
      expect(edited.weightText, 'elástico azul');
      expect(edited.weight, isNull);
      expect(edited.weightUnitId, textoUnit.id);
    });

    rowTest('the text typed in an already edited row survives a numeric carry', (tester) async {
      await openAt(tester, squatsPage);
      await chooseUnit(tester, s2, textoUnit);
      await type(tester, 'load', s2, 'elástico azul');
      await type(tester, 'reps', s2, '9');

      await tapCheck(tester, s1);

      expect(tester.widget(find.byKey(ValueKey('load-$s2'))), isA<TextLoadField>());
      expect(textOf(tester, 'load', s2), 'elástico azul', reason: 'what was typed stays');
      expect(textOf(tester, 'reps', s2), '9');

      await tapCheck(tester, s2);

      final stored = await harness.storedLogs(tester, testSquats.id);
      expect(stored, hasLength(2));
      final edited = stored.firstWhere((log) => log.repetitions == 9);
      expect(edited.weightText, 'elástico azul');
      expect(edited.weight, isNull);
      expect(edited.weightUnitId, textoUnit.id);
    });

    // Guarda: a regra de hoje para quem treina em quilos não muda
    rowTest('a row of an exercise last done in kilos starts as today', (tester) async {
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

      expect(find.byType(TextLoadField), findsNothing);
      expect(textOf(tester, 'load', s1), '25');
      expect(textOf(tester, 'reps', s1), '8');
      expect(textOf(tester, 'rir', s1), '1');
    });
  });

  group('seedDraft', () {
    Log planned() => Log(
      exerciseId: testSquats.id,
      routineId: routineId,
      iteration: iteration,
      slotEntryId: squatsEntry,
      repetitions: 10,
      repetitionsTarget: 10,
      weight: 20,
      weightTarget: 20,
      weightUnitObj: kg,
      rir: 2,
      rirTarget: 2,
    );

    Log textSet({String text = elastic, num reps = 8, num? rir = 1}) => Log(
      id: 'last',
      exerciseId: testSquats.id,
      routineId: 3,
      iteration: 9,
      slotEntryId: 55,
      repetitions: reps,
      rir: rir,
      weightUnitId: textoUnit.id,
      weightUnitObj: textoUnit,
      weightText: text,
    );

    test('the text of the last set of the exercise seeds also with sticky off', () {
      final draft = seedDraft(planned: planned(), lastOfExercise: textSet(), sticky: false);

      expect(draft.weightText, elastic);
      expect(draft.weightUnitId, textoUnit.id);
      expect(draft.weight, isNull);
      expect(draft.repetitions, 10, reason: 'sticky off: the repetitions of the plan');
      expect(draft.rir, 2);
    });

    test('with sticky on the last set seeds the values and the text', () {
      final draft = seedDraft(planned: planned(), lastOfExercise: textSet(), sticky: true);

      expect(draft.weightText, elastic);
      expect(draft.repetitions, 8);
      expect(draft.rir, 1);
    });

    test('the load carried from a checked set of the entry carries the text', () {
      final draft = seedDraft(
        planned: planned(),
        lastCheckedOfEntry: textSet(text: 'elástico azul'),
        sticky: false,
      );

      expect(draft.weightText, 'elástico azul');
      expect(draft.weightUnitId, textoUnit.id);
      expect(draft.weight, isNull);
    });

    test('a numeric load carried from a checked set clears the text of the seed', () {
      final numeric = Log(
        id: 'checked',
        exerciseId: testSquats.id,
        routineId: routineId,
        slotEntryId: squatsEntry,
        repetitions: 9,
        weight: 22,
        weightUnitId: kg.id,
        weightUnitObj: kg,
      );
      final draft = seedDraft(
        planned: planned(),
        lastCheckedOfEntry: numeric,
        lastOfExercise: textSet(),
        sticky: true,
      );

      expect(draft.weight, 22);
      expect(draft.weightUnitId, kg.id);
      expect(draft.weightText, isNull, reason: 'the carry of a numeric set leaves no text behind');
    });
  });
}
