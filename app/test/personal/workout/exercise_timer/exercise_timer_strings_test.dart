/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_strings.dart';

void main() {
  Future<ExerciseTimerStrings> stringsOf(
    WidgetTester tester,
    Locale locale,
  ) async {
    ExerciseTimerStrings? captured;
    await tester.pumpWidget(
      MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) {
            captured = ExerciseTimerStrings.of(context);
            return const SizedBox();
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    return captured!;
  }

  testWidgets('portuguese says the phases, the sides and the notice', (
    tester,
  ) async {
    final strings = await stringsOf(tester, const Locale('pt'));

    expect(strings.getReady, 'Prepare-se');
    expect(strings.switchSide, 'Troque de lado');
    expect(strings.sideOf(1, 2), 'Lado 1 de 2');
    expect(strings.sideOf(2, 2), 'Lado 2 de 2');
    expect(strings.start, 'Iniciar a contagem');
    expect(strings.stop, 'Parar a contagem');
    expect(strings.noticeTitle, 'Tempo!');
  });

  testWidgets('english says the phases, the sides and the notice', (
    tester,
  ) async {
    final strings = await stringsOf(tester, const Locale('en'));

    expect(strings.getReady, 'Get ready');
    expect(strings.switchSide, 'Switch sides');
    expect(strings.sideOf(1, 2), 'Side 1 of 2');
    expect(strings.sideOf(2, 2), 'Side 2 of 2');
    expect(strings.start, 'Start the timer');
    expect(strings.stop, 'Stop the timer');
    expect(strings.noticeTitle, 'Time!');
  });
}
