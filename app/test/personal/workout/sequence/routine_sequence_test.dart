/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/session.dart';
import 'package:wger/personal/workout/sequence/routine_sequence.dart';

/// Day `n` of the sequence: id `200 + n`, so ids and positions never mix up.
int _id(int n) => 200 + n;

final _days = [
  Day(id: _id(1), routineId: 1, name: 'Treino 1', order: 1),
  Day(id: _id(2), routineId: 1, name: 'Treino 2', order: 2),
];

/// The wger gym sequence with [iterations] complete iterations: every one
/// carries both training days (the T-181 calendar padding left out).
List<DayData> _gymSequence(int iterations) => [
  for (var it = 1; it <= iterations; it++)
    for (var n = 1; n <= 2; n++)
      DayData(
        iteration: it,
        date: DateTime(2026, 11, 1).add(Duration(days: 7 * (it - 1) + n)),
        label: '',
        day: _days[n - 1],
      ),
];

/// One session per entry of [daysDone], a day apart from 2 November 2026.
List<WorkoutSession> _done(List<int> daysDone) => [
  for (var i = 0; i < daysDone.length; i++)
    WorkoutSession(
      routineId: 1,
      dayId: _id(daysDone[i]),
      datetimeStart: DateTime.parse('2026-11-02T07:00:00-03:00').add(Duration(days: i)),
    ),
];

/// The routine of the new plans (T-181): wger holds eleven complete
/// iterations, the description announces six turns (SPEC-004 › Rotina).
Routine _routine(String description) => Routine(
  id: 1,
  name: 'Plano em sequência',
  description: description,
  days: _days,
  dayDataGym: _gymSequence(11),
);

/// Both days of six complete turns.
final _sixTurns = [
  for (var turn = 1; turn <= 6; turn++) ...[1, 2],
];

void main() {
  test('the turn count comes from the routine description', () {
    expect(RoutineSequence.of(_routine('Voltas: 6\nProgressão de força.')).turns, 6);
  });

  test('after the last turn of the description the mesocycle is over, iterations left or not', () {
    final sequence = RoutineSequence.of(
      _routine('Voltas: 6\nProgressão de força.').copyWith(sessions: _done(_sixTurns)),
    );

    expect(sequence.isOver, isTrue);
    expect(sequence.next, isNull);
  });

  test('without the line the complete iterations count', () {
    final routine = _routine('Mesociclo atual, sem a linha das voltas');
    expect(RoutineSequence.of(routine).turns, 11);

    // Six turns in, wger still holds five iterations: the next is turn 7
    final sequence = RoutineSequence.of(routine.copyWith(sessions: _done(_sixTurns)));
    expect(sequence.isOver, isFalse);
    expect(sequence.next!.dayId, _id(1));
    expect(sequence.next!.turn, 7);
  });

  test('a zero turn line falls back to the complete iterations', () {
    expect(RoutineSequence.of(_routine('Voltas: 0')).turns, 11);
  });
}
