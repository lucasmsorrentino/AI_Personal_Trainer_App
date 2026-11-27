/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:ui';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:timezone/timezone.dart' as tz;
import 'package:wger/core/app_settings_notifier.dart';
import 'package:wger/features/routines/notifications/workout_notification_content.dart';
import 'package:wger/features/routines/notifications/workout_notification_service.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/personal/workout/rest/rest_strings.dart';

/// A notice at the top of the screen, without sound and without buttons.
abstract class NoticeService {
  /// Shows the notice [id] at [when], with [title] and, if any, [body].
  Future<void> schedule(int id, DateTime when, {required String title, String? body});

  /// Removes the scheduled or shown notice [id].
  Future<void> cancel(int id);
}

/// For platforms without notices
class NoopNoticeService implements NoticeService {
  const NoopNoticeService();

  @override
  Future<void> schedule(int id, DateTime when, {required String title, String? body}) async {}

  @override
  Future<void> cancel(int id) async {}
}

/// Android and iOS, via flutter_local_notifications, on the notice channel of
/// the fork's own code (`personal_notice_v1`): high importance, no sound, one
/// 200 ms vibration pulse, no actions, gone on tap.
///
/// The plugin is initialized by the workout notification service of wger:
/// calling its `initialize` (idempotent) instead of initializing the plugin
/// again keeps the tap handlers of wger in place.
class LocalNoticeService implements NoticeService {
  LocalNoticeService({
    required WorkoutNotificationService workoutService,
    required this.channelName,
  }) : _workoutService = workoutService;

  static const _channelId = 'personal_notice_v1';

  /// The name of the channel, as the system settings show it
  final String channelName;

  final WorkoutNotificationService _workoutService;
  final _plugin = FlutterLocalNotificationsPlugin();

  /// How many times each notice id was cancelled: a schedule that waited for
  /// the system while a cancel came in is out of date and gives up.
  final _cancels = <int, int>{};

  /// Only used when the app has not initialized the plugin yet; it runs its
  /// own initialization first.
  static const _fallbackLabels = WorkoutNotificationLabels(
    logSet: 'Log set',
    skipRest: 'Skip rest',
    extendRest: '+30 s',
    controlsChannel: 'Workout',
    alarmChannel: 'Rest alarm',
    notLoggedTitle: 'Set not logged',
    notLoggedBody: 'Open gym mode',
  );
  @override
  Future<void> schedule(int id, DateTime when, {required String title, String? body}) async {
    final cancelsAtStart = _cancels[id] ?? 0;
    await _workoutService.initialize(_fallbackLabels);
    final exact =
        await _plugin
            .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
            ?.canScheduleExactNotifications() ??
        true;
    // A cancel that came while the system answered wins over this schedule
    if ((_cancels[id] ?? 0) != cancelsAtStart) {
      return;
    }
    await _plugin.zonedSchedule(
      id: id,
      scheduledDate: tz.TZDateTime.from(when, tz.UTC),
      title: title,
      body: body,
      androidScheduleMode: exact
          ? AndroidScheduleMode.exactAllowWhileIdle
          : AndroidScheduleMode.inexactAllowWhileIdle,
      notificationDetails: NotificationDetails(
        android: AndroidNotificationDetails(
          _channelId,
          channelName,
          importance: Importance.high,
          priority: Priority.high,
          playSound: false,
          enableVibration: true,
          vibrationPattern: Int64List.fromList([0, 200]),
          autoCancel: true,
        ),
        iOS: const DarwinNotificationDetails(presentSound: false),
      ),
    );
  }

  @override
  Future<void> cancel(int id) async {
    _cancels[id] = (_cancels[id] ?? 0) + 1;
    await _workoutService.initialize(_fallbackLabels);
    await _plugin.cancel(id: id);
  }
}

/// The notice service of the app: the local one on Android and iOS, the
/// no-op one anywhere else.
final noticeServiceProvider = Provider<NoticeService>((ref) {
  if (!kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.android ||
          defaultTargetPlatform == TargetPlatform.iOS)) {
    return LocalNoticeService(
      workoutService: ref.read(workoutNotificationServiceProvider),
      channelName: RestStrings.forLocale(noticeLocale(ref)).noticeChannelName,
    );
  }
  return const NoopNoticeService();
});

/// The language of the notices, which have no screen to read the locale
/// from: the one chosen in the app, otherwise the one of the device.
Locale noticeLocale(Ref ref) =>
    ref.read(appSettingsProvider).value?.userLocale ??
    basicLocaleListResolution(
      PlatformDispatcher.instance.locales,
      AppLocalizations.supportedLocales,
    );
