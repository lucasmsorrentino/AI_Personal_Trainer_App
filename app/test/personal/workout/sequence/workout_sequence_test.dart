/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/session.dart';
import 'package:wger/personal/workout/sequence/workout_sequence.dart';

/// Day `n` of the routine: id `100 + n`, so ids and positions never mix up.
int _id(int n) => 100 + n;

Day _day(int n, {bool rest = false}) =>
    Day(id: _id(n), routineId: 1, name: 'Treino $n', order: n, isRest: rest);

/// Days 1 to 5 of training and 6 and 7 of rest, handed over out of order.
final _week = [
  _day(3),
  _day(7, rest: true),
  _day(1),
  _day(5),
  _day(6, rest: true),
  _day(2),
  _day(4),
];

/// Training days 1 to 5 only.
final _five = [for (var n = 1; n <= 5; n++) _day(n)];

/// One session per entry of [daysDone], a day apart from 2 November 2026.
List<WorkoutSession> _done(List<int> daysDone) => [
  for (var i = 0; i < daysDone.length; i++)
    WorkoutSession(
      routineId: 1,
      dayId: _id(daysDone[i]),
      datetimeStart: DateTime.parse('2026-11-02T07:00:00-03:00').add(Duration(days: i)),
    ),
];

NextWorkout _at(int n, int turn) => NextWorkout(dayId: _id(n), turn: turn);

void main() {
  test('with no session the next workout is the first day in turn 1', () {
    expect(nextWorkout(days: _week, sessions: const []), _at(1, 1));
  });

  test('after the last training day comes the first one in the next turn', () {
    expect(nextWorkout(days: _five, sessions: _done([1, 2, 3])), _at(4, 1));
    expect(nextWorkout(days: _five, sessions: _done([1, 2, 3, 4, 5])), _at(1, 2));
    expect(
      nextWorkout(days: _five, sessions: _done([1, 2, 3, 4, 5, 1, 2, 3, 4, 5])),
      _at(1, 3),
    );
  });

  test('rest days are skipped', () {
    expect(sequenceDays(_week).map((d) => d.id), [for (var n = 1; n <= 5; n++) _id(n)]);
    expect(nextWorkout(days: _week, sessions: _done([1, 2, 3, 4, 5])), _at(1, 2));
    expect(turnIfStarted(_id(6), days: _week, sessions: const []), isNull);
  });

  test('a day started out of order moves the sequence after it', () {
    expect(nextWorkout(days: _week, sessions: _done([1, 3])), _at(4, 1));
    // Sessions handed over newest first still count in the order they began
    expect(nextWorkout(days: _week, sessions: _done([1, 3]).reversed), _at(4, 1));
    // Going ahead in the order stays in the turn; going back opens the next one
    expect(turnIfStarted(_id(5), days: _week, sessions: _done([1, 3])), 1);
    expect(turnIfStarted(_id(2), days: _week, sessions: _done([1, 3])), 2);
    expect(nextWorkout(days: _week, sessions: _done([1, 3, 2])), _at(3, 2));
  });

  test('doing the same day again starts a new turn', () {
    expect(nextWorkout(days: _week, sessions: _done([1, 2, 2])), _at(3, 2));
    expect(turnIfStarted(_id(2), days: _week, sessions: _done([1, 2])), 2);
    // 1 2 3 4 5 | 1 2 | 1 → the last session is in turn 3
    expect(nextWorkout(days: _week, sessions: _done([1, 2, 3, 4, 5, 1, 2, 1])), _at(2, 3));
  });

  test('sessions of days outside the sequence do not move it', () {
    final rogue = WorkoutSession(
      routineId: 1,
      dayId: _id(6),
      datetimeStart: DateTime.parse('2026-11-20T07:00:00-03:00'),
    );
    expect(
      nextWorkout(
        days: _week,
        sessions: [
          ..._done([1, 2]),
          rogue,
        ],
      ),
      _at(3, 1),
    );
  });

  test('a routine without training days has no next workout', () {
    expect(nextWorkout(days: [_day(6, rest: true)], sessions: const []), isNull);
  });

  test('the plan holds as many turns as iterations that carry every training day', () {
    DayData entry(int iteration, int? n) => DayData(
      iteration: iteration,
      date: DateTime(2026, 11, 1),
      label: '',
      day: n == null ? null : _day(n, rest: n > 5),
    );
    final gym = [
      for (var it = 1; it <= 4; it++)
        for (var n = 1; n <= 7; n++) entry(it, n),
      // The end date cuts the fifth week after day 3
      entry(5, 1),
      entry(5, 2),
      entry(5, 3),
      entry(5, null),
    ];
    expect(turnCount(days: _week, dayDataGym: gym), 4);
    expect(turnCount(days: _week, dayDataGym: const []), 0);
  });

  test('a turn line ending in CRLF is read', () {
    expect(turnsFromDescription('Voltas: 6\r\n\ntexto'), 6);
  });
}
