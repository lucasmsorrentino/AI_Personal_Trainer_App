/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/features/account/providers/user_profile_repository.dart';
import 'package:wger/features/exercises/providers/exercise_repository.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/notifications/workout_notification_service.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/features/routines/providers/routines_repository.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/features/routines/providers/workout_session_repository.dart';
import 'package:wger/features/routines/screens/gym_mode.dart';
import 'package:wger/features/trophies/providers/trophy_repository.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/workout/installed_hooks.dart';
import 'package:wger/personal/workout/version/version_hooks.dart';

import '../../../../test_data/exercises.dart';
import '../../../../test_data/routines.dart';
import '../hooks/gym_mode_harness.dart';

/// The routine of the version tests: day 1 has exercise 1 `[curta]`,
/// exercise 2 `[média]`, exercise 3 `[completa]` and exercise 4 without a
/// version marker (slot entry ids 11, 21, 31 and 41); day 2 has a single
/// `[completa]` entry (exercise 5, slot entry id 51). [comments] replaces
/// day 1 comments by slot entry id; [exerciseIndexes] replaces, by slot entry
/// id, which of the test exercises the entry holds (the default is the
/// exercise listed above), so two entries can share one exercise.
Routine versionTestRoutine({
  Map<int, String> comments = const {},
  Map<int, int> exerciseIndexes = const {},
}) {
  final exercises = getTestExercises();

  SlotData slot(int slotEntryId, int defaultExerciseIndex, String comment) {
    final exercise = exercises[exerciseIndexes[slotEntryId] ?? defaultExerciseIndex];
    return SlotData(
      comment: '',
      isSuperset: false,
      exerciseIds: [exercise.id],
      setConfigs: [
        SetConfigData(
          exerciseId: exercise.id,
          exercise: exercise,
          slotEntryId: slotEntryId,
          nrOfSets: 1,
          repetitions: 3,
          restTime: null,
          textRepr: '3x80kg',
          comment: comments[slotEntryId] ?? comment,
        ),
      ],
    );
  }

  final dayOne = Day(id: 1, routineId: 1, name: 'dia 1', description: 'versões');
  final dayTwo = Day(id: 2, routineId: 1, name: 'dia 2', description: 'outra versão');

  DayData dayData(Day day, List<SlotData> slots) => DayData(
    iteration: 1,
    date: DateTime(2026, 11, 18),
    label: '',
    day: day,
    slots: slots,
  );

  final firstDay = dayData(dayOne, [
    slot(11, 0, '[curta] Abre o treino'),
    slot(21, 1, '[média]'),
    slot(31, 2, '[completa]'),
    slot(41, 3, ''),
  ]);
  final secondDay = dayData(dayTwo, [slot(51, 4, '[completa]')]);

  return Routine(
    id: 1,
    name: 'versões do dia',
    created: DateTime(2026, 11, 1),
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 1),
    days: [dayOne, dayTwo],
    dayData: [firstDay, secondDay],
    dayDataGym: [firstDay, secondDay],
    isHydrated: true,
  );
}

/// The gym mode of wger with [VersionHooks] installed, over the stubs of
/// `gym_mode_harness.dart`, in Portuguese, on a container the test keeps.
///
/// The routine gym mode opens is [VersionHarness.routine]; replace it before
/// [VersionHarness.open]. The preferences store is the one the harness
/// constructor installs, so every [open] of a test sees what the earlier ones
/// stored — like the same device.
class VersionHarness extends GymModeHarness {
  Routine routine = versionTestRoutine();

  VersionHarness() {
    when(routinesRepo.watchAllDrift()).thenAnswer((_) => Stream.value([routine]));
    when(routinesRepo.fetchAndSetRoutineFullServer(any)).thenAnswer((_) async => routine);
  }

  /// Opens gym mode on [dayId] of the routine. Without [container] it is one
  /// app start; with it, a reopening within the same app process.
  Future<ProviderContainer> openDay(
    WidgetTester tester, {
    int dayId = 1,
    ProviderContainer? container,
  }) async {
    final opened =
        container ??
        ProviderContainer(
          overrides: [
            workoutHooksProvider.overrideWith(VersionHooks.new),
            networkStatusProvider.overrideWithValue(true),
            routinesRepositoryProvider.overrideWithValue(routinesRepo),
            exerciseRepositoryProvider.overrideWithValue(exerciseRepo),
            workoutSessionRepositoryProvider.overrideWithValue(sessionRepo),
            workoutLogRepositoryProvider.overrideWithValue(logRepo),
            userProfileRepositoryProvider.overrideWithValue(userProfileRepo),
            workoutNotificationServiceProvider.overrideWithValue(notificationService),
            trophyRepositoryProvider.overrideWithValue(trophyRepo),
            routineRepetitionUnitProvider.overrideWith((ref) => Stream.value(testRepetitionUnits)),
            routineWeightUnitProvider.overrideWith((ref) => Stream.value(testWeightUnits)),
          ],
        );
    final navigator = GlobalKey<NavigatorState>();

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: opened,
        child: MaterialApp(
          locale: const Locale('pt'),
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          navigatorKey: navigator,
          home: TextButton(
            onPressed: () => navigator.currentState!.push(
              MaterialPageRoute<void>(
                settings: RouteSettings(arguments: GymModeArguments(1, dayId, 1)),
                builder: (_) => const GymModeScreen(),
              ),
            ),
            child: const SizedBox(),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(TextButton));
    await tester.pumpAndSettle();
    return opened;
  }
}
