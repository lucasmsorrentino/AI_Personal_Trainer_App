/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:wger/features/routines/notifications/workout_notification_controller.dart';
import 'package:wger/personal/workout/rest/notice.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';

/// Keeps a workout notice scheduled only while the app is in the background.
///
/// The rest and the timer choose the time, the content and the natural-end
/// rule. This class keeps the time by id, drops repeated updates and cancels
/// when the app comes back or gym mode ends. The service still talks to the
/// operating system and handles the asynchronous races.
class NoticeSchedule {
  NoticeSchedule(this._ref, this._id) : _notice = _ref.read(noticeServiceProvider);

  final Ref _ref;
  final int _id;
  final NoticeService _notice;
  DateTime? _scheduledFor;

  /// Wires the module state, gym mode and the app lifecycle to the same
  /// [update], once. The listeners are released with the owning provider.
  void listenTo<T>(ProviderListenable<T> source, VoidCallback update) {
    _ref.listen(source, (_, _) => update());
    _ref.listen(gymModeVisibleProvider, (_, _) => update());
    final lifecycle = AppLifecycleListener(onStateChange: (_) => update());
    _ref.onDispose(lifecycle.dispose);
  }

  /// Applies the wanted time; a null [when] removes the schedule.
  ///
  /// [keepOnEnd] can keep the notice of a natural end while the app stays
  /// hidden during the workout, so the alert that just fired is not removed.
  /// [title] and [body] are read only when there is a new time to schedule.
  void update({
    required DateTime? when,
    required bool Function(DateTime scheduled) keepOnEnd,
    required String Function() title,
    required String? Function() body,
  }) {
    final hidden = appIsInBackground();
    final visible = _ref.read(gymModeVisibleProvider);
    if (when == null || !hidden || !visible) {
      final scheduled = _scheduledFor;
      if (scheduled == null) {
        return;
      }
      if (hidden && visible && keepOnEnd(scheduled)) {
        return;
      }
      _scheduledFor = null;
      unawaited(_notice.cancel(_id));
      return;
    }

    if (when == _scheduledFor) {
      return;
    }
    _scheduledFor = when;
    unawaited(_notice.schedule(_id, when, title: title(), body: body()));
  }
}
