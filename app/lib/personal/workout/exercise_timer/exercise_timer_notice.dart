/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_provider.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_strings.dart';
import 'package:wger/personal/workout/notice_schedule.dart';
import 'package:wger/personal/workout/rest/notice.dart';

/// The id of the notice of the end of the execution timer. Not 1 (the
/// workout notification of wger) and not `restNoticeId` (1108): the plugin has
/// a single space of ids, and a cancel of one must not touch the other.
const exerciseTimerNoticeId = 1117;

/// Keeps the notice of the end of the running timer in line with the app
/// (RF-05): the notice is only scheduled while the app is not in view — going
/// to the background with a count running schedules it for the end of the
/// whole count, coming back cancels it, and so does the run being stopped or
/// its set being checked. It says the exercise and asks nobody for a
/// permission.
class ExerciseTimerNoticeScheduler {
  ExerciseTimerNoticeScheduler(this._ref) : _schedule = NoticeSchedule(_ref, exerciseTimerNoticeId);

  final Ref _ref;
  final NoticeSchedule _schedule;

  /// Schedules the notice of the running count, or cancels the one scheduled.
  /// One schedule per moment: the transitions of a lifecycle change ask more
  /// than once, and the platform only needs the last one.
  void update() {
    final now = clock.now();
    final running = [
      for (final run in _ref.read(exerciseTimerProvider).values)
        if (run.endsAt.isAfter(now)) run,
    ]..sort((a, b) => a.endsAt.compareTo(b.endsAt));
    final next = running.isEmpty ? null : running.first;

    _schedule.update(
      when: next?.endsAt,
      keepOnEnd: (scheduled) => !scheduled.isAfter(now),
      title: () => ExerciseTimerStrings.forLocale(noticeLocale(_ref)).noticeTitle,
      body: () => next?.exercise.getTranslation(noticeLocale(_ref).languageCode).name,
    );
  }
}

/// The one scheduler, alive from the first run on
final exerciseTimerNoticeProvider = Provider<ExerciseTimerNoticeScheduler>((ref) {
  final scheduler = ExerciseTimerNoticeScheduler(ref);
  scheduler._schedule.listenTo(exerciseTimerProvider, scheduler.update);
  return scheduler;
});
