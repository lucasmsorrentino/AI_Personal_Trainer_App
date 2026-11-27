/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';
import 'package:wger/personal/workout/rest/rest_plan.dart';

import 'rest_harness.dart';

void main() {
  setUp(() => SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty());

  /// Gym mode open for the day of [routine], with the pages as the exercise
  /// screens arrange them, and [done] sets checked
  (GymModeState, PageEntry, SetRowInfo) checked(
    Routine routine,
    List<String> done,
    String underTest,
  ) {
    final container = ProviderContainer(
      overrides: [
        workoutHooksProvider.overrideWithValue(
          const CompositeWorkoutHooks([ExercisePageHooks()]),
        ),
      ],
    );
    addTearDown(container.dispose);
    final gym = container.read(gymStateProvider.notifier);
    gym.initData(routine, dayId, iteration);
    for (final key in done) {
      gym.markSlotPageAsDone(key, isDone: true);
    }

    final state = container.read(gymStateProvider);
    final entry = int.parse(underTest.split(':').elementAt(1));
    final page = state.pages.firstWhere(
      (p) =>
          p.type == PageType.set && p.slotPages.any((s) => s.setConfigData?.slotEntryId == entry),
    );
    final row = rowsOf(page, state).firstWhere((row) => row.key == underTest);
    return (state, page, row);
  }

  test('a set in the middle rests the plan time', () {
    final (state, page, row) = checked(
      restTestRoutine(),
      [setKey(strengthEntry, 1)],
      setKey(
        strengthEntry,
        2,
      ),
    );

    expect(restAfter(page: page, row: row, state: state), const Duration(seconds: 90));
    expect(transitionAfter(page: page, row: row, state: state), isNull);
  });

  test('the set that completes a strength exercise rests the transition time', () {
    final routine = restTestRoutine(strengthRest: 150);
    final done = [for (var n = 1; n <= 3; n++) setKey(strengthEntry, n)];
    final (state, page, row) = checked(routine, done, setKey(strengthEntry, 3));

    expect(restAfter(page: page, row: row, state: state), const Duration(seconds: 60));
    expect(transitionAfter(page: page, row: row, state: state), const Duration(seconds: 60));
  });

  test('the set that completes a prep exercise keeps the plan rest', () {
    final (state, page, row) = checked(restTestRoutine(), [
      setKey(prepEntry, 1),
      setKey(prepEntry, 2),
    ], setKey(prepEntry, 2));

    expect(restAfter(page: page, row: row, state: state), const Duration(seconds: 150));
    expect(transitionAfter(page: page, row: row, state: state), isNull);
  });

  test('the set that completes a prep exercise with zero rest has no rest', () {
    final routine = restTestRoutine(prepRest: 0);
    final (state, page, row) = checked(routine, [
      setKey(prepEntry, 1),
      setKey(prepEntry, 2),
    ], setKey(prepEntry, 2));

    expect(restAfter(page: page, row: row, state: state), isNull);
  });

  test('the set that completes the last exercise of the day has no rest', () {
    final done = [
      for (final entry in [leftEntry, rightEntry])
        for (var n = 1; n <= 2; n++) setKey(entry, n),
    ];
    final (state, page, row) = checked(restTestRoutine(), done, setKey(rightEntry, 2));

    expect(restAfter(page: page, row: row, state: state), isNull);
    expect(transitionAfter(page: page, row: row, state: state), isNull);
  });

  test('an unknown block never gets the transition', () {
    final (state, page, row) = checked(restTestRoutine(), [
      setKey(unknownEntry, 1),
      setKey(unknownEntry, 2),
    ], setKey(unknownEntry, 2));

    expect(restAfter(page: page, row: row, state: state), const Duration(seconds: 120));
    expect(transitionAfter(page: page, row: row, state: state), isNull);
  });

  test('the first side of an unilateral exercise with zero rest has no rest', () {
    final (state, page, row) = checked(
      restTestRoutine(),
      [setKey(leftEntry, 1)],
      setKey(
        leftEntry,
        1,
      ),
    );

    expect(restAfter(page: page, row: row, state: state), isNull);
  });

  test('the set that completes a unilateral exercise keeps the transition', () {
    // The last set checked is the left one, which rests zero in the plan: only
    // the transition gives it a rest
    final routine = restTestRoutine(withTail: true);
    final done = [
      for (final entry in [leftEntry, rightEntry])
        for (var n = 1; n <= 2; n++) setKey(entry, n),
    ];
    final (state, page, row) = checked(routine, done, setKey(leftEntry, 2));

    expect(restAfter(page: page, row: row, state: state), const Duration(seconds: 60));
    expect(transitionAfter(page: page, row: row, state: state), const Duration(seconds: 60));
  });

  test('the set that completes a prevention exercise keeps the transition', () {
    final routine = restTestRoutine(withTail: true);
    final done = [for (var n = 1; n <= 2; n++) setKey(preventionEntry, n)];
    final (state, page, row) = checked(routine, done, setKey(preventionEntry, 2));

    expect(restAfter(page: page, row: row, state: state), const Duration(seconds: 60));
    expect(transitionAfter(page: page, row: row, state: state), const Duration(seconds: 60));
  });
}
