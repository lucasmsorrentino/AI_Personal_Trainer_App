/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';

import 'recording_hooks.dart';

/// A hook that overrides nothing
class PlainHooks extends WorkoutHooks {
  const PlainHooks();
}

PageEntry marker(String key) => PageEntry(type: PageType.session, pageIndex: 0, key: key);

/// Pumps a widget only to get hold of a [BuildContext] and a [WidgetRef]
Future<(BuildContext, WidgetRef)> contextAndRef(WidgetTester tester) async {
  late BuildContext context;
  late WidgetRef ref;
  await tester.pumpWidget(
    ProviderScope(
      child: Consumer(
        builder: (c, r, _) {
          context = c;
          ref = r;
          return const SizedBox();
        },
      ),
    ),
  );
  return (context, ref);
}

List<String?> texts(List<Widget> widgets) => [for (final w in widgets) (w as Text).data];

void main() {
  final controller = PageController();
  final page = PageEntry(type: PageType.start, pageIndex: 0, key: 'start');

  testWidgets('a hook that overrides nothing keeps the wger gym mode', (tester) async {
    final (context, ref) = await contextAndRef(tester);
    const hooks = PlainHooks();
    final pages = [page];

    expect(hooks.arrangePages(pages), same(pages));
    expect(hooks.exercisePage(context, controller, page), isNull);
    expect(hooks.replacesWorkoutNotification, isFalse);
    expect(hooks.startPageSections(context), isEmpty);
    expect(hooks.sessionPageSections(context), isEmpty);
    await hooks.onSessionSaved(ref);
    hooks.onWorkoutStarted(GymModeState());
    hooks.onWorkoutCleared();
  });

  testWidgets('composite: arrange chains, first page wins, lists concatenate, callbacks all run', (
    tester,
  ) async {
    final (context, ref) = await contextAndRef(tester);
    final calls = <String>[];
    final composite = CompositeWorkoutHooks([
      RecordingHooks(
        name: 'A',
        calls: calls,
        arrange: (pages) => [...pages, marker('A')],
        startSections: const [Text('A-START')],
        sessionSections: const [Text('A-SESSION')],
      ),
      RecordingHooks(
        name: 'B',
        calls: calls,
        arrange: (pages) => [...pages, marker('B')],
        drawExercise: (_) => const Text('B-PAGE'),
        replacesNotification: true,
        startSections: const [Text('B-START-1'), Text('B-START-2')],
      ),
      RecordingHooks(name: 'C', calls: calls, drawExercise: (_) => const Text('C-PAGE')),
    ]);

    expect(composite.arrangePages([page]).map((p) => p.key), ['start', 'A', 'B']);
    expect((composite.exercisePage(context, controller, page) as Text?)?.data, 'B-PAGE');
    expect(composite.replacesWorkoutNotification, isTrue);
    expect(texts(composite.startPageSections(context)), ['A-START', 'B-START-1', 'B-START-2']);
    expect(texts(composite.sessionPageSections(context)), ['A-SESSION']);

    final state = GymModeState();
    await composite.onSessionSaved(ref);
    composite.onWorkoutStarted(state);
    composite.onWorkoutCleared();
    expect(calls, [
      'A.onSessionSaved',
      'B.onSessionSaved',
      'C.onSessionSaved',
      'A.onWorkoutStarted',
      'B.onWorkoutStarted',
      'C.onWorkoutStarted',
      'A.onWorkoutCleared',
      'B.onWorkoutCleared',
      'C.onWorkoutCleared',
    ]);
  });

  testWidgets('composite: no hook draws a page or replaces the notification', (tester) async {
    final (context, _) = await contextAndRef(tester);
    final composite = CompositeWorkoutHooks([RecordingHooks(name: 'A'), RecordingHooks(name: 'B')]);

    expect(composite.exercisePage(context, controller, page), isNull);
    expect(composite.replacesWorkoutNotification, isFalse);
  });

  testWidgets('composite: a throwing hook does not keep the others from running', (tester) async {
    final (_, ref) = await contextAndRef(tester);
    final calls = <String>[];
    final composite = CompositeWorkoutHooks([
      RecordingHooks(name: 'A', calls: calls, throwing: true),
      RecordingHooks(name: 'B', calls: calls),
    ]);

    await composite.onSessionSaved(ref);
    composite.onWorkoutStarted(GymModeState());
    composite.onWorkoutCleared();

    expect(calls, [
      'A.onSessionSaved',
      'B.onSessionSaved',
      'A.onWorkoutStarted',
      'B.onWorkoutStarted',
      'A.onWorkoutCleared',
      'B.onWorkoutCleared',
    ]);
  });

  group('workoutHooksProvider', () {
    tearDown(() => debugInstalledWorkoutHooks = const []);

    test('the debug override replaces the installed list', () {
      final hook = RecordingHooks(arrange: (pages) => [...pages, marker('HOOK-ARRANGED')]);
      debugInstalledWorkoutHooks = [hook];
      final overridden = ProviderContainer.test().read(workoutHooksProvider);

      expect((overridden as CompositeWorkoutHooks).hooks, [same(hook)]);
      expect(overridden.arrangePages([page]).map((p) => p.key), ['start', 'HOOK-ARRANGED']);

      debugInstalledWorkoutHooks = null;
      final installed = ProviderContainer.test().read(workoutHooksProvider);

      // The list the app installs, in order, is checked in installed_hooks_test.dart
      expect((installed as CompositeWorkoutHooks).hooks, isNotEmpty);
    });
  });
}
