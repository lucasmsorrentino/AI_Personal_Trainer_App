/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/features/exercises/models/exercise.dart';

/// The seconds of get-ready before a side, and of switch between two sides
const timerGetReady = Duration(seconds: 5);

enum TimerPhase {
  /// The five seconds before a side starts
  getReady,

  /// A side is being counted
  count,

  /// The five seconds between the two sides
  switchSide,

  /// Every side was counted
  finished,
}

/// What a run shows at one moment, see [TimerRun.readAt].
class TimerReading {
  const TimerReading({required this.phase, required this.side, required this.secondsLeft});

  final TimerPhase phase;

  /// The side counted, or the one about to start (1-based)
  final int side;

  /// What is left of the phase, rounded up: the first second shows the whole
  /// phase and the drifting milliseconds of a rebuild do not eat into it
  final int secondsLeft;
}

/// One run of the execution timer of a set (RF-05): the moment it started and
/// the shape of the count. Nothing else is stored; what is left is calculated
/// from these with the clock, so leaving the screen and coming back, or
/// leaving the app, still show the right time.
///
/// A run is: [timerGetReady], [seconds] of one side and, with two sides,
/// [timerGetReady] of switch and [seconds] of the other side.
class TimerRun {
  const TimerRun({
    required this.startedAt,
    required this.seconds,
    required this.sides,
    required this.exercise,
  });

  final DateTime startedAt;

  /// The seconds of one side, the value of the field when the run started
  final int seconds;

  /// 1, or 2 for an exercise «cada lado»
  final int sides;

  /// The exercise, whose name the notice of the end says
  final Exercise exercise;

  Duration get _side => Duration(seconds: seconds);

  /// When the side [index] (0-based) starts counting
  DateTime _sideStart(int index) => startedAt.add(timerGetReady + (_side + timerGetReady) * index);

  /// When the whole count ends
  DateTime get endsAt => _sideStart(sides - 1).add(_side);

  /// The moments of a short vibration, in order: each side starts and ends.
  /// The last one is [endsAt].
  List<DateTime> get moments => [
    for (var i = 0; i < sides; i++) ...[_sideStart(i), _sideStart(i).add(_side)],
  ];

  /// What the run shows at [now]
  TimerReading readAt(DateTime now) {
    for (var i = 0; i < sides; i++) {
      final start = _sideStart(i);
      final end = start.add(_side);
      if (now.isBefore(start)) {
        final isFirst = i == 0;
        return TimerReading(
          phase: isFirst ? TimerPhase.getReady : TimerPhase.switchSide,
          side: i + 1,
          secondsLeft: _ceilSeconds(start.difference(now)),
        );
      }
      if (now.isBefore(end)) {
        return TimerReading(
          phase: TimerPhase.count,
          side: i + 1,
          secondsLeft: _ceilSeconds(end.difference(now)),
        );
      }
    }
    return TimerReading(phase: TimerPhase.finished, side: sides, secondsLeft: 0);
  }

  /// The whole seconds counted at [now]: with two sides, the lower of the
  /// two, so 0 while the second side has not started
  int doneSeconds(DateTime now) {
    var done = seconds;
    for (var i = 0; i < sides; i++) {
      final counted = now.difference(_sideStart(i)).inSeconds;
      done = counted.clamp(0, done);
    }
    return done;
  }

  static int _ceilSeconds(Duration left) => (left.inMilliseconds / 1000).ceil();
}
