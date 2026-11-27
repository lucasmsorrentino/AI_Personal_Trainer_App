/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/features/account/providers/user_profile_repository.dart';
import 'package:wger/features/exercises/providers/exercise_repository.dart';
import 'package:wger/features/exercises/providers/exercises_notifier.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/notifications/workout_notification_service.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/features/routines/providers/routines_repository.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/features/routines/providers/workout_session_repository.dart';
import 'package:wger/features/routines/screens/gym_mode.dart';
import 'package:wger/features/routines/widgets/gym_mode/log_page.dart';
import 'package:wger/features/trophies/providers/trophy_repository.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';

import '../../../../test_data/exercises.dart';
import '../../../../test_data/routines.dart';
import '../../../helpers/fake_connectivity.dart';
import 'gym_mode_iteration_test.mocks.dart';

/// The third turn of the test routine's gym sequence: day 1 (chest and
/// shoulders) carries a heavier bench than the first turn, so a page opened
/// in iteration 3 reads its own target.
Routine _routineWithTurnThree() {
  final base = getTestRoutine();
  final benchPress = getTestExercises().first;
  final dayOne = base.days.first;
  SetConfigData set(num weight, String textRepr) => SetConfigData(
    exerciseId: benchPress.id,
    exercise: benchPress,
    slotEntryId: 1,
    nrOfSets: 3,
    repetitions: 3,
    repetitionsUnit: testRepetitionUnit1,
    weight: weight,
    weightUnit: testWeightUnit1,
    restTime: 120,
    rir: 1.5,
    rpe: 8,
    textRepr: textRepr,
  );
  final slot = SlotData(
    comment: 'Make sure to warm up',
    isSuperset: false,
    exerciseIds: [benchPress.id],
    setConfigs: [set(105, '3x105kg')],
  );
  // One turn serves both sequences, like the server's single row does
  final turnThree = DayData(
    iteration: 3,
    date: DateTime(2024, 11, 15),
    label: '',
    day: dayOne,
    slots: [slot],
  );
  return base.copyWith(
    dayData: [...base.dayData, turnThree],
    dayDataGym: [...base.dayDataGym, turnThree],
  );
}

@GenerateMocks([
  WorkoutSessionRepository,
  ExerciseRepository,
  RoutinesRepository,
  TrophyRepository,
  WorkoutLogRepository,
  UserProfileRepository,
  WorkoutNotificationService,
])
void main() {
  installFakeConnectivity();

  final key = GlobalKey<NavigatorState>();

  testWidgets('the gym mode opened in turn three logs iteration three with its target', (
    tester,
  ) async {
    final routine = _routineWithTurnThree();
    final mockSessionRepo = MockWorkoutSessionRepository();
    final mockExerciseRepo = MockExerciseRepository();
    final mockRoutinesRepo = MockRoutinesRepository();
    final mockLogRepo = MockWorkoutLogRepository();
    final mockUserProfileRepo = MockUserProfileRepository();
    final mockTrophyRepo = MockTrophyRepository();
    final mockNotificationService = MockWorkoutNotificationService();

    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    when(mockNotificationService.supportsControls).thenReturn(true);
    when(mockNotificationService.requestPermissions(any)).thenAnswer((_) async {});
    when(mockUserProfileRepo.watchDrift()).thenAnswer((_) => Stream.value(null));
    when(mockSessionRepo.watchAllDrift()).thenAnswer((_) => Stream.value(routine.sessions));
    when(
      mockExerciseRepo.watchAllDrift(),
    ).thenAnswer((_) => Stream.value(ExerciseState(getTestExercises())));
    when(mockRoutinesRepo.watchAllDrift()).thenAnswer((_) => Stream.value([routine]));
    when(
      mockRoutinesRepo.fetchAndSetRoutineFullServer(any),
    ).thenAnswer((_) async => routine);
    when(
      mockLogRepo.watchLogsByExerciseDrift(
        routineId: anyNamed('routineId'),
        exerciseId: anyNamed('exerciseId'),
      ),
    ).thenAnswer((invocation) {
      final exerciseId = invocation.namedArguments[#exerciseId] as int;
      return Stream.value(routine.filterLogsByExercise(exerciseId));
    });
    when(mockTrophyRepo.fetchTrophies(language: anyNamed('language'))).thenAnswer((_) async => []);
    when(
      mockTrophyRepo.fetchProgression(
        filterQuery: anyNamed('filterQuery'),
        language: anyNamed('language'),
      ),
    ).thenAnswer((_) async => []);
    when(
      mockTrophyRepo.fetchUserTrophies(
        filterQuery: anyNamed('filterQuery'),
        language: anyNamed('language'),
      ),
    ).thenAnswer((_) async => []);
    when(mockLogRepo.addLocalDrift(any, dayId: anyNamed('dayId'))).thenAnswer(
      (invocation) async => invocation.positionalArguments.first as Log,
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          networkStatusProvider.overrideWithValue(true),
          routinesRepositoryProvider.overrideWithValue(mockRoutinesRepo),
          exerciseRepositoryProvider.overrideWithValue(mockExerciseRepo),
          workoutSessionRepositoryProvider.overrideWithValue(mockSessionRepo),
          workoutLogRepositoryProvider.overrideWithValue(mockLogRepo),
          userProfileRepositoryProvider.overrideWithValue(mockUserProfileRepo),
          workoutNotificationServiceProvider.overrideWithValue(mockNotificationService),
          trophyRepositoryProvider.overrideWithValue(mockTrophyRepo),
          routineRepetitionUnitProvider.overrideWith(
            (ref) => Stream<List<RepetitionUnit>>.value(testRepetitionUnits),
          ),
          routineWeightUnitProvider.overrideWith(
            (ref) => Stream<List<WeightUnit>>.value(testWeightUnits),
          ),
        ],
        child: MaterialApp(
          locale: const Locale('en'),
          localizationsDelegates: appLocalizationsDelegates,
          supportedLocales: AppLocalizations.supportedLocales,
          navigatorKey: key,
          home: TextButton(
            // The sequence hands the turn over as the iteration (T-169); this
            // guards the wger behaviour it relies on: the target and the log
            // of a workout opened in an iteration other than 1.
            onPressed: () => key.currentState!.push(
              MaterialPageRoute<void>(
                settings: const RouteSettings(arguments: GymModeArguments(1, 1, 3)),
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

    // The first log page: start -> exercise overview -> the first set
    tester.widget<PageView>(find.byType(PageView)).controller!.jumpToPage(2);
    await tester.pumpAndSettle();

    expect(find.byType(LogPage), findsOneWidget);
    // The target of iteration 3, not the one of the first turn
    expect(find.text('3x105kg'), findsOneWidget);
    expect(find.text('3x100kg'), findsNothing);

    await tester.tap(find.byKey(const ValueKey('save-log-button')));
    await tester.pumpAndSettle();

    final captured = verify(
      mockLogRepo.addLocalDrift(captureAny, dayId: captureAnyNamed('dayId')),
    ).captured;
    final saved = captured[0] as Log;
    expect(saved.iteration, 3);
    expect(saved.routineId, 1);
    expect(saved.slotEntryId, 1);
    // The planned values of iteration 3 seeded the draft
    expect(saved.repetitions, 3);
    expect(saved.weight, 105);
    expect(captured[1], 1);
  });
}
