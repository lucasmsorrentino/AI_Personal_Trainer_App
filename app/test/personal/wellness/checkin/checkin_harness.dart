/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/features/account/providers/user_profile_repository.dart';
import 'package:wger/features/exercises/providers/exercise_repository.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/notifications/workout_notification_service.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/features/routines/providers/routines_repository.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/features/routines/providers/workout_session_repository.dart';
import 'package:wger/features/routines/screens/gym_mode.dart';
import 'package:wger/features/trophies/providers/trophy_repository.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/wellness/checkin/checkin_providers.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';
import 'package:wger/personal/wellness/data/wellness_repository.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';

import '../../../../test_data/routines.dart';
import '../../workout/hooks/gym_mode_harness.dart';

/// One call of `saveCheckIn`
class SavedCheckIn {
  final CheckIn checkIn;
  final DateTime at;
  final int routineId;
  final int dayId;

  SavedCheckIn(this.checkIn, this.at, this.routineId, this.dayId);
}

/// The wellness repository at the edge of the check-in: writes down what it is
/// asked to save, or fails when told to.
class FakeWellnessRepository extends Fake implements WellnessRepository {
  final saved = <SavedCheckIn>[];

  /// When not null, the next saves throw it
  Object? failWith;

  /// When not null, the next save waits for it before recording, so a test
  /// can change things while the repository is still writing
  Completer<void>? holdNextSave;

  @override
  Future<void> saveCheckIn(
    CheckIn checkIn, {
    required DateTime at,
    required int routineId,
    required int dayId,
  }) async {
    if (failWith != null) {
      throw failWith!;
    }
    final hold = holdNextSave;
    if (hold != null) {
      await hold.future;
    }
    saved.add(SavedCheckIn(checkIn, at, routineId, dayId));
  }
}

/// The network status under the test's control: online until the test takes
/// it offline, probing nothing.
class HarnessNetworkStatus extends NetworkStatus {
  HarnessNetworkStatus(this.online);

  bool online;

  @override
  bool build() => online;

  // The fake makes no request, so the timeout has nothing to apply to.
  @override
  Future<bool> check({Duration timeout = Duration.zero, bool optimistic = false}) async {
    state = online;
    return online;
  }

  /// Takes whoever reads the status from now on offline
  void goOffline() {
    online = false;
    state = false;
  }
}

/// The gym mode screen of the wger harness, on its start page, with the
/// wellness repository doubled and the language of the screen chosen.
class CheckInHarness extends GymModeHarness {
  final wellness = FakeWellnessRepository();
  final networkStatus = HarnessNetworkStatus(true);
  final Locale locale;
  final _navigator = GlobalKey<NavigatorState>();

  CheckInHarness({this.locale = const Locale('pt')});

  @override
  Widget render(WorkoutHooks hooks) => ProviderScope(
    overrides: [
      workoutHooksProvider.overrideWithValue(hooks),
      wellnessRepositoryProvider.overrideWith((ref) async => wellness),
      networkStatusProvider.overrideWith(() => networkStatus),
      routinesRepositoryProvider.overrideWithValue(routinesRepo),
      exerciseRepositoryProvider.overrideWithValue(exerciseRepo),
      workoutSessionRepositoryProvider.overrideWithValue(sessionRepo),
      workoutLogRepositoryProvider.overrideWithValue(logRepo),
      userProfileRepositoryProvider.overrideWithValue(userProfileRepo),
      workoutNotificationServiceProvider.overrideWithValue(notificationService),
      trophyRepositoryProvider.overrideWithValue(trophyRepo),
      routineRepetitionUnitProvider.overrideWith(
        (ref) => Stream<List<RepetitionUnit>>.value(testRepetitionUnits),
      ),
      routineWeightUnitProvider.overrideWith(
        (ref) => Stream<List<WeightUnit>>.value(testWeightUnits),
      ),
    ],
    child: MaterialApp(
      locale: locale,
      localizationsDelegates: appLocalizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      navigatorKey: _navigator,
      home: TextButton(
        onPressed: () => _navigator.currentState!.push(
          MaterialPageRoute<void>(
            settings: const RouteSettings(arguments: GymModeArguments(1, 1, 1)),
            builder: (_) => const GymModeScreen(),
          ),
        ),
        child: const SizedBox(),
      ),
    ),
  );

  /// A tall screen, so the opened card shows whole
  void tallScreen(WidgetTester tester) {
    tester.view.physicalSize = const Size(1000, 3000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
  }
}
