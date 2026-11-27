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
import 'package:wger/personal/workout/rest/rest_strings.dart';

void main() {
  Future<RestStrings> stringsOf(WidgetTester tester, Locale locale) async {
    RestStrings? captured;
    await tester.pumpWidget(
      MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) {
            captured = RestStrings.of(context);
            return const SizedBox();
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    return captured!;
  }

  testWidgets('portuguese shows the label of the transition and the notice', (tester) async {
    final strings = await stringsOf(tester, const Locale('pt'));

    expect(strings.transitionLabel, 'Transição para o próximo exercício');
    expect(strings.restEndedTitle, 'Descanso terminado');
    expect(strings.noticeChannelName, 'Avisos do treino');
  });

  testWidgets('english shows the label of the transition and the notice', (tester) async {
    final strings = await stringsOf(tester, const Locale('en'));

    expect(strings.transitionLabel, 'Transition to the next exercise');
    expect(strings.restEndedTitle, 'Rest ended');
    expect(strings.noticeChannelName, 'Workout notices');
  });
}
