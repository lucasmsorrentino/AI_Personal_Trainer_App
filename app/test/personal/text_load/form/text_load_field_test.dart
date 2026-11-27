/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/text_load/form/text_load_field.dart';

void main() {
  const elastic = 'elástico verde';

  /// The field alone, reporting what is typed to [changes]
  Future<void> show(WidgetTester tester, String? value, List<String?> changes) async {
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('pt', 'BR'),
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: TextLoadField(
            value: value,
            onChanged: changes.add,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    addTearDown(() => tester.pumpWidget(const SizedBox()));
  }

  String typedText(WidgetTester tester) =>
      tester.widget<EditableText>(find.byType(EditableText)).controller.text;

  testWidgets('shows the hint of the text load', (tester) async {
    await show(tester, null, []);

    expect(find.text('texto'), findsOneWidget);
  });

  testWidgets('what is typed goes out, and emptying the field goes out as null', (tester) async {
    final changes = <String?>[];
    await show(tester, null, changes);

    await tester.enterText(find.byType(EditableText), elastic);
    await tester.pumpAndSettle();
    expect(changes, [elastic]);

    await tester.enterText(find.byType(EditableText), '');
    await tester.pumpAndSettle();
    expect(changes, [elastic, null]);
  });

  testWidgets('a value that changes from outside takes over the field', (tester) async {
    await show(tester, null, []);

    // The load of a checked set of the same entry arrives (the carry)
    await show(tester, elastic, []);
    await tester.pumpAndSettle();

    expect(typedText(tester), elastic);

    // And the text goes away the same way (the unit went back to a numeric one)
    await show(tester, null, []);
    await tester.pumpAndSettle();

    expect(typedText(tester), '');
  });

  testWidgets('a text longer than sixty characters cannot be typed', (tester) async {
    await show(tester, null, []);

    await tester.enterText(find.byType(EditableText), 'a' * (Log.maxWeightTextChars + 1));
    await tester.pumpAndSettle();

    expect(typedText(tester), 'a' * Log.maxWeightTextChars);
  });
}
