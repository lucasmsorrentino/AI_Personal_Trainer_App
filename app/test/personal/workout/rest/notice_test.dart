/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:wger/features/routines/notifications/workout_notification_service.dart';
import 'package:wger/personal/workout/rest/notice.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('dexterous.com/flutter/local_notifications');
  late List<MethodCall> calls;
  late bool exactAllowed;
  // The notice ids the platform holds: set on a schedule, cleared on a cancel
  late Set<int> pending;
  // When set, the answer to the exact-alarm query waits for it
  Completer<void>? holdExactAnswer;
  late Completer<void> exactQueried;

  setUpAll(tzdata.initializeTimeZones);

  setUp(() {
    // The Android side of the plugin, talking to a fake platform channel
    FlutterLocalNotificationsPlatform.instance = AndroidFlutterLocalNotificationsPlugin();
    calls = [];
    exactAllowed = true;
    pending = {};
    holdExactAnswer = null;
    exactQueried = Completer<void>();
    binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call);
      switch (call.method) {
        case 'canScheduleExactNotifications':
          if (!exactQueried.isCompleted) {
            exactQueried.complete();
          }
          await holdExactAnswer?.future;
          return exactAllowed;
        case 'initialize':
          return true;
        case 'zonedSchedule':
          pending.add((call.arguments as Map)['id'] as int);
        case 'cancel':
          pending.remove((call.arguments as Map)['id'] as int);
      }
      return null;
    });
    addTearDown(() => binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null));
  });

  LocalNoticeService service() => LocalNoticeService(
    workoutService: LocalWorkoutNotificationService(),
    channelName: 'Avisos do treino',
  );

  Map<Object?, Object?> scheduled() =>
      (calls.singleWhere((c) => c.method == 'zonedSchedule').arguments as Map)['platformSpecifics']
          as Map;

  test('the notice uses its own channel, silent, with one vibration pulse', () async {
    await service().schedule(
      7,
      DateTime.now().add(const Duration(minutes: 2)),
      title: 'Descanso terminado',
      body: 'Side raises',
    );

    final details = scheduled();
    expect(details['channelId'], 'personal_notice_v1');
    expect(details['channelName'], 'Avisos do treino');
    expect(details['importance'], Importance.high.value, reason: 'it shows at the top');
    expect(details['playSound'], isFalse);
    expect(details['enableVibration'], isTrue);
    expect(details['vibrationPattern'], [0, 200]);
    expect(details['autoCancel'], isTrue, reason: 'it is gone on tap');
    expect(details['actions'], anyOf(isNull, isEmpty), reason: 'it has no buttons');
  });

  test('the schedule is exact when the system allows', () async {
    await service().schedule(
      7,
      DateTime.now().add(const Duration(minutes: 2)),
      title: 'Descanso terminado',
      body: 'Side raises',
    );

    expect(scheduled()['scheduleMode'], AndroidScheduleMode.exactAllowWhileIdle.name);
  });

  test('without the exact alarm permission it falls back to an inexact schedule', () async {
    exactAllowed = false;

    await service().schedule(
      7,
      DateTime.now().add(const Duration(minutes: 2)),
      title: 'Descanso terminado',
      body: 'Side raises',
    );

    expect(scheduled()['scheduleMode'], AndroidScheduleMode.inexactAllowWhileIdle.name);
  });

  test('cancel removes the notice by its id', () async {
    await service().cancel(7);

    final cancel = calls.singleWhere((c) => c.method == 'cancel');
    expect((cancel.arguments as Map)['id'], 7);
  });

  test('a cancel that comes while the schedule waits for the system leaves no notice', () async {
    holdExactAnswer = Completer<void>();
    final notices = service();

    final scheduling = notices.schedule(
      7,
      DateTime.now().add(const Duration(minutes: 2)),
      title: 'Descanso terminado',
    );
    await exactQueried.future;
    await notices.cancel(7);
    holdExactAnswer!.complete();
    await scheduling;

    expect(pending, isEmpty, reason: 'the later cancel wins over the schedule that was waiting');
  });

  test('a schedule after a cancel still schedules', () async {
    final notices = service();

    await notices.cancel(7);
    await notices.schedule(
      7,
      DateTime.now().add(const Duration(minutes: 2)),
      title: 'Descanso terminado',
    );

    expect(pending, {7});
  });
}
