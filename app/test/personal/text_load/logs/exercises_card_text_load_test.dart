/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/session.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/widgets/logs/exercises_expansion_card.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';

import '../../../../test_data/exercises.dart';

/// The exercises card of the history summary with a set in text (RF-20): the
/// seam is the card with a session of one exercise; the oracle is the literal
/// subtitle of the best set.
void main() {
  const kg = WeightUnit(id: 1, name: 'kg');
  const textoUnit = WeightUnit(id: 90, name: 'texto');
  const reps = RepetitionUnit(id: REP_UNIT_REPETITIONS_ID, name: 'Repetitions');
  const elastic = 'elástico verde';

  Log log({num? weight, WeightUnit? unit, String? text}) {
    final log = Log(
      id: 'log-1',
      exerciseId: testSquats.id,
      routineId: 100,
      slotEntryId: 10,
      iteration: 1,
      repetitions: 12,
      repetitionsUnitId: reps.id,
      repetitionsUnitObj: reps,
      weight: weight,
      weightUnitId: unit?.id,
      weightUnitObj: unit,
      weightText: text,
      date: DateTime.utc(2026, 11, 18, 10),
    );
    log.exercise = testSquats;
    return log;
  }

  Future<void> pumpCard(WidgetTester tester, List<Log> logs) async {
    tester.view.physicalSize = const Size(800, 1400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    final session = WorkoutSession(
      id: 'session-1',
      routineId: 100,
      datetimeStart: DateTime.utc(2026, 11, 18, 10),
      datetimeEnd: DateTime.utc(2026, 11, 18, 11),
      logs: logs,
    );
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('pt', 'BR'),
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(body: ExercisesCard(session, const [])),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('the best-set subtitle shows the text load', (tester) async {
    await pumpCard(tester, [log(unit: textoUnit, text: elastic)]);

    expect(find.text('Série principal: $elastic'), findsOneWidget);
    expect(find.textContaining('N/A'), findsNothing);
  });

  testWidgets('the best-set subtitle keeps the heaviest set next to a text one', (tester) async {
    await pumpCard(tester, [log(unit: textoUnit, text: elastic), log(weight: 20, unit: kg)]);

    expect(find.text('Série principal: 20 kg'), findsOneWidget);
  });
}
