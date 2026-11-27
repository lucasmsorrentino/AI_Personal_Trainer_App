/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/parts/load_cell.dart';

import '../../../../../test_data/exercises.dart';

const _kg = WeightUnit(id: 1, name: 'kg');
const _lb = WeightUnit(id: 2, name: 'lb');

final _row = SetRowInfo(
  key: 'log:101:1',
  config: SetConfigData(
    exerciseId: testSquats.id,
    exercise: testSquats,
    slotEntryId: 101,
    weight: 20,
    weightUnitId: _kg.id,
    weightUnit: _kg,
  ),
  number: 1,
  side: PlanSide.none,
  showExerciseName: false,
  done: false,
);

final _draft = Log(
  exerciseId: testSquats.id,
  routineId: 7,
  iteration: 1,
  slotEntryId: 101,
  repetitions: 10,
  weight: 20,
  weightUnitId: _kg.id,
  weightUnitObj: _kg,
);

void main() {
  /// The load cell of a row, the units of the server read from [units]
  Future<List<Log>> show(WidgetTester tester, Stream<List<WeightUnit>> units) async {
    final changes = <Log>[];
    await tester.pumpWidget(
      ProviderScope(
        overrides: [routineWeightUnitProvider.overrideWith((ref) => units)],
        child: MaterialApp(
          locale: const Locale('pt', 'BR'),
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: Scaffold(
            body: LoadCell(row: _row, draft: _draft, onChanged: changes.add),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    addTearDown(() => tester.pumpWidget(const SizedBox()));
    return changes;
  }

  testWidgets('the unit says so while the units are read', (tester) async {
    await show(tester, StreamController<List<WeightUnit>>().stream);

    expect(find.byTooltip('Carregando as unidades…'), findsOneWidget);
    expect(find.text('kg'), findsOneWidget, reason: 'the unit of the row stays');

    await tester.tap(find.text('kg'));
    await tester.pumpAndSettle();
    expect(find.text('lb'), findsNothing);
  });

  testWidgets('the unit says when the units could not be read', (tester) async {
    await show(tester, Stream.error(Exception('disk I/O error')));

    expect(find.byTooltip('Não deu para ler as unidades.'), findsOneWidget);
    expect(find.text('kg'), findsOneWidget, reason: 'the unit of the row stays');
  });

  testWidgets('the unit menu keeps the units it read when a later read fails', (tester) async {
    final units = StreamController<List<WeightUnit>>();
    final changes = await show(tester, units.stream);
    units.add(const [_kg, _lb]);
    await tester.pumpAndSettle();
    units.addError(Exception('disk I/O error'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('kg'));
    await tester.pumpAndSettle();
    expect(find.text('lb'), findsOneWidget, reason: 'the menu of the units read before');
    await tester.tap(find.text('lb'));
    await tester.pumpAndSettle();

    expect(changes, hasLength(1));
    expect(changes.single.weightUnitObj, _lb);
    expect(changes.single.weight, 20);
  });
}
