/*
 * This file is part of wger Workout Manager <https://github.com/wger-project>.
 * Copyright (c)  2026 wger Team
 *
 * wger Workout Manager is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart' as riverpod;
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
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/features/routines/providers/routines_repository.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';
import 'package:wger/features/routines/providers/workout_session_repository.dart';
import 'package:wger/features/routines/screens/gym_mode.dart';
import 'package:wger/features/routines/screens/routine_screen.dart';
import 'package:wger/features/routines/widgets/gym_mode/session_page.dart';
import 'package:wger/features/routines/widgets/gym_mode/summary.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';

import '../../../../../test_data/exercises.dart';
import '../../../../../test_data/routines.dart';
import '../../../../helpers/fake_connectivity.dart';
import 'gym_mode_test.mocks.dart';

@GenerateMocks([
  WorkoutSessionRepository,
  ExerciseRepository,
  RoutinesRepository,
  WorkoutLogRepository,
  UserProfileRepository,
  WorkoutNotificationService,
])
void main() {
  installFakeConnectivity();

  final key = GlobalKey<NavigatorState>();

  final testRoutine = getTestRoutine();
  final testExercises = getTestExercises();

  final mockSessionRepo = MockWorkoutSessionRepository();
  final mockExerciseRepo = MockExerciseRepository();
  final mockRoutinesRepo = MockRoutinesRepository();
  final mockLogRepo = MockWorkoutLogRepository();
  final mockUserProfileRepo = MockUserProfileRepository();
  late MockWorkoutNotificationService mockNotificationService;

  setUp(() {
    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    mockNotificationService = MockWorkoutNotificationService();
    when(mockNotificationService.supportsControls).thenReturn(true);
    when(mockNotificationService.requestPermissions(any)).thenAnswer((_) async {});
    when(mockUserProfileRepo.watchDrift()).thenAnswer((_) => Stream.value(null));
    when(mockSessionRepo.watchAllDrift()).thenAnswer(
      (_) => Stream<List<WorkoutSession>>.multi((controller) {
        controller.add(testRoutine.sessions);
      }),
    );
    when(
      mockExerciseRepo.watchAllDrift(),
    ).thenAnswer((_) => Stream.value(ExerciseState(testExercises)));

    // Drift the test routine in via the routines repository, the real
    // [RoutinesRiverpod] picks it up and exposes it through state.
    when(
      mockRoutinesRepo.watchAllDrift(),
    ).thenAnswer((_) => Stream.value([testRoutine]));
    when(
      mockRoutinesRepo.fetchAndSetRoutineFullServer(any),
    ).thenAnswer((_) async => testRoutine);

    when(
      mockLogRepo.watchLogsByExerciseDrift(
        routineId: anyNamed('routineId'),
        exerciseId: anyNamed('exerciseId'),
      ),
    ).thenAnswer((invocation) {
      final exerciseId = invocation.namedArguments[#exerciseId] as int;
      return Stream.value(testRoutine.filterLogsByExercise(exerciseId));
    });

    // Saving the conclusion creates the session locally (with the test clock
    // there is no session on the day, so the form drafts a new one).
    when(mockSessionRepo.addLocalDrift(any)).thenAnswer(
      (_) async => testRoutine.sessions.first,
    );
    when(mockSessionRepo.editLocalDrift(any)).thenAnswer(
      (_) async => testRoutine.sessions.first,
    );
  });

  Widget renderGymMode({locale = 'en', bool isOnline = true}) {
    return riverpod.ProviderScope(
      overrides: [
        networkStatusProvider.overrideWithValue(isOnline),
        routinesRepositoryProvider.overrideWithValue(mockRoutinesRepo),
        exerciseRepositoryProvider.overrideWithValue(mockExerciseRepo),
        workoutSessionRepositoryProvider.overrideWithValue(mockSessionRepo),
        workoutLogRepositoryProvider.overrideWithValue(mockLogRepo),
        userProfileRepositoryProvider.overrideWithValue(mockUserProfileRepo),
        workoutNotificationServiceProvider.overrideWithValue(mockNotificationService),
        routineRepetitionUnitProvider.overrideWith(
          (ref) => Stream<List<RepetitionUnit>>.value(testRepetitionUnits),
        ),
        routineWeightUnitProvider.overrideWith(
          (ref) => Stream<List<WeightUnit>>.value(testWeightUnits),
        ),
      ],
      child: MaterialApp(
        locale: Locale(locale),
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        navigatorKey: key,
        home: TextButton(
          onPressed: () => key.currentState!.push(
            MaterialPageRoute<void>(
              settings: const RouteSettings(arguments: GymModeArguments(1, 1, 1)),
              builder: (_) => const GymModeScreen(),
            ),
          ),
          child: const SizedBox(),
        ),
        routes: {RoutineScreen.routeName: (ctx) => const RoutineScreen()},
      ),
    );
  }

  testWidgets(
    'saving the workout conclusion shows the summary without waiting for the page animation',
    (WidgetTester tester) async {
      await withClock(Clock.fixed(DateTime(2025, 3, 29, 14, 33)), () async {
        await tester.pumpWidget(renderGymMode());
        await tester.pumpAndSettle();
        await tester.tap(find.byType(TextButton));
        await tester.pumpAndSettle();

        // Walk straight to the session page through the state (the PageView
        // follows it), the chevron walk is covered by the screens test.
        final container = riverpod.ProviderScope.containerOf(
          tester.element(find.byType(PageView)),
        );
        final notifier = container.read(gymStateProvider.notifier);
        final sessionPage = notifier.state.pages.firstWhere((p) => p.type == PageType.session);
        notifier.setCurrentPage(sessionPage.pageIndex);
        await tester.pumpAndSettle();
        expect(find.byType(SessionPage), findsOneWidget);

        // The "Save" of the conclusion animates the PageView to the summary.
        // The partial pumps below stop inside that animation: onPageChanged
        // fires on the last page, clear() empties the gym state and the
        // PageView shrinks to its three static children while the controller
        // still points at the old summary index. On a device this is the
        // white-screen window of the spike T-044, so the summary has to be
        // brought back into range without any pumpAndSettle rescuing it.
        await tester.tap(find.byKey(const ValueKey('save-button')));
        await tester.pump();
        await tester.pump(const Duration(milliseconds: 100));
        await tester.pump(const Duration(milliseconds: 100));
        // One more frame so the microtask correction renders; a plain pump,
        // never pumpAndSettle — the stuck state does not recover on its own.
        await tester.pump(const Duration(milliseconds: 50));

        expect(find.byType(WorkoutSummary), findsOneWidget);
        expect(find.text('Workout completed'), findsOneWidget);
        final controller = tester.widget<PageView>(find.byType(PageView)).controller!;
        expect(
          controller.page,
          2,
          reason:
              'after clear() the PageView has only three children left, so the '
              'controller has to be back on the summary (the last valid page)',
        );
      });
    },
    semanticsEnabled: false,
  );
}
