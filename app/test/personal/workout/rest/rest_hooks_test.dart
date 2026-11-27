/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/mockito.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:wger/features/routines/notifications/workout_notification_controller.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';
import 'package:wger/personal/workout/rest/notice.dart';
import 'package:wger/personal/workout/rest/rest_hooks.dart';
import 'package:wger/personal/workout/rest/rest_notice.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';

import '../hooks/gym_mode_harness.mocks.dart';
import 'rest_harness.dart';
import 'rest_harness.mocks.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
  });

  test('clearing the workout ends the rest and cancels the pending notice', () async {
    final noticeService = MockNoticeService();
    when(
      noticeService.schedule(any, any, title: anyNamed('title'), body: anyNamed('body')),
    ).thenAnswer((_) async {});
    when(noticeService.cancel(any)).thenAnswer((_) async {});
    final container = ProviderContainer(
      overrides: [
        workoutHooksProvider.overrideWith(
          (ref) => CompositeWorkoutHooks([RestHooks(ref)]),
        ),
        noticeServiceProvider.overrideWithValue(noticeService),
        workoutLogRepositoryProvider.overrideWithValue(MockWorkoutLogRepository()),
      ],
    );
    addTearDown(container.dispose);

    final gym = container.read(gymStateProvider.notifier);
    gym.initData(restTestRoutine(), dayId, iteration);
    container.read(gymModeVisibleProvider.notifier).set(true);
    container.read(restNoticeProvider);

    container
        .read(restProvider.notifier)
        .start(
          setKey: setKey(strengthEntry, 1),
          duration: const Duration(seconds: 90),
          transition: false,
        );
    binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    await pumpEventQueue();
    final noticeId =
        verify(
              noticeService.schedule(
                captureAny,
                any,
                title: anyNamed('title'),
                body: anyNamed('body'),
              ),
            ).captured.single
            as int;

    gym.clear();
    await pumpEventQueue();

    expect(container.read(restProvider), isNull);
    verify(noticeService.cancel(noticeId)).called(greaterThanOrEqualTo(1));
  });
}
