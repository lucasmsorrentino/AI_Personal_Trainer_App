/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:clock/clock.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_end.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_run.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';

/// The execution timers that are running (RF-05), by the key of the set (the
/// key of its log slot page). The start and the shape of each run live here,
/// not in the row: the row is gone when the user leaves the screen and what
/// is left is read back from the clock when it returns.
///
/// The end of a run belongs to the workout too: when the whole count ends,
/// wherever the user is, the run is removed, a short vibration says it (app
/// in view) and the set is stored with the values of its row, its rest
/// counted from that end ([storeTimedSet]).
///
/// A new workout (a new start of the gym state) starts without runs.
final exerciseTimerProvider = NotifierProvider<ExerciseTimerRuns, Map<String, TimerRun>>(
  ExerciseTimerRuns.new,
);

class ExerciseTimerRuns extends Notifier<Map<String, TimerRun>> {
  /// Wakes the workout at the end of each run, by the key of the set
  final _ends = <String, Timer>{};

  @override
  Map<String, TimerRun> build() {
    ref.watch(gymStateProvider.select((state) => state.workoutStart));
    ref.onDispose(() {
      for (final end in _ends.values) {
        end.cancel();
      }
      _ends.clear();
    });
    return const {};
  }

  /// The set [key] now has [run]; it replaces the one it had
  void start(String key, TimerRun run) {
    _ends.remove(key)?.cancel();
    state = {...state, key: run};
    final wait = run.endsAt.difference(clock.now());
    _ends[key] = Timer(wait.isNegative ? Duration.zero : wait, () => _end(key, run));
  }

  /// The set [key] has no run: it ended, was stopped or its row was checked
  void remove(String key) {
    _ends.remove(key)?.cancel();
    if (state.containsKey(key)) {
      state = {...state}..remove(key);
    }
  }

  /// The whole count of [run] ended: the set is stored
  void _end(String key, TimerRun run) {
    _ends.remove(key);
    if (!identical(state[key], run)) {
      return;
    }
    remove(key);
    // A timer that woke long after the end (the app frozen) is not worth a
    // vibration; out of view the notice of the end says it
    final onTime = clock.now().difference(run.endsAt) < const Duration(seconds: 1);
    if (onTime && !appIsInBackground()) {
      HapticFeedback.vibrate();
    }
    unawaited(storeTimedSet(ref, key: key, endedAt: run.endsAt));
  }
}

/// The rows in seconds whose field was already given its first value (the top
/// of the range), by the key of the set: once a row was opened, what is in its
/// field is what the user left there.
final exerciseTimerSeedsProvider = NotifierProvider<ExerciseTimerSeeds, Set<String>>(
  ExerciseTimerSeeds.new,
);

class ExerciseTimerSeeds extends Notifier<Set<String>> {
  @override
  Set<String> build() {
    ref.watch(gymStateProvider.select((state) => state.workoutStart));
    return const {};
  }

  void add(String key) => state = {...state, key};
}
