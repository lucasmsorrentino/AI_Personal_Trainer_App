/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:ui';

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/mockito.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:wger/features/routines/notifications/workout_notification_controller.dart';
import 'package:wger/features/routines/notifications/workout_notification_service.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';

import '../../../../test_data/routines.dart';
import 'gym_mode_harness.mocks.dart';
import 'recording_hooks.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  final now = DateTime.utc(2025, 3, 29, 14, 33);
  late MockWorkoutNotificationService service;

  setUp(() {
    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    service = MockWorkoutNotificationService();
    when(service.supportsControls).thenReturn(true);
    when(service.cancelAll()).thenAnswer((_) async {});
    when(service.scheduleRestAlarm(any, any)).thenAnswer((_) async {});
    when(service.showControls(any, any)).thenAnswer((_) async {});
    when(service.actionHandled()).thenAnswer((_) async {});
    when(service.initialize(any)).thenAnswer((_) async {});
  });

  /// Gym mode open on the first rest of the test routine (120 s), with the
  /// app gone to the background: the moment the wger controller shows the
  /// rest alarm and the controls
  Future<void> restInTheBackground(WorkoutHooks hooks) async {
    final container = ProviderContainer.test(
      overrides: [
        workoutNotificationServiceProvider.overrideWithValue(service),
        workoutLogRepositoryProvider.overrideWithValue(MockWorkoutLogRepository()),
        workoutHooksProvider.overrideWithValue(hooks),
      ],
    );
    container.read(workoutNotificationControllerProvider);
    await pumpEventQueue();
    clearInteractions(service);

    final gymState = container.read(gymStateProvider.notifier);
    final routine = getTestRoutine();
    gymState.initData(routine, routine.days.first.id!, 1);
    container.read(gymModeVisibleProvider.notifier).set(true);
    [AppLifecycleState.inactive, AppLifecycleState.hidden].forEach(
      binding.handleAppLifecycleStateChanged,
    );
    final timer = gymState.state.pages
        .expand((p) => p.slotPages)
        .firstWhere((p) => p.type == SlotPageType.timer);
    await withClock(Clock.fixed(now), () async {
      gymState.setCurrentPage(timer.pageIndex - 1);
      gymState.setCurrentPage(timer.pageIndex);
      await pumpEventQueue();
    });
  }

  test('replacesWorkoutNotification silences the notification controller', () async {
    await restInTheBackground(RecordingHooks(replacesNotification: true));

    verifyNever(service.cancelAll());
    verifyNever(service.scheduleRestAlarm(any, any));
    verifyNever(service.showControls(any, any));
  });

  test('without a hook that replaces it, the same rest reaches the service', () async {
    await restInTheBackground(RecordingHooks());

    verify(service.scheduleRestAlarm(any, any)).called(greaterThan(0));
    verify(service.showControls(any, any)).called(greaterThan(0));
  });
}
