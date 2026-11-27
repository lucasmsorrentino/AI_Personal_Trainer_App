/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wger/personal/workout/intro/intro_strings.dart';

/// Builds [IntroStrings] for a screen in [locale]
Future<IntroStrings> stringsFor(WidgetTester tester, Locale locale) async {
  late IntroStrings strings;
  await tester.pumpWidget(
    Localizations(
      locale: locale,
      delegates: const [DefaultWidgetsLocalizations.delegate],
      child: Builder(
        builder: (context) {
          strings = IntroStrings.of(context);
          return const SizedBox();
        },
      ),
    ),
  );
  return strings;
}

void main() {
  testWidgets('the texts after a swap are in Portuguese on a Portuguese screen', (tester) async {
    final strings = await stringsFor(tester, const Locale('pt', 'BR'));

    expect(
      strings.noPlanTarget('Agachamento taça com halter'),
      'O plano não tem alvo para Agachamento taça com halter. Faça do jeito dele e, em cada '
      'série, escreva o que você fez antes de marcar.',
    );
    expect(strings.fromPlanFor('Agachamento'), 'Do plano, para Agachamento');
  });

  testWidgets('the texts after a swap are in English on an English screen', (tester) async {
    final strings = await stringsFor(tester, const Locale('en'));

    expect(
      strings.noPlanTarget('Goblet squat'),
      'The plan has no target for Goblet squat. Do it its own way and, in each set, write what '
      'you did before you check it.',
    );
    expect(strings.fromPlanFor('Squats'), 'From the plan, for Squats');
  });
}
