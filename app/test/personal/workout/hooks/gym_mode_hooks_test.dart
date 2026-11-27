/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/widgets/forms/session.dart';
import 'package:wger/features/routines/widgets/gym_mode/exercise_overview.dart';
import 'package:wger/features/routines/widgets/gym_mode/log_page.dart';
import 'package:wger/features/routines/widgets/gym_mode/session_page.dart';
import 'package:wger/features/routines/widgets/gym_mode/start_page.dart';
import 'package:wger/features/routines/widgets/gym_mode/summary.dart';
import 'package:wger/personal/workout/hooks/page_arrangement.dart';

import 'gym_mode_harness.dart';
import 'recording_hooks.dart';

void main() {
  GymModeHarness.setUpAll();
  late GymModeHarness harness;

  setUp(() => harness = GymModeHarness());

  int childCount(WidgetTester tester) =>
      harness.pageView(tester).childrenDelegate.estimatedChildCount!;

  /// The vertical position of the top of the first widget [finder] finds
  double top(WidgetTester tester, Finder finder) => tester.getTopLeft(finder.first).dy;

  testWidgets('the page view shows one child for a page the hook draws', (tester) async {
    final hooks = RecordingHooks(
      arrange: onePagePerExercise,
      drawExercise: (_) => const Text('HOOK-EXERCISE'),
    );
    await harness.open(tester, hooks);

    expect(childCount(tester), 5);

    await harness.jumpTo(tester, 1);
    expect(find.text('HOOK-EXERCISE'), findsOneWidget);
    expect(find.byType(LogPage), findsNothing);

    await harness.jumpTo(tester, 2);
    expect(find.text('HOOK-EXERCISE'), findsOneWidget);

    await harness.jumpTo(tester, 3);
    expect(find.byType(SessionPage), findsOneWidget);
  });

  testWidgets('a page the hook does not draw keeps the upstream screens', (tester) async {
    // The first exercise keeps one set, which the hook draws; the second keeps
    // its three sets, which it leaves to wger: one child per set
    // (both exercises of day 1 come from slot entry 1: sets log:1:1 to log:1:6)
    final hooks = RecordingHooks(
      arrange: (pages) => keepSlotPages(
        pages,
        (s) => s.type == SlotPageType.log && !{'log:1:2', 'log:1:3'}.contains(s.key),
      ),
      drawExercise: (page) => page.slotPages.length == 1 ? const Text('HOOK-EXERCISE') : null,
    );
    await harness.open(tester, hooks);

    expect(childCount(tester), 7, reason: 'start, exercise 1, three sets, session, summary');

    await harness.jumpTo(tester, 1);
    expect(find.text('HOOK-EXERCISE'), findsOneWidget);

    for (final index in [2, 3, 4]) {
      await harness.jumpTo(tester, index);
      expect(find.byType(LogPage), findsOneWidget, reason: 'page $index');
      expect(find.text('HOOK-EXERCISE'), findsNothing, reason: 'page $index');
    }

    await harness.jumpTo(tester, 5);
    expect(find.byType(SessionPage), findsOneWidget);
  });

  testWidgets('without a hook the wger screens stay as they are', (tester) async {
    await harness.open(tester, RecordingHooks());

    expect(childCount(tester), 17);
    await harness.jumpTo(tester, 1);
    expect(find.byType(ExerciseOverview), findsOneWidget);
    await harness.jumpTo(tester, 2);
    expect(find.byType(LogPage), findsOneWidget);
  });

  testWidgets('start page shows the sections above the list', (tester) async {
    await harness.open(
      tester,
      RecordingHooks(startSections: const [Text('HOOK-START-1'), Text('HOOK-START-2')]),
    );

    final exercises = find.descendant(
      of: find.byType(StartPage),
      matching: find.byType(ListTile),
    );
    expect(find.text('HOOK-START-1'), findsOneWidget);
    expect(find.text('HOOK-START-2'), findsOneWidget);
    expect(
      top(tester, find.text('HOOK-START-1')),
      lessThan(top(tester, find.text('HOOK-START-2'))),
    );
    expect(top(tester, find.text('HOOK-START-2')), lessThan(top(tester, exercises)));
  });

  testWidgets('session page shows the sections and calls onSessionSaved once after saving', (
    tester,
  ) async {
    final hooks = RecordingHooks(sessionSections: const [Text('HOOK-SESSION')]);
    await harness.open(tester, hooks);
    await harness.jumpTo(tester, 15);

    expect(find.text('HOOK-SESSION'), findsOneWidget);
    expect(top(tester, find.text('HOOK-SESSION')), lessThan(top(tester, find.byType(SessionForm))));
    expect(hooks.calls, isEmpty);

    await tester.tap(find.byKey(const ValueKey('save-button')));
    await tester.pumpAndSettle();

    expect(hooks.calls.where((c) => c == 'hook.onSessionSaved'), hasLength(1));
    expect(find.byType(WorkoutSummary), findsOneWidget);
  });

  testWidgets('a throwing onSessionSaved still moves on', (tester) async {
    final hooks = RecordingHooks(throwing: true);
    await harness.open(tester, hooks);
    await harness.jumpTo(tester, 15);

    await tester.tap(find.byKey(const ValueKey('save-button')));
    await tester.pumpAndSettle();

    expect(hooks.calls, contains('hook.onSessionSaved'));
    expect(find.byType(WorkoutSummary), findsOneWidget);
  });
}
