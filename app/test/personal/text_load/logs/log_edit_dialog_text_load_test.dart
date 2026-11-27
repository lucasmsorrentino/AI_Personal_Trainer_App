/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/features/routines/widgets/logs/log_edit_dialog.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/text_load/form/text_load_field.dart';

import '../../../helpers/in_memory_drift.dart';

/// The edit dialog of the history with the text load (RF-20): the seam is the
/// dialog itself over the real log repository on an in-memory database; the
/// oracle is the row read back through the repository.
void main() {
  const kg = WeightUnit(id: 1, name: 'kg');
  const textoUnit = WeightUnit(id: 90, name: 'texto');
  const reps = RepetitionUnit(id: REP_UNIT_REPETITIONS_ID, name: 'Repetitions');
  const elastic = 'elástico verde';

  late DriftPowersyncDatabase db;
  late WorkoutLogRepository repo;

  setUp(() async {
    db = await openTestDatabase();
    for (final unit in [kg, textoUnit]) {
      await db
          .into(db.routineWeightUnitTable)
          .insert(RoutineWeightUnitTableCompanion.insert(id: unit.id, name: unit.name));
    }
    await db
        .into(db.routineRepetitionUnitTable)
        .insert(RoutineRepetitionUnitTableCompanion.insert(id: reps.id, name: reps.name));
    repo = WorkoutLogRepository(db);
  });

  tearDown(() async {
    await db.close();
  });

  Log textLog() => Log(
    id: 'log-1',
    exerciseId: 1,
    routineId: 100,
    slotEntryId: 10,
    iteration: 1,
    repetitions: 12,
    repetitionsUnitId: reps.id,
    repetitionsUnitObj: reps,
    weightUnitId: textoUnit.id,
    weightUnitObj: textoUnit,
    weightText: elastic,
    date: DateTime.utc(2026, 11, 18, 10),
  );

  Log kiloLog() => Log(
    id: 'log-1',
    exerciseId: 1,
    routineId: 100,
    slotEntryId: 10,
    iteration: 1,
    repetitions: 12,
    repetitionsUnitId: reps.id,
    repetitionsUnitObj: reps,
    weight: 20,
    weightUnitId: kg.id,
    weightUnitObj: kg,
    date: DateTime.utc(2026, 11, 18, 10),
  );

  /// The stored row, read back through the repository
  Future<Log> stored() async => (await repo.getLogsByIds(['log-1'])).single;

  Future<void> openDialog(WidgetTester tester, Log log) async {
    tester.view.physicalSize = const Size(800, 1400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.runAsync(() => db.into(db.workoutLogTable).insert(log.toCompanion()));
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          workoutLogRepositoryProvider.overrideWithValue(repo),
          routineWeightUnitProvider.overrideWith((ref) => Stream.value(const [kg, textoUnit])),
          routineRepetitionUnitProvider.overrideWith((ref) => Stream.value(const [reps])),
        ],
        child: MaterialApp(
          locale: const Locale('pt', 'BR'),
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: Scaffold(
            body: Builder(
              builder: (context) => TextButton(
                onPressed: () => showLogEditDialog(context, log),
                child: const SizedBox.expand(),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(TextButton));
    await tester.pumpAndSettle();
  }

  Future<void> save(WidgetTester tester) async {
    await tester.tap(find.byKey(const ValueKey('edit-save-button')));
    await tester.pumpAndSettle();
  }

  /// The item of the open unit menu of the text field, named [name]
  Finder unitItem(String name) => find.descendant(
    of: find.byType(PopupMenuItem<WeightUnit>),
    matching: find.text(name),
  );

  /// The item of the unit menu inside the numeric field, named [name]
  Finder numericUnitItem(String name) => find.descendant(
    of: find.byType(PopupMenuItem<int>),
    matching: find.text(name),
  );

  testWidgets('editing a text set to kilos clears the text', (tester) async {
    await openDialog(tester, textLog());

    expect(find.byType(TextLoadField), findsOneWidget);
    expect(
      tester
          .widget<EditableText>(
            find.descendant(
              of: find.byKey(const ValueKey('edit-text-load-widget')),
              matching: find.byType(EditableText),
            ),
          )
          .controller
          .text,
      elastic,
    );

    await tester.tap(find.byKey(const ValueKey('edit-weight-unit-menu')));
    await tester.pumpAndSettle();
    await tester.tap(unitItem('kg'));
    await tester.pumpAndSettle();

    final kilos = find.descendant(
      of: find.byKey(const ValueKey('edit-weight-widget')),
      matching: find.byType(TextFormField),
    );
    expect(kilos, findsOneWidget);
    await tester.enterText(kilos, '20');

    await save(tester);

    final read = (await tester.runAsync(stored))!;
    expect(read.weight, 20);
    expect(read.weightUnitId, kg.id);
    expect(read.weightText, isNull, reason: 'the old text must not come back with the kilos');
    expect(read.repetitions, 12);
  });

  testWidgets('editing a kilo set to text clears the weight', (tester) async {
    await openDialog(tester, kiloLog());

    await tester.tap(
      find.descendant(
        of: find.byKey(const ValueKey('edit-weight-widget')),
        matching: find.byType(PopupMenuButton<int>),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(numericUnitItem('texto'));
    await tester.pumpAndSettle();

    final textField = find.descendant(
      of: find.byKey(const ValueKey('edit-text-load-widget')),
      matching: find.byType(EditableText),
    );
    expect(textField, findsOneWidget);
    await tester.enterText(textField, elastic);

    await save(tester);

    final read = (await tester.runAsync(stored))!;
    expect(read.weightText, elastic);
    expect(read.weightUnitId, textoUnit.id);
    expect(read.weight, isNull, reason: 'the old kilos must not come back with the text');
    expect(read.repetitions, 12);
  });

  testWidgets('saving with the texto unit and an empty text is barred', (tester) async {
    await openDialog(tester, kiloLog());

    await tester.tap(
      find.descendant(
        of: find.byKey(const ValueKey('edit-weight-widget')),
        matching: find.byType(PopupMenuButton<int>),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(numericUnitItem('texto'));
    await tester.pumpAndSettle();

    await save(tester);

    expect(find.text('Escreva a carga ou troque a unidade.'), findsOneWidget);
    final read = (await tester.runAsync(stored))!;
    expect(read.weight, 20, reason: 'nothing was stored');
    expect(read.weightUnitId, kg.id);
    expect(read.weightText, isNull);
  });
}
