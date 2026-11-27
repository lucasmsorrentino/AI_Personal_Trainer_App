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
import 'package:wger/personal/workout/version/version_strings.dart';

void main() {
  Future<VersionStrings> stringsOf(WidgetTester tester, Locale locale) async {
    VersionStrings? captured;
    await tester.pumpWidget(
      MaterialApp(
        locale: locale,
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Builder(
          builder: (context) {
            captured = VersionStrings.of(context);
            return const SizedBox();
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    return captured!;
  }

  testWidgets('portuguese shows the title, the options and the plural', (tester) async {
    final strings = await stringsOf(tester, const Locale('pt'));

    expect(strings.title, 'Versão do treino');
    expect(strings.short(5), 'Curta · 5 exercícios');
    expect(strings.medium(3), 'Média · 3 exercícios');
    expect(strings.full(1), 'Completa · 1 exercício');
  });

  testWidgets('english shows the title, the options and the plural', (tester) async {
    final strings = await stringsOf(tester, const Locale('en'));

    expect(strings.title, 'Workout version');
    expect(strings.short(5), 'Short · 5 exercises');
    expect(strings.medium(3), 'Medium · 3 exercises');
    expect(strings.full(1), 'Full · 1 exercise');
  });
}
