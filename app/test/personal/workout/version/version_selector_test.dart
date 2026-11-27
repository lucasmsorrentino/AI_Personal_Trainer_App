/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/version/version_hooks.dart';

import '../hooks/gym_mode_harness.dart';
import 'version_harness.dart';

void main() {
  GymModeHarness.setUpAll();
  late VersionHarness harness;

  setUp(() => harness = VersionHarness());

  /// The page keys of the workout the container has open
  Iterable<String> slotKeys(ProviderContainer container) =>
      container.read(gymStateProvider).pages.expand((p) => p.slotPages).map((s) => s.key);

  testWidgets('the selector shows the three options with their exercise counts', (tester) async {
    await harness.openDay(tester);

    expect(find.text('Curta · 2 exercícios'), findsOneWidget);
    expect(find.text('Média · 3 exercícios'), findsOneWidget);
    expect(find.text('Completa · 4 exercícios'), findsOneWidget);

    // a completa vem escolhida
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('version-choice-full')),
        matching: find.byIcon(Icons.check),
      ),
      findsOneWidget,
    );
  });

  testWidgets('an exercise in two entries is counted once per version', (tester) async {
    // entries 11 [curta] and 21 [média] hold the same exercise; 31 is
    // [completa] and 41 has no marker, so every version shows it
    harness.routine = versionTestRoutine(exerciseIndexes: const {21: 0});
    await harness.openDay(tester);

    expect(find.text('Curta · 2 exercícios'), findsOneWidget);
    expect(find.text('Média · 2 exercícios'), findsOneWidget);
    expect(find.text('Completa · 3 exercícios'), findsOneWidget);
  });

  testWidgets('choosing short leaves only the short exercises in the pages', (tester) async {
    final container = await harness.openDay(tester);

    await tester.tap(find.text('Curta · 2 exercícios'));
    await tester.pumpAndSettle();

    expect(container.read(selectedVersionProvider), PlanVersion.short);
    expect(slotKeys(container), [
      'overview:11:1',
      'log:11:1',
      'timer:11:1',
      'overview:41:1',
      'log:41:1',
      'timer:41:1',
    ]);
    expect(container.read(gymStateProvider).totalPages, 9);
  });

  testWidgets('a logged set survives a version change', (tester) async {
    final container = await harness.openDay(tester);
    container.read(gymStateProvider.notifier).markSlotPageAsDone('log:11:1', isDone: true);
    await tester.pumpAndSettle();

    await tester.tap(find.text('Curta · 2 exercícios'));
    await tester.pumpAndSettle();

    expect(container.read(gymStateProvider).progressOf('log:11:1').done, isTrue);
    expect(container.read(gymStateProvider).getSlotPageByKey('log:11:1'), isNotNull);
  });

  testWidgets('the selector is hidden when the day has a single version', (tester) async {
    harness.routine = versionTestRoutine(
      comments: const {11: '[média]', 21: '[média]', 31: '[média]', 41: '[média]'},
    );
    await harness.openDay(tester);

    // a tela inicial renderiza, só sem as opções de versão
    expect(find.byType(FilledButton), findsOneWidget);
    expect(find.text('Curta · 1 exercício'), findsNothing);
    expect(find.text('Média · 4 exercícios'), findsNothing);
    expect(find.text('Completa · 4 exercícios'), findsNothing);
  });

  testWidgets('the selector is hidden when no entry has a known version', (tester) async {
    harness.routine = versionTestRoutine(
      comments: const {11: '', 21: 'sem marcador', 31: '', 41: ''},
    );
    await harness.openDay(tester);

    // a tela inicial renderiza, só sem as opções de versão
    expect(find.byType(FilledButton), findsOneWidget);
    expect(find.text('Curta · 4 exercícios'), findsNothing);
    expect(find.text('Completa · 4 exercícios'), findsNothing);
  });

  testWidgets('the choice is restored for the same routine, day and date', (tester) async {
    await withClock(Clock.fixed(DateTime(2026, 11, 18, 7)), () async {
      final first = await harness.openDay(tester);
      await tester.tap(find.text('Curta · 2 exercícios'));
      await tester.pumpAndSettle();
      expect(first.read(selectedVersionProvider), PlanVersion.short);

      // o app fechou e reabriu, no mesmo dia
      await tester.pumpWidget(const SizedBox.shrink());
      final second = await harness.openDay(tester);

      expect(second.read(selectedVersionProvider), PlanVersion.short);
      expect(slotKeys(second), isNot(contains('log:21:1')));
      expect(
        find.descendant(
          of: find.byKey(const ValueKey('version-choice-short')),
          matching: find.byIcon(Icons.check),
        ),
        findsOneWidget,
      );
    });
  });

  testWidgets('the choice is not restored on another date', (tester) async {
    await withClock(Clock.fixed(DateTime(2026, 11, 18, 7)), () async {
      await harness.openDay(tester);
      await tester.tap(find.text('Curta · 2 exercícios'));
      await tester.pumpAndSettle();
      await tester.pumpWidget(const SizedBox.shrink());
    });

    await withClock(Clock.fixed(DateTime(2026, 11, 19, 7)), () async {
      final second = await harness.openDay(tester);

      expect(second.read(selectedVersionProvider), PlanVersion.full);
      expect(slotKeys(second), contains('log:21:1'));
    });
  });

  testWidgets('clearing the workout resets the choice to full', (tester) async {
    final container = await harness.openDay(tester);
    await tester.tap(find.text('Curta · 2 exercícios'));
    await tester.pumpAndSettle();
    expect(container.read(selectedVersionProvider), PlanVersion.short);

    container.read(gymStateProvider.notifier).clear();
    await tester.pumpAndSettle();

    expect(container.read(selectedVersionProvider), PlanVersion.full);

    // reabrir no mesmo dia não traz a escolha antiga de volta
    await tester.pumpWidget(const SizedBox.shrink());
    final second = await harness.openDay(tester);
    expect(second.read(selectedVersionProvider), PlanVersion.full);
    expect(slotKeys(second), contains('log:31:1'));
  });

  testWidgets('the choice returns to full when another day starts', (tester) async {
    await withClock(Clock.fixed(DateTime(2026, 11, 18, 7)), () async {
      final container = await harness.openDay(tester);
      await tester.tap(find.text('Curta · 2 exercícios'));
      await tester.pumpAndSettle();

      // o mesmo app, outro dia da rotina
      await harness.openDay(tester, dayId: 2, container: container);

      expect(container.read(selectedVersionProvider), PlanVersion.full);
      expect(slotKeys(container), ['overview:51:1', 'log:51:1', 'timer:51:1']);
    });
  });
}
