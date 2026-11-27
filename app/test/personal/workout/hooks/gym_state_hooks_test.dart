/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/personal/workout/hooks/page_arrangement.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';

import '../../../../test_data/routines.dart';
import 'gym_mode_harness.mocks.dart';
import 'recording_hooks.dart';

/// The index of every screen, in order, as in page_arrangement_test.dart
List<int> indexes(List<PageEntry> pages) => [
  for (final page in pages)
    if (page.type == PageType.set) ...page.slotPages.map((s) => s.pageIndex) else page.pageIndex,
];

void main() {
  late MockWorkoutLogRepository logRepo;

  setUp(() {
    TestWidgetsFlutterBinding.ensureInitialized();
    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    logRepo = MockWorkoutLogRepository();
  });

  /// A gym state notifier of a fresh app process, with [hooks] installed
  GymStateNotifier notifierWith(WorkoutHooks hooks) => ProviderContainer.test(
    overrides: [
      workoutLogRepositoryProvider.overrideWithValue(logRepo),
      workoutHooksProvider.overrideWithValue(hooks),
    ],
  ).read(gymStateProvider.notifier);

  /// Opens day 1 of the test routine: two exercises of three sets, with the
  /// overview and rest pages on (the wger defaults)
  Future<int> openDay1(GymStateNotifier notifier) => notifier.open(getTestRoutine(), 1, 1);

  final onePerExercise = RecordingHooks(arrange: onePagePerExercise);

  test('calculatePages passes its pages through arrangePages', () async {
    List<PageEntry>? received;
    final notifier = notifierWith(
      RecordingHooks(
        arrange: (pages) {
          received = pages;
          return onePagePerExercise(pages);
        },
      ),
    );

    await openDay1(notifier);

    expect(received, isNotNull, reason: 'calculatePages hands its pages to the hook');
    expect(indexes(received!), List.generate(17, (i) => i), reason: 'the wger pages');
    expect(indexes(notifier.state.pages), [0, 1, 1, 1, 2, 2, 2, 3, 4]);
  });

  test('totalPages counts distinct indexes', () async {
    final arranged = notifierWith(onePerExercise);
    final plain = notifierWith(RecordingHooks());

    await openDay1(arranged);
    await openDay1(plain);

    expect(arranged.state.totalPages, 5);
    expect(plain.state.totalPages, 17);
  });

  test('marking every log entry of an arranged page makes allLogsDone true', () async {
    final notifier = notifierWith(onePerExercise);
    await openDay1(notifier);
    final [first, second] = notifier.state.pages.where((p) => p.type == PageType.set).toList();

    notifier.markSlotPageAsDone(first.slotPages[0].key, isDone: true);
    notifier.markSlotPageAsDone(first.slotPages[1].key, isDone: true);
    expect(notifier.state.allLogsDone(first), isFalse, reason: 'one set is left');

    notifier.markSlotPageAsDone(first.slotPages[2].key, isDone: true);
    expect(notifier.state.allLogsDone(first), isTrue);
    expect(notifier.state.allLogsDone(second), isFalse);
    expect(notifier.state.currentPage, 0, reason: 'no rest starts, nothing moves');
  });

  test('reopening gym mode returns to the arranged page', () async {
    final notifier = notifierWith(onePerExercise);
    await openDay1(notifier);
    notifier.setCurrentPage(2);
    await pumpEventQueue();

    // The user left gym mode and came back, the app kept running
    expect(await openDay1(notifier), 2);

    // The OS killed the app in between
    final restarted = notifierWith(onePerExercise);
    expect(await openDay1(restarted), 2);
    expect(restarted.state.currentPage, 2);
    expect(
      restarted.state.getPageByIndex()!.key,
      restarted.state.pages[2].key,
      reason: 'page 2 is the second exercise',
    );
  });

  test('workout start and clear reach the hooks', () async {
    final hooks = RecordingHooks();
    final notifier = notifierWith(hooks);
    await openDay1(notifier);

    withClock(Clock.fixed(DateTime(2026, 11, 17, 18, 30)), notifier.startWorkout);
    expect(hooks.calls, ['hook.onWorkoutStarted']);
    expect(hooks.startedStates.single.workoutStart, DateTime(2026, 11, 17, 18, 30));

    notifier.clear();
    expect(hooks.calls, ['hook.onWorkoutStarted', 'hook.onWorkoutCleared']);
  });

  test('a throwing onWorkoutStarted or onWorkoutCleared does not stop the workout', () async {
    final hooks = RecordingHooks(throwing: true);
    final notifier = notifierWith(hooks);
    await openDay1(notifier);

    withClock(Clock.fixed(DateTime(2026, 11, 17, 18, 30)), notifier.startWorkout);
    expect(notifier.state.workoutStart, DateTime(2026, 11, 17, 18, 30));

    notifier.clear();
    expect(notifier.state.isInitialized, isFalse);
    expect(notifier.state.pages, isEmpty);
    expect(hooks.calls, ['hook.onWorkoutStarted', 'hook.onWorkoutCleared']);
  });
}
