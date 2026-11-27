/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/core/app_settings_notifier.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/shared_preferences.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/routines/notifications/workout_notification_controller.dart';
import 'package:wger/features/routines/providers/gym_state.dart';

import 'rest_harness.dart';

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late RestHarness harness;

  void screenTest(String description, Future<void> Function(WidgetTester tester) body) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (tester) async {
      db = (await tester.runAsync(ExercisePageHarness.openDatabase))!;
      addTearDown(db.close);
      harness = RestHarness(db, restTestRoutine());
      // A test that fails before coming back from the background would leave
      // this one hidden
      harness.comeBack(tester);
      // The notices have no screen: they take their language from the app
      // settings, which the harness store has to say
      await tester.runAsync(
        () => PreferenceHelper.asyncPref.setString(PREFS_USER_LOCALE, 'pt'),
      );
      try {
        await body(tester);
      } finally {
        // An app out of view draws no frames, so the tree would never unmount:
        // come back first, even when an assertion above failed
        harness.comeBack(tester);
        await tester.pumpWidget(const SizedBox());
        await tester.pump(const Duration(seconds: 1));
      }
    });
  }

  final s1 = setKey(strengthEntry, 1);
  final s2 = setKey(strengthEntry, 2);

  Future<void> openOnStrengthPage(WidgetTester tester) async {
    await harness.openWorkout(tester);
    await harness.jumpTo(tester, strengthPage);
    // The notices take their language from the app settings, which load
    // asynchronously: wait for them, as the app long has by the time a rest
    // runs in the background
    await harness.container(tester).read(appSettingsProvider.future);
    await tester.pump();
  }

  screenTest('the rest ending in the foreground vibrates once and schedules nothing', (
    tester,
  ) async {
    final haptics = harness.installHaptics(tester);
    await openOnStrengthPage(tester);

    await harness.checkSet(tester, s1);
    await tester.pump(const Duration(seconds: 90));

    expect(haptics, hasLength(1));
    expect(find.byKey(ValueKey('rest-bar-$s1')), findsNothing, reason: 'the bar is gone');
    verifyNever(
      harness.noticeService.schedule(any, any, title: anyNamed('title'), body: anyNamed('body')),
    );
  });

  screenTest('going to the background schedules the notice for the end, coming back cancels it', (
    tester,
  ) async {
    await openOnStrengthPage(tester);
    final startedAt = clock.now();

    await harness.checkSet(tester, s1);
    harness.goBackground(tester);
    await tester.pump();

    final noticeId =
        verify(
              harness.noticeService.schedule(
                captureAny,
                startedAt.add(const Duration(seconds: 90)),
                title: 'Descanso terminado',
                body: 'Side raises',
              ),
            ).captured.single
            as int;

    harness.comeBack(tester);
    await tester.pump();
    verify(harness.noticeService.cancel(noticeId)).called(greaterThanOrEqualTo(1));
  });

  screenTest('turning the screen off keeps only one notice for the same rest', (tester) async {
    await openOnStrengthPage(tester);
    final startedAt = clock.now();
    await harness.checkSet(tester, s1);

    harness.goBackground(tester);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    await tester.pump();

    verify(
      harness.noticeService.schedule(
        any,
        startedAt.add(const Duration(seconds: 90)),
        title: 'Descanso terminado',
        body: 'Side raises',
      ),
    ).called(1);
  });

  screenTest('the rest ending in the background keeps the scheduled notice', (tester) async {
    final haptics = harness.installHaptics(tester);
    await openOnStrengthPage(tester);
    await harness.checkSet(tester, s1);
    harness.goBackground(tester);
    await tester.pump();
    final noticeId =
        verify(
              harness.noticeService.schedule(
                captureAny,
                any,
                title: anyNamed('title'),
                body: anyNamed('body'),
              ),
            ).captured.single
            as int;

    // The app is alive in the background when the rest runs out: the notice
    // scheduled for this very moment is what says it
    await tester.pump(const Duration(seconds: 90));

    verifyNever(harness.noticeService.cancel(any));
    expect(haptics, isEmpty);

    harness.comeBack(tester);
    await tester.pump();
    verify(harness.noticeService.cancel(noticeId)).called(1);
  });

  screenTest('the notice of the rest has its own id, apart from the one of wger', (tester) async {
    await openOnStrengthPage(tester);
    await harness.checkSet(tester, s1);

    harness.goBackground(tester);
    await tester.pump();

    final noticeId =
        verify(
              harness.noticeService.schedule(
                captureAny,
                any,
                title: anyNamed('title'),
                body: anyNamed('body'),
              ),
            ).captured.single
            as int;
    // 1 is the id the workout notification of wger shows and cancels
    expect(noticeId, isNot(1));
  });

  screenTest('leaving gym mode with a rest running cancels the pending notice', (tester) async {
    await openOnStrengthPage(tester);
    await harness.checkSet(tester, s1);
    harness.goBackground(tester);
    await tester.pump();
    final noticeId =
        verify(
              harness.noticeService.schedule(
                captureAny,
                any,
                title: anyNamed('title'),
                body: anyNamed('body'),
              ),
            ).captured.single
            as int;
    verifyNever(harness.noticeService.cancel(any));

    harness.container(tester).read(gymModeVisibleProvider.notifier).set(false);
    await tester.pump();

    verify(harness.noticeService.cancel(noticeId)).called(1);
  });

  screenTest('no notice and no vibration with the alert option off', (tester) async {
    final haptics = harness.installHaptics(tester);
    await tester.runAsync(
      () => PreferenceHelper.asyncPref.setBool(PREFS_ALERT_COUNTDOWN, false),
    );
    await openOnStrengthPage(tester);

    await harness.checkSet(tester, s1);
    await tester.pump(const Duration(seconds: 90));
    expect(haptics, isEmpty);

    await harness.checkSet(tester, s2);
    harness.goBackground(tester);
    await tester.pump();
    verifyNever(
      harness.noticeService.schedule(any, any, title: anyNamed('title'), body: anyNamed('body')),
    );
  });
}
