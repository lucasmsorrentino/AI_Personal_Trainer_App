/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/personal/workout/sequence/workout_sequence.dart';

/// Where a routine stands in its workout sequence, from the days of its plan
/// and the sessions already on the device (works offline: both come from the
/// local database and the plan cache).
class RoutineSequence {
  RoutineSequence.of(Routine routine)
    : _routine = routine,
      _candidate = nextWorkout(days: routine.days, sessions: routine.sessions),
      turns =
          turnsFromDescription(routine.description) ??
          turnCount(days: routine.days, dayDataGym: routine.dayDataGym);

  final Routine _routine;
  final NextWorkout? _candidate;

  /// How many turns the plan holds: the number its description announces
  /// (SPEC-004 › Rotina, T-181) or, for routines from before that contract,
  /// the complete iterations of the wger sequence (0 while the plan is not
  /// on the device).
  final int turns;

  /// The sequence of [routine], or null when its plan has no complete turn
  /// (not downloaded, or no training day): the screens then keep the wger
  /// behaviour.
  static RoutineSequence? orNull(Routine routine) {
    final sequence = RoutineSequence.of(routine);
    return sequence.turns > 0 ? sequence : null;
  }

  /// True after the last workout of the last turn.
  bool get isOver => turns > 0 && _candidate != null && _candidate.turn > turns;

  /// The workout to do next, or null when the mesocycle is over or the plan
  /// has no training day.
  NextWorkout? get next => turns == 0 || isOver ? null : _candidate;

  /// The wger iteration a workout of [dayId] started now goes with, or null
  /// when it cannot start (not in the sequence, or past the last turn).
  int? iterationFor(int dayId) {
    final turn = turnIfStarted(dayId, days: _routine.days, sessions: _routine.sessions);
    return turn == null || turn > turns ? null : turn;
  }

  /// The days of the turn on screen (the next workout's, or the last one
  /// when the mesocycle is over), as the dashboard lists them: by day order,
  /// one entry per day.
  List<DayData> get dayDataOfTurn {
    final turn = next?.turn ?? turns;
    final sorted =
        _routine.dayData.where((data) => data.iteration == turn && data.day != null).toList()
          ..sort((a, b) => a.day!.order.compareTo(b.day!.order));

    final unique = <DayData>[];
    for (final data in sorted) {
      if (unique.isNotEmpty && unique.last.day!.id == data.day!.id) {
        unique[unique.length - 1] = data;
      } else {
        unique.add(data);
      }
    }
    return unique;
  }
}
