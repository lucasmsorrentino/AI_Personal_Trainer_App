/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';

import 'rest_harness.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() => binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed));

  /// Records the vibration calls of the test
  List<MethodCall> hapticsRecorder(WidgetTester tester) {
    final haptics = <MethodCall>[];
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (
      call,
    ) async {
      if (call.method == 'HapticFeedback.vibrate') {
        haptics.add(call);
      }
      return null;
    });
    addTearDown(
      () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        SystemChannels.platform,
        null,
      ),
    );
    return haptics;
  }

  ProviderContainer container() {
    final container = ProviderContainer();
    addTearDown(container.dispose);
    return container;
  }

  testWidgets('a rest that ends in view vibrates once, and only once', (tester) async {
    final haptics = hapticsRecorder(tester);
    final opened = container();

    opened
        .read(restProvider.notifier)
        .start(
          setKey: setKey(strengthEntry, 1),
          duration: const Duration(seconds: 90),
          transition: false,
        );

    await tester.pump(const Duration(seconds: 90));
    expect(haptics, hasLength(1));
    expect(opened.read(restProvider), isNull);

    await tester.pump(const Duration(seconds: 30));
    expect(haptics, hasLength(1), reason: 'the end alerts once, not again');
  });

  testWidgets('a new rest replaces the running one and its end', (tester) async {
    final haptics = hapticsRecorder(tester);
    final opened = container();
    final notifier = opened.read(restProvider.notifier);

    notifier.start(
      setKey: setKey(strengthEntry, 1),
      duration: const Duration(seconds: 90),
      transition: false,
    );
    await tester.pump(const Duration(seconds: 30));
    notifier.start(
      setKey: setKey(strengthEntry, 2),
      duration: const Duration(seconds: 90),
      transition: false,
    );

    final rest = opened.read(restProvider)!;
    expect(rest.setKey, setKey(strengthEntry, 2));
    expect(rest.endsAt.isAtSameMomentAs(clock.now().add(const Duration(seconds: 90))), isTrue);

    // The first rest ended 60 s from now; only the second one alerts
    await tester.pump(const Duration(seconds: 60));
    expect(opened.read(restProvider), isNotNull);
    expect(haptics, isEmpty);

    await tester.pump(const Duration(seconds: 30));
    expect(opened.read(restProvider), isNull);
    expect(haptics, hasLength(1), reason: 'only the second rest alerts');
  });

  testWidgets('ending the rest clears it without the alert', (tester) async {
    final haptics = hapticsRecorder(tester);
    final opened = container();
    opened
        .read(restProvider.notifier)
        .start(
          setKey: setKey(strengthEntry, 1),
          duration: const Duration(seconds: 90),
          transition: false,
        );

    opened.read(restProvider.notifier).end();
    await tester.pump(const Duration(seconds: 90));

    expect(opened.read(restProvider), isNull);
    expect(haptics, isEmpty);
  });

  testWidgets('the end does not vibrate with the alert option off', (tester) async {
    final haptics = hapticsRecorder(tester);
    final opened = container();
    final gym = opened.read(gymStateProvider.notifier);
    gym.state = GymModeState(
      alertOnCountdownEnd: false,
      dayId: dayId,
      iteration: iteration,
      routine: restTestRoutine(),
    );

    opened
        .read(restProvider.notifier)
        .start(
          setKey: setKey(strengthEntry, 1),
          duration: const Duration(seconds: 90),
          transition: false,
        );
    await tester.pump(const Duration(seconds: 90));

    expect(opened.read(restProvider), isNull);
    expect(haptics, isEmpty);
  });

  testWidgets('the end does not vibrate with the app out of view', (tester) async {
    final haptics = hapticsRecorder(tester);
    final opened = container();
    opened
        .read(restProvider.notifier)
        .start(
          setKey: setKey(strengthEntry, 1),
          duration: const Duration(seconds: 90),
          transition: false,
        );

    binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    await tester.pump(const Duration(seconds: 90));

    expect(opened.read(restProvider), isNull);
    expect(haptics, isEmpty, reason: 'the notice of the background covers it');
  });
}
