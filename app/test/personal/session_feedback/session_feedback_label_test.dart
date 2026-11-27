/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/features/routines/models/session.dart';
import 'package:wger/features/routines/providers/workout_session_repository.dart';
import 'package:wger/features/routines/widgets/forms/session.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';

import 'session_feedback_label_test.mocks.dart';

@GenerateMocks([WorkoutSessionRepository])
void main() {
  late MockWorkoutSessionRepository mockRepository;

  // The oracle is the acceptance table, written by hand: what the owner asked
  // for the field to say, not what the widget happens to show.
  const ptLabel = 'Feedback para o seu Personal de IA';
  const ptHelper = 'A IA lê este texto para montar o seu próximo plano.';
  const enLabel = 'Feedback for your AI Coach';
  const enHelper = 'Your AI Coach reads this to build your next plan.';

  setUp(() {
    mockRepository = MockWorkoutSessionRepository();
  });

  Future<void> pumpSessionForm(WidgetTester tester, {required Locale locale}) async {
    tester.view.physicalSize = const Size(1080, 1920);
    tester.view.devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          workoutSessionRepositoryProvider.overrideWithValue(mockRepository),
        ],
        child: MaterialApp(
          locale: locale,
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          home: Scaffold(body: SessionForm(1)),
        ),
      ),
    );

    await tester.pumpAndSettle();
  }

  /// The decoration the form actually built for the input that shows [label],
  /// read from the rendered InputDecorator.
  InputDecoration feedbackDecoration(WidgetTester tester, String label) => tester
      .widget<InputDecorator>(
        find.ancestor(of: find.text(label), matching: find.byType(InputDecorator)),
      )
      .decoration;

  testWidgets('shows the AI coach feedback label in Portuguese', (tester) async {
    await pumpSessionForm(tester, locale: const Locale('pt'));

    expect(find.widgetWithText(TextFormField, ptLabel), findsOneWidget);
    final decoration = feedbackDecoration(tester, ptLabel);
    expect(decoration.labelText, ptLabel);
    expect(decoration.helperText, ptHelper);
    expect(decoration.helperMaxLines, 2);
    expect(find.text(ptHelper), findsOneWidget);
  });

  testWidgets('shows the AI coach feedback label in English', (tester) async {
    await pumpSessionForm(tester, locale: const Locale('en'));

    expect(find.widgetWithText(TextFormField, enLabel), findsOneWidget);
    final decoration = feedbackDecoration(tester, enLabel);
    expect(decoration.labelText, enLabel);
    expect(decoration.helperText, enHelper);
    expect(decoration.helperMaxLines, 2);
    expect(find.text(enHelper), findsOneWidget);
  });

  testWidgets('the generic notes label is gone from the session form', (tester) async {
    await pumpSessionForm(tester, locale: const Locale('pt'));
    expect(find.text('Notas'), findsNothing);

    await pumpSessionForm(tester, locale: const Locale('en'));
    expect(find.text('Notes'), findsNothing);
  });

  testWidgets('typed feedback is still saved as the session notes', (tester) async {
    when(mockRepository.addLocalDrift(any)).thenAnswer(
      (inv) async => inv.positionalArguments.first as WorkoutSession,
    );
    await pumpSessionForm(tester, locale: const Locale('en'));

    await tester.enterText(find.widgetWithText(TextFormField, enLabel), 'Bench felt heavy today');
    await tester.tap(find.byKey(const ValueKey('save-button')));
    await tester.pumpAndSettle();

    final captured =
        verify(mockRepository.addLocalDrift(captureAny)).captured.single as WorkoutSession;
    expect(captured.notes, 'Bench felt heavy today');
  });
}
