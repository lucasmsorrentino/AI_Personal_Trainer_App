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
import 'package:wger/personal/wellness/closing/closing_strings.dart';

void main() {
  Future<ClosingStrings> stringsOf(WidgetTester tester, Locale locale) async {
    ClosingStrings? captured;
    await tester.pumpWidget(
      MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) {
            captured = ClosingStrings.of(context);
            return const SizedBox();
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    return captured!;
  }

  testWidgets('portuguese shows the questions and the save-failed notice', (tester) async {
    final strings = await stringsOf(tester, const Locale('pt'));

    expect(strings.effort, 'Esforço geral');
    expect(strings.effortLow, 'muito leve');
    expect(strings.effortHigh, 'máximo');
    expect(strings.pains, 'Dores depois do treino');
    expect(strings.saveFailed, 'Não deu para salvar o esforço e as dores. Tente de novo.');
    expect(strings.tryAgain, 'Tentar de novo');
  });

  testWidgets('english shows the questions and the save-failed notice', (tester) async {
    final strings = await stringsOf(tester, const Locale('en'));

    expect(strings.effort, 'Overall effort');
    expect(strings.effortLow, 'very light');
    expect(strings.effortHigh, 'maximum');
    expect(strings.pains, 'Pains after the workout');
    expect(strings.saveFailed, 'Could not save the effort and pains. Try again.');
    expect(strings.tryAgain, 'Try again');
  });
}
