/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/workout/notice_schedule.dart';
import 'package:wger/personal/workout/rest/notice.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';
import 'package:wger/personal/workout/rest/rest_strings.dart';

/// The id of the notice of the running rest, the only one there is. Not 1: the
/// workout notification of wger shows and cancels that one, and the plugin
/// has a single space of ids.
const restNoticeId = 1108;

/// Keeps the notice of the end of the running rest in line with the app
/// (RF-04): the notice is only scheduled while the app is not in view —
/// going to the background with a rest running schedules it for its end,
/// coming back cancels it, and so does the rest ending, being ended or the
/// workout. It says the next exercise and asks nobody for a permission.
class RestNoticeScheduler {
  RestNoticeScheduler(this._ref) : _schedule = NoticeSchedule(_ref, restNoticeId);

  final Ref _ref;
  final NoticeSchedule _schedule;

  /// Schedules the notice of the running rest, or cancels the one scheduled.
  /// One schedule per moment: the transitions of a lifecycle change ask more
  /// than once, and the platform only needs the last one.
  void update() {
    final rest = _ref.read(restProvider);
    final wanted =
        rest != null &&
        _ref.read(gymStateProvider).alertOnCountdownEnd &&
        rest.endsAt.isAfter(clock.now());
    _schedule.update(
      when: wanted ? rest.endsAt : null,
      keepOnEnd: (_) => rest == null && _ref.read(restProvider.notifier).endedByTime,
      title: () => RestStrings.forLocale(noticeLocale(_ref)).restEndedTitle,
      body: () => rest == null ? null : _nextExerciseName(rest),
    );
  }

  /// The name of the exercise the rest leads to, the body of the notice
  String? _nextExerciseName(RestRunning rest) {
    final state = _ref.read(gymStateProvider);
    final slotPage = state.getSlotPageByKey(rest.setKey);
    final next = slotPage == null ? null : state.getNextLogPage(slotPage.pageIndex);
    return next?.setConfigData?.exercise.getTranslation(noticeLocale(_ref).languageCode).name;
  }
}

/// The one scheduler, alive from the first rest on
final restNoticeProvider = Provider<RestNoticeScheduler>((ref) {
  final scheduler = RestNoticeScheduler(ref);
  scheduler._schedule.listenTo(restProvider, scheduler.update);
  return scheduler;
});
