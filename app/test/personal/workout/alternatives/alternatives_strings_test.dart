/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wger/personal/workout/alternatives/alternatives_strings.dart';

/// Builds [AlternativesStrings] for a screen in [locale]
Future<AlternativesStrings> stringsFor(WidgetTester tester, Locale locale) async {
  late AlternativesStrings strings;
  await tester.pumpWidget(
    Localizations(
      locale: locale,
      delegates: const [DefaultWidgetsLocalizations.delegate],
      child: Builder(
        builder: (context) {
          strings = AlternativesStrings.of(context);
          return const SizedBox();
        },
      ),
    ),
  );
  return strings;
}

void main() {
  testWidgets('the texts of the swap are in Portuguese on a Portuguese screen', (tester) async {
    final strings = await stringsFor(tester, const Locale('pt', 'BR'));

    expect(strings.pageTitle, 'Qual exercício você fez?');
    expect(strings.insteadOf('Squats'), 'No lugar de: Squats');
    expect(strings.scopeNote, 'A troca vale só para este treino. O plano não muda.');
    expect(strings.swappedFor('Curls'), 'Trocado por Curls.');
    expect(strings.undo, 'Desfazer');
    expect(strings.alternativeNotFound, 'Exercício alternativo não encontrado neste aparelho.');
    expect(strings.allSetsLogged, 'As séries deste exercício já foram registradas.');
  });

  testWidgets('the texts of the swap are in English on an English screen', (tester) async {
    final strings = await stringsFor(tester, const Locale('en'));

    expect(strings.pageTitle, 'Which exercise did you do?');
    expect(strings.insteadOf('Squats'), 'Instead of: Squats');
    expect(
      strings.scopeNote,
      'The swap only applies to this workout. The plan does not change.',
    );
    expect(strings.swappedFor('Curls'), 'Swapped for Curls.');
    expect(strings.undo, 'Undo');
    expect(
      strings.alternativeNotFound,
      'Alternative exercise not found on this device.',
    );
    expect(strings.allSetsLogged, 'The sets of this exercise are already logged.');
  });

  testWidgets('the question of the search is in Portuguese on a Portuguese screen', (tester) async {
    final strings = await stringsFor(tester, const Locale('pt', 'BR'));

    expect(
      strings.sameWayQuestion('Agachamento taça com halter', 'Agachamento'),
      'Agachamento taça com halter é feito do mesmo jeito que Agachamento?',
    );
    expect(strings.sameWay, 'Sim, do mesmo jeito');
    expect(strings.differentWay, 'Não, é diferente');
  });

  testWidgets('the question of the search is in English on an English screen', (tester) async {
    final strings = await stringsFor(tester, const Locale('en'));

    expect(
      strings.sameWayQuestion('Goblet squat', 'Squats'),
      'Is Goblet squat done the same way as Squats?',
    );
    expect(strings.sameWay, 'Yes, the same way');
    expect(strings.differentWay, 'No, it is different');
  });
}
