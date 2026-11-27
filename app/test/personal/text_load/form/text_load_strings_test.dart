/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/text_load/form/text_load_strings.dart';

void main() {
  // Os oráculos são os literais da decisão do dono (RF-20, 16/11/2026)
  Future<TextLoadStrings> stringsOf(WidgetTester tester, Locale locale) async {
    late BuildContext captured;
    await tester.pumpWidget(
      MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) {
            captured = context;
            return const Scaffold(body: SizedBox());
          },
        ),
      ),
    );
    return TextLoadStrings.of(captured);
  }

  testWidgets('the hint and the empty-field message in Portuguese', (tester) async {
    final strings = await stringsOf(tester, const Locale('pt', 'BR'));

    expect(strings.hint, 'texto');
    expect(strings.emptyLoad, 'Escreva a carga ou troque a unidade.');
  });

  testWidgets('the hint and the empty-field message in English', (tester) async {
    final strings = await stringsOf(tester, const Locale('en'));

    expect(strings.hint, 'text');
    expect(strings.emptyLoad, 'Enter the load or change the unit.');
  });

  testWidgets('the overlong-load message in Portuguese', (tester) async {
    final strings = await stringsOf(tester, const Locale('pt', 'BR'));

    expect(strings.tooLongLoad, 'A carga em texto tem no máximo 60 caracteres.');
  });

  testWidgets('the overlong-load message in English', (tester) async {
    final strings = await stringsOf(tester, const Locale('en'));

    expect(strings.tooLongLoad, 'The text load takes at most 60 characters.');
  });
}
