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
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/session.dart';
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
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/installed_hooks.dart';

import '../../../../test_data/exercises.dart';
import '../../../../test_data/routines.dart';
import '../../../helpers/fake_connectivity.dart';
import 'gym_mode_harness.mocks.dart';

/// The gym mode screen of wger with its repositories doubled, as the wger
/// tests in `test/features/routines/screens/gym_mode_test.dart` mount it, and
/// the given workout hooks installed.
@GenerateMocks([
  WorkoutSessionRepository,
  ExerciseRepository,
  RoutinesRepository,
  TrophyRepository,
  WorkoutLogRepository,
  UserProfileRepository,
  WorkoutNotificationService,
])
class GymModeHarness {
  final testRoutine = getTestRoutine();
  final sessionRepo = MockWorkoutSessionRepository();
  final exerciseRepo = MockExerciseRepository();
  final routinesRepo = MockRoutinesRepository();
  final trophyRepo = MockTrophyRepository();
  final logRepo = MockWorkoutLogRepository();
  final userProfileRepo = MockUserProfileRepository();
  final notificationService = MockWorkoutNotificationService();
  final _navigator = GlobalKey<NavigatorState>();

  /// Call once in `main` of the test file
  static void setUpAll() => installFakeConnectivity();

  GymModeHarness() {
    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    when(notificationService.supportsControls).thenReturn(true);
    when(notificationService.requestPermissions(any)).thenAnswer((_) async {});
    when(userProfileRepo.watchDrift()).thenAnswer((_) => Stream.value(null));
    when(sessionRepo.watchAllDrift()).thenAnswer(
      (_) => Stream<List<WorkoutSession>>.multi((c) => c.add(testRoutine.sessions)),
    );
    when(
      sessionRepo.addLocalDrift(any),
    ).thenAnswer((inv) async => inv.positionalArguments.first as WorkoutSession);
    when(
      exerciseRepo.watchAllDrift(),
    ).thenAnswer((_) => Stream.value(ExerciseState(getTestExercises())));
    when(routinesRepo.watchAllDrift()).thenAnswer((_) => Stream.value([testRoutine]));
    when(routinesRepo.fetchAndSetRoutineFullServer(any)).thenAnswer((_) async => testRoutine);
    when(
      logRepo.watchLogsByExerciseDrift(
        routineId: anyNamed('routineId'),
        exerciseId: anyNamed('exerciseId'),
      ),
    ).thenAnswer((inv) {
      final exerciseId = inv.namedArguments[#exerciseId] as int;
      return Stream.value(testRoutine.filterLogsByExercise(exerciseId));
    });
    when(trophyRepo.fetchTrophies(language: anyNamed('language'))).thenAnswer((_) async => []);
    when(
      trophyRepo.fetchProgression(
        filterQuery: anyNamed('filterQuery'),
        language: anyNamed('language'),
      ),
    ).thenAnswer((_) async => []);
    when(
      trophyRepo.fetchUserTrophies(
        filterQuery: anyNamed('filterQuery'),
        language: anyNamed('language'),
      ),
    ).thenAnswer((_) async => []);
  }

  Widget render(WorkoutHooks hooks) => ProviderScope(
    overrides: [
      workoutHooksProvider.overrideWithValue(hooks),
      networkStatusProvider.overrideWithValue(true),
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
      locale: const Locale('en'),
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

  /// Opens gym mode for day 1 of the test routine, on the start page
  Future<void> open(WidgetTester tester, WorkoutHooks hooks) async {
    await tester.pumpWidget(render(hooks));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(TextButton));
    await tester.pumpAndSettle();
  }

  /// The pager of the gym mode
  PageView pageView(WidgetTester tester) => tester.widget<PageView>(find.byType(PageView));

  /// Shows the page at [index]
  Future<void> jumpTo(WidgetTester tester, int index) async {
    pageView(tester).controller!.jumpToPage(index);
    await tester.pumpAndSettle();
  }
}
