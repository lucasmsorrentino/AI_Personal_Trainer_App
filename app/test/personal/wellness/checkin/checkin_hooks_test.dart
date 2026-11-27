/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:clock/clock.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/personal/wellness/checkin/checkin_hooks.dart';

import '../../workout/hooks/gym_mode_harness.dart';
import 'checkin_harness.dart';

final _now = DateTime(2026, 11, 18, 7, 30);

void main() {
  GymModeHarness.setUpAll();
  late CheckInHarness harness;
  late CheckInHooks hooks;

  setUp(() {
    harness = CheckInHarness();
    hooks = CheckInHooks();
  });

  Future<void> open(WidgetTester tester) async {
    harness.tallScreen(tester);
    await harness.open(tester, hooks);
  }

  final title = find.text('Check-in (opcional)');
  final save = find.widgetWithText(FilledButton, 'Salvar check-in');
  final startButton = find.widgetWithText(FilledButton, 'Iniciar');

  Future<void> openCard(WidgetTester tester) async {
    await tester.tap(title);
    await tester.pumpAndSettle();
  }

  Future<void> tapKey(WidgetTester tester, String key) async {
    await tester.tap(find.byKey(ValueKey(key)));
    await tester.pumpAndSettle();
  }

  bool isSelected(WidgetTester tester, String key) =>
      tester.widget<ChoiceChip>(find.byKey(ValueKey(key))).selected;

  bool isSaveEnabled(WidgetTester tester) => tester.widget<FilledButton>(save).onPressed != null;

  Future<void> saveNow(WidgetTester tester) async {
    await withClock(Clock.fixed(_now), () => tester.tap(save));
    await tester.pumpAndSettle();
  }

  /// The page the pager shows
  double? page(WidgetTester tester) => harness.pageView(tester).controller!.page;

  testWidgets('the card starts closed and opens on tap', (tester) async {
    await open(tester);

    expect(title, findsOneWidget);
    expect(find.text('Sono'), findsNothing);
    expect(save, findsNothing);

    await openCard(tester);

    expect(find.text('Sono'), findsOneWidget);
    expect(find.text('Energia'), findsOneWidget);
    for (var n = 1; n <= 5; n++) {
      expect(find.byKey(ValueKey('checkin-sleep-$n')), findsOneWidget);
      expect(find.byKey(ValueKey('checkin-energy-$n')), findsOneWidget);
    }
    expect(find.text('péssimo'), findsOneWidget);
    expect(find.text('ótimo'), findsOneWidget);
    expect(find.text('sem energia'), findsOneWidget);
    expect(find.text('cheio de energia'), findsOneWidget);
    expect(find.text('Sem dor'), findsOneWidget);
    expect(find.text('Com dor'), findsOneWidget);
    expect(save, findsOneWidget);
  });

  testWidgets('save is disabled until something is answered', (tester) async {
    await open(tester);
    await openCard(tester);

    expect(isSaveEnabled(tester), isFalse);

    await tapKey(tester, 'checkin-sleep-4');
    expect(isSaveEnabled(tester), isTrue);

    // taking the answer back leaves nothing answered again
    await tapKey(tester, 'checkin-sleep-4');
    expect(isSaveEnabled(tester), isFalse);

    await tester.tap(find.text('Sem dor'));
    await tester.pumpAndSettle();
    expect(isSaveEnabled(tester), isTrue);
  });

  testWidgets('saving sends the answers with the routine, the day and now', (tester) async {
    await open(tester);
    await openCard(tester);

    await tapKey(tester, 'checkin-sleep-4');
    await tapKey(tester, 'checkin-energy-3');
    await tester.tap(find.text('Sem dor'));
    await tester.pumpAndSettle();
    await saveNow(tester);

    expect(harness.wellness.saved, hasLength(1));
    final call = harness.wellness.saved.single;
    expect(call.checkIn.sleep, 4);
    expect(call.checkIn.energy, 3);
    expect(call.checkIn.pains, isEmpty);
    expect(call.checkIn.pains, isNotNull);
    expect(call.at, _now);
    expect(call.routineId, harness.testRoutine.id);
    expect(call.dayId, 1);
  });

  testWidgets('only sleep answered sends only sleep', (tester) async {
    await open(tester);
    await openCard(tester);

    await tapKey(tester, 'checkin-sleep-2');
    await saveNow(tester);

    final call = harness.wellness.saved.single;
    expect(call.checkIn.sleep, 2);
    expect(call.checkIn.energy, isNull);
    expect(call.checkIn.pains, isNull);
  });

  testWidgets('saving offline records through the repository', (tester) async {
    // the routine loads while online; the connection drops before the answers
    await open(tester);
    harness.networkStatus.goOffline();
    await tester.pumpAndSettle();

    await openCard(tester);
    await tapKey(tester, 'checkin-sleep-4');
    await tapKey(tester, 'checkin-energy-3');
    await saveNow(tester);

    final call = harness.wellness.saved.single;
    expect(call.checkIn.sleep, 4);
    expect(call.checkIn.energy, 3);
    expect(call.at, _now);
    expect(call.routineId, harness.testRoutine.id);
    expect(call.dayId, 1);
    expect(find.text('Check-in salvo: sono 4, energia 3'), findsOneWidget);
  });

  testWidgets('after saving the card shows the summary and reopens with the saved values', (
    tester,
  ) async {
    await open(tester);
    await openCard(tester);
    await tapKey(tester, 'checkin-sleep-4');
    await tapKey(tester, 'checkin-energy-3');
    await tester.tap(find.text('Sem dor'));
    await tester.pumpAndSettle();
    await saveNow(tester);

    // closed again, with the summary under the title
    expect(find.text('Sono'), findsNothing);
    expect(find.text('Check-in salvo: sono 4, energia 3, sem dor'), findsOneWidget);

    await openCard(tester);
    expect(isSelected(tester, 'checkin-sleep-4'), isTrue);
    expect(isSelected(tester, 'checkin-sleep-3'), isFalse);
    expect(isSelected(tester, 'checkin-energy-3'), isTrue);
    expect(
      tester.widget<SegmentedButton<bool>>(find.byType(SegmentedButton<bool>)).selected,
      {false},
    );

    // saving again replaces: the call carries all the values shown
    await tapKey(tester, 'checkin-sleep-5');
    await saveNow(tester);

    expect(harness.wellness.saved, hasLength(2));
    final second = harness.wellness.saved.last;
    expect(second.checkIn.sleep, 5);
    expect(second.checkIn.energy, 3);
    expect(second.checkIn.pains, isEmpty);
    expect(find.text('Check-in salvo: sono 5, energia 3, sem dor'), findsOneWidget);
  });

  testWidgets('reopening after a slow save shows what was actually saved', (tester) async {
    await open(tester);
    await openCard(tester);
    await tapKey(tester, 'checkin-sleep-4');

    // the answer changes while the save is still writing
    final hold = Completer<void>();
    harness.wellness.holdNextSave = hold;
    await withClock(Clock.fixed(_now), () => tester.tap(save));
    await tester.pump();
    await tapKey(tester, 'checkin-sleep-5');

    hold.complete();
    await tester.pumpAndSettle();

    // the repository got 4 and the summary says 4...
    final call = harness.wellness.saved.single;
    expect(call.checkIn.sleep, 4);
    expect(find.text('Check-in salvo: sono 4'), findsOneWidget);

    // ...and reopening shows 4 selected, not the mid-flight 5
    await openCard(tester);
    expect(isSelected(tester, 'checkin-sleep-4'), isTrue);
    expect(isSelected(tester, 'checkin-sleep-5'), isFalse);
  });

  group('start never waits for the check-in', () {
    testWidgets('start works with the card closed', (tester) async {
      await open(tester);

      await tester.tap(startButton);
      await tester.pumpAndSettle();

      expect(page(tester), 1);
    });

    testWidgets('start works with the card open', (tester) async {
      await open(tester);
      await openCard(tester);

      await tester.tap(startButton);
      await tester.pumpAndSettle();

      expect(page(tester), 1);
      expect(harness.wellness.saved, isEmpty);
    });

    testWidgets('start works with the card half filled', (tester) async {
      await open(tester);
      await openCard(tester);
      await tapKey(tester, 'checkin-sleep-3');
      await tester.tap(find.text('Com dor'));
      await tester.pumpAndSettle();

      await tester.tap(startButton);
      await tester.pumpAndSettle();

      expect(page(tester), 1);
      expect(harness.wellness.saved, isEmpty);
    });
  });

  testWidgets('a failing save shows the message and start still works', (tester) async {
    harness.wellness.failWith = StateError('disk full');
    await open(tester);
    await openCard(tester);
    await tapKey(tester, 'checkin-sleep-4');

    await saveNow(tester);

    expect(find.text('Não foi possível salvar o check-in.'), findsOneWidget);
    // still open, with what was answered, and nothing claims it was saved
    expect(isSelected(tester, 'checkin-sleep-4'), isTrue);
    expect(find.textContaining('Check-in salvo'), findsNothing);

    await tester.tap(startButton);
    await tester.pumpAndSettle();
    expect(page(tester), 1);
  });

  testWidgets('the card resets when the workout is cleared', (tester) async {
    await open(tester);
    await openCard(tester);
    await tapKey(tester, 'checkin-sleep-4');
    await saveNow(tester);
    expect(find.textContaining('Check-in salvo'), findsOneWidget);

    hooks.onWorkoutCleared();
    await tester.pumpAndSettle();

    expect(title, findsOneWidget);
    expect(find.textContaining('Check-in salvo'), findsNothing);
    await openCard(tester);
    expect(isSelected(tester, 'checkin-sleep-4'), isFalse);
    expect(find.text('Não respondido'), findsOneWidget);
    expect(isSaveEnabled(tester), isFalse);
  });

  testWidgets('a clear while a save is in flight still resets the card', (tester) async {
    await open(tester);
    await openCard(tester);
    await tapKey(tester, 'checkin-sleep-4');

    // the save stays in flight while the workout ends and is cleared
    final hold = Completer<void>();
    harness.wellness.holdNextSave = hold;
    await withClock(Clock.fixed(_now), () => tester.tap(save));
    await tester.pump();

    hooks.onWorkoutCleared();
    await tester.pumpAndSettle();
    hold.complete();
    await tester.pumpAndSettle();

    // the finished save cannot repopulate the card of the next cycle
    expect(find.textContaining('Check-in salvo'), findsNothing);
    await openCard(tester);
    expect(isSelected(tester, 'checkin-sleep-4'), isFalse);
    expect(find.text('Não respondido'), findsOneWidget);
    expect(isSaveEnabled(tester), isFalse);

    // and the next cycle can answer and save again
    await tapKey(tester, 'checkin-sleep-2');
    await saveNow(tester);
    expect(harness.wellness.saved.last.checkIn.sleep, 2);
    expect(find.text('Check-in salvo: sono 2'), findsOneWidget);
    expect(find.text('Check-in salvo: sono 4'), findsNothing);
  });

  group('a save still writing when the start page goes away', () {
    /// Answers sleep 4 and taps save with the repository held, then leaves the
    /// start page so the card is no longer on screen
    Future<Completer<void>> saveAndLeave(WidgetTester tester) async {
      await open(tester);
      await openCard(tester);
      await tapKey(tester, 'checkin-sleep-4');

      final hold = Completer<void>();
      harness.wellness.holdNextSave = hold;
      await withClock(Clock.fixed(_now), () => tester.tap(save));
      await tester.pump();

      await harness.jumpTo(tester, 2);
      expect(title, findsNothing);
      return hold;
    }

    /// Back on the start page, the card is closed, empty and can't be saved
    Future<void> expectFreshCard(WidgetTester tester) async {
      await harness.jumpTo(tester, 0);
      expect(title, findsOneWidget);
      expect(find.textContaining('Check-in salvo'), findsNothing);
      await openCard(tester);
      expect(isSelected(tester, 'checkin-sleep-4'), isFalse);
      expect(find.text('Não respondido'), findsOneWidget);
      expect(isSaveEnabled(tester), isFalse);
    }

    testWidgets('a clear after leaving the start page still resets the card', (tester) async {
      final hold = await saveAndLeave(tester);

      hooks.onWorkoutCleared();
      await tester.pumpAndSettle();
      hold.complete();
      await tester.pumpAndSettle();

      await expectFreshCard(tester);

      // and the next cycle can answer and save again
      await tapKey(tester, 'checkin-sleep-2');
      await saveNow(tester);
      expect(harness.wellness.saved.last.checkIn.sleep, 2);
      expect(find.text('Check-in salvo: sono 2'), findsOneWidget);
    });

    testWidgets('a save that fails after leaving the start page lets the workout go on', (
      tester,
    ) async {
      final hold = await saveAndLeave(tester);

      hold.completeError(StateError('disk full'));
      await tester.pumpAndSettle();
      // the disk is back: the next save is not held
      harness.wellness.holdNextSave = null;

      expect(tester.takeException(), isNull);
      await harness.jumpTo(tester, 1);
      expect(page(tester), 1);

      // nothing claims it was saved, and saving again works
      await harness.jumpTo(tester, 0);
      expect(find.textContaining('Check-in salvo'), findsNothing);
      await openCard(tester);
      await tapKey(tester, 'checkin-sleep-3');
      await saveNow(tester);
      expect(harness.wellness.saved.last.checkIn.sleep, 3);
      expect(find.text('Check-in salvo: sono 3'), findsOneWidget);
    });

    testWidgets('a save that fails after a clear lets the next cycle start fresh', (
      tester,
    ) async {
      final hold = await saveAndLeave(tester);

      hooks.onWorkoutCleared();
      await tester.pumpAndSettle();
      hold.completeError(StateError('disk full'));
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
      await expectFreshCard(tester);
      expect(find.text('Não foi possível salvar o check-in.'), findsNothing);
    });
  });

  testWidgets('shows english texts in an english locale', (tester) async {
    harness = CheckInHarness(locale: const Locale('en'));
    await open(tester);
    expect(find.text('Check-in (optional)'), findsOneWidget);

    await tester.tap(find.text('Check-in (optional)'));
    await tester.pumpAndSettle();
    expect(find.text('Sleep'), findsOneWidget);
    expect(find.text('Energy'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Save check-in'), findsOneWidget);
    expect(find.text('Check-in (opcional)'), findsNothing);
  });
}
