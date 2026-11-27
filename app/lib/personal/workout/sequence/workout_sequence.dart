/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/foundation.dart' show immutable;
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/session.dart';

/// The next workout of the sequence: the day to train and the turn (the wger
/// iteration) it falls in.
@immutable
class NextWorkout {
  const NextWorkout({required this.dayId, required this.turn});

  final int dayId;
  final int turn;

  @override
  bool operator ==(Object other) =>
      other is NextWorkout && other.dayId == dayId && other.turn == turn;

  @override
  int get hashCode => Object.hash(dayId, turn);

  @override
  String toString() => 'NextWorkout(day: $dayId, turn: $turn)';
}

/// The training days of a routine in sequence order: sorted by `order`,
/// without rest days.
List<Day> sequenceDays(Iterable<Day> days) =>
    days.where((day) => day.id != null && !day.isRest).toList()
      ..sort((a, b) => a.order.compareTo(b.order));

/// Where the last workout done stands: its position in the sequence and its
/// turn. Null when no session of the routine is in the sequence.
({int position, int turn})? _last(List<Day> sequence, Iterable<WorkoutSession> sessions) {
  final positions = {for (var i = 0; i < sequence.length; i++) sequence[i].id!: i};
  final done = sessions.where((s) => positions.containsKey(s.dayId)).toList()
    ..sort((a, b) => a.datetimeStart.compareTo(b.datetimeStart));

  ({int position, int turn})? last;
  for (final session in done) {
    final position = positions[session.dayId]!;
    // A day that comes before the previous one in the order, or is the same,
    // opens a new turn (spec › Estrutura do mesociclo)
    final turn = last == null
        ? 1
        : position <= last.position
        ? last.turn + 1
        : last.turn;
    last = (position: position, turn: turn);
  }
  return last;
}

/// The workout that comes after the last one done in the routine (spec ›
/// Estrutura do mesociclo), or null when the routine has no training day.
///
/// The turn comes from the order of the sessions, not from the iteration they
/// were logged with.
NextWorkout? nextWorkout({
  required Iterable<Day> days,
  required Iterable<WorkoutSession> sessions,
}) {
  final sequence = sequenceDays(days);
  if (sequence.isEmpty) {
    return null;
  }

  final last = _last(sequence, sessions);
  if (last == null) {
    return NextWorkout(dayId: sequence.first.id!, turn: 1);
  }
  if (last.position == sequence.length - 1) {
    return NextWorkout(dayId: sequence.first.id!, turn: last.turn + 1);
  }
  return NextWorkout(dayId: sequence[last.position + 1].id!, turn: last.turn);
}

/// The turn a session of [dayId] started now would fall in, or null when the
/// day is not in the sequence.
int? turnIfStarted(
  int dayId, {
  required Iterable<Day> days,
  required Iterable<WorkoutSession> sessions,
}) {
  final sequence = sequenceDays(days);
  final position = sequence.indexWhere((day) => day.id == dayId);
  if (position == -1) {
    return null;
  }

  final last = _last(sequence, sessions);
  if (last == null) {
    return 1;
  }
  return position <= last.position ? last.turn + 1 : last.turn;
}

/// The turns the routine's description announces, in the fixed first line
/// the mapper writes since T-181 (SPEC-004 › Rotina): `Voltas: 6` are the
/// turns of the mesocycle, the progression ones and the recalibration
/// together. The line may end the Windows way (`\r\n`), and `Voltas: 0`
/// counts as without the line. Null when the description doesn't start with
/// the line, the routines from before the contract: their turns come from
/// the wger iterations.
int? turnsFromDescription(String description) {
  // `\r?` takes the Windows line ending: the split on `\n` leaves the `\r`
  final match = RegExp(r'^Voltas: ([0-9]+)\r?$').firstMatch(description.split('\n').first);
  if (match == null) {
    return null;
  }
  final turns = int.tryParse(match.group(1)!);
  // A mesocycle has at least one turn; anything else is not the line
  return turns == null || turns <= 0 ? null : turns;
}

/// How many turns the plan holds: the highest wger iteration of [dayDataGym]
/// that carries every training day of the sequence.
int turnCount({required Iterable<Day> days, required Iterable<DayData> dayDataGym}) {
  final dayIds = sequenceDays(days).map((day) => day.id!).toSet();
  if (dayIds.isEmpty) {
    return 0;
  }

  final daysPerIteration = <int, Set<int>>{};
  for (final entry in dayDataGym) {
    final id = entry.day?.id;
    if (id != null) {
      daysPerIteration.putIfAbsent(entry.iteration, () => {}).add(id);
    }
  }

  var count = 0;
  daysPerIteration.forEach((iteration, ids) {
    if (iteration > count && ids.containsAll(dayIds)) {
      count = iteration;
    }
  });
  return count;
}
