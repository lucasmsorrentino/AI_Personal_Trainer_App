/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/mockito.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:wger/core/network/network_provider.dart';
import 'package:wger/core/shared_preferences.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/account/providers/user_profile_repository.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/exercises/providers/exercise_repository.dart';
import 'package:wger/features/exercises/providers/exercises_notifier.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/session.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/notifications/workout_notification_service.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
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
import '../../../helpers/fake_connectivity.dart';
import '../../../helpers/in_memory_drift.dart';
import '../hooks/gym_mode_harness.mocks.dart';

const routineId = 7;
const dayId = 3;
const iteration = 1;

/// Slot entries of the day: squats (three sets, a routine written by hand,
/// without the plan notes), side raises left and right (two sets each,
/// interleaved as wger sends them) and the superset curls + dead lift.
const squatsEntry = 101;
const leftEntry = 201;
const rightEntry = 202;
const curlsEntry = 301;
const deadLiftEntry = 302;

const kg = WeightUnit(id: 1, name: 'kg');
const lb = WeightUnit(id: 2, name: 'lb');
const repetitions = RepetitionUnit(id: 1, name: 'Repetitions');

/// The unit «Seconds» of the server, with the id the plan really carries:
/// 3, written out so a wrong id in the code under test is not copied to
/// the fixture
const seconds = RepetitionUnit(id: 3, name: 'Seconds');

/// Page indexes with one screen per exercise
const squatsPage = 1;
const sideRaisesPage = 2;
const supersetPage = 3;

/// The key of the set [number] of the slot entry [entry]: the key of its log
/// slot page in the gym state of wger
String setKey(int entry, int number) => 'log:$entry:$number';

/// The tooltip of the check of a set whose write landed: not «Marcar a
/// série» (nothing stored yet), not «Salvar» (a stored set with a change
/// whose write is still out)
const doneTip = 'Série feita';

/// The tooltip of the check of the row [key]
String tipOf(WidgetTester tester, String key) =>
    tester.widget<IconButton>(find.byKey(ValueKey('check-$key'))).tooltip!;

SetConfigData _set(
  Exercise exercise,
  int entry, {
  required num reps,
  required num weight,
  required num rir,
  String comment = '',
}) => SetConfigData(
  exerciseId: exercise.id,
  exercise: exercise,
  slotEntryId: entry,
  nrOfSets: 1,
  repetitions: reps,
  repetitionsUnitId: repetitions.id,
  repetitionsUnit: repetitions,
  weight: weight,
  weightUnitId: kg.id,
  weightUnit: kg,
  rir: rir,
  comment: comment,
  textRepr: '$reps × $weight kg',
);

/// The routine of the tests, built here so the shared fixture stays as it is
Routine buildRoutine() {
  final day = Day(id: dayId, routineId: routineId, name: 'Pernas e braços');
  const sideComment = '[média] Devagar na descida';

  List<SlotData> slots() => [
    SlotData(
      exerciseIds: [testSquats.id],
      setConfigs: [
        for (var i = 0; i < 3; i++) _set(testSquats, squatsEntry, reps: 10, weight: 20, rir: 2),
      ],
    ),
    SlotData(
      exerciseIds: [testSideRaises.id],
      setConfigs: [
        for (var i = 0; i < 2; i++) ...[
          _set(
            testSideRaises,
            leftEntry,
            reps: 12,
            weight: 6,
            rir: 1,
            comment: 'Esquerda · $sideComment',
          ),
          _set(
            testSideRaises,
            rightEntry,
            reps: 12,
            weight: 6,
            rir: 1,
            comment: 'Direita · $sideComment',
          ),
        ],
      ],
    ),
    SlotData(
      isSuperset: true,
      exerciseIds: [testCurls.id, testDeadLift.id],
      setConfigs: [
        for (var i = 0; i < 2; i++) ...[
          _set(testCurls, curlsEntry, reps: 8, weight: 12, rir: 2),
          _set(testDeadLift, deadLiftEntry, reps: 5, weight: 60, rir: 3),
        ],
      ],
    ),
  ];

  DayData dayData() =>
      DayData(iteration: iteration, date: DateTime(2026, 11, 18), day: day, slots: slots());

  return Routine(
    id: routineId,
    created: DateTime(2026, 11, 1),
    name: 'Rotina de teste',
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 31),
    days: [day],
    dayData: [dayData()],
    dayDataGym: [dayData()],
    isHydrated: true,
  );
}

/// The whole gym mode of wger with the given hooks: the real gym state, the
/// real log repository over an in-memory database, the other repositories
/// doubled as in `test/features/routines/screens/gym_mode_test.dart`.
class ExercisePageHarness {
  ExercisePageHarness(this.db, {WorkoutLogRepository? logRepository})
    : routine = buildRoutine(),
      logRepo = logRepository ?? WorkoutLogRepository(db) {
    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    when(notificationService.supportsControls).thenReturn(true);
    when(notificationService.requestPermissions(any)).thenAnswer((_) async {});
    when(userProfileRepo.watchDrift()).thenAnswer((_) => Stream.value(null));
    when(sessionRepo.watchAllDrift()).thenAnswer(
      (_) => Stream<List<WorkoutSession>>.multi((c) => c.add(const [])),
    );
    when(
      exerciseRepo.watchAllDrift(),
    ).thenAnswer((_) => Stream.value(ExerciseState(getTestExercises())));
    when(routinesRepo.watchAllDrift()).thenAnswer((_) => Stream.value([routine]));
    when(routinesRepo.fetchAndSetRoutineFullServer(any)).thenAnswer((_) async => routine);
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

  final DriftPowersyncDatabase db;

  /// The routine gym mode opens: the one of this harness by default; the
  /// harnesses of the rest, of the timer and of the wiring bring their own
  /// right after the constructor, before [openGym] — the doubled repository
  /// answers with it only when the app asks
  Routine routine;

  /// The weight units the server list returns: `kg` and `lb`; the tests of the
  /// text load (RF-20) add the unit `texto` to it
  List<WeightUnit> weightUnits = const [kg, lb];

  /// The repetition units the server list returns: `Repetitions` and
  /// `Seconds`; a test with another id of a unit adds it here
  List<RepetitionUnit> repetitionUnits = const [repetitions, seconds];
  final sessionRepo = MockWorkoutSessionRepository();
  final exerciseRepo = MockExerciseRepository();
  final routinesRepo = MockRoutinesRepository();
  final trophyRepo = MockTrophyRepository();
  final userProfileRepo = MockUserProfileRepository();
  final notificationService = MockWorkoutNotificationService();

  /// The log repository of the app: the real one over the in-memory
  /// database, unless a test brings its own (one that holds a write back,
  /// for instance)
  final WorkoutLogRepository logRepo;

  /// Call once in `main` of the test file
  static void setUpAll() => installFakeConnectivity();

  /// A fresh database with the units of the server
  static Future<DriftPowersyncDatabase> openDatabase() async {
    final db = await openTestDatabase();
    for (final unit in [repetitions, seconds]) {
      await db
          .into(db.routineRepetitionUnitTable)
          .insert(RoutineRepetitionUnitTableCompanion.insert(id: unit.id, name: unit.name));
    }
    for (final unit in [kg, lb]) {
      await db
          .into(db.routineWeightUnitTable)
          .insert(RoutineWeightUnitTableCompanion.insert(id: unit.id, name: unit.name));
    }
    return db;
  }

  /// Turns on «valores da última série» of the gym mode options
  Future<void> setStickySetValues(bool value) =>
      PreferenceHelper.asyncPref.setBool(PREFS_STICKY_SET_VALUES, value);

  final _navigator = GlobalKey<NavigatorState>();

  /// A log repository whose reads of the sets of an exercise are [reads]:
  /// a read that never ends or that fails. Nothing is written.
  WorkoutLogRepository logReads(Stream<List<Log>> Function() reads) {
    final repo = MockWorkoutLogRepository();
    when(
      repo.watchLogsByExerciseDrift(
        routineId: anyNamed('routineId'),
        exerciseId: anyNamed('exerciseId'),
        since: anyNamed('since'),
      ),
    ).thenAnswer((_) => reads());
    when(repo.getLatestLogByExercise(any)).thenAnswer((_) async => null);
    when(repo.getLogsByIds(any)).thenAnswer((_) async => const []);
    return repo;
  }

  Widget _render({
    WorkoutHooks Function(Ref ref)? hooks,
    WorkoutLogRepository? logRepository,
    List<Override> extraOverrides = const [],
  }) => ProviderScope(
    overrides: [
      if (hooks != null) workoutHooksProvider.overrideWith((ref) => hooks(ref)),
      networkStatusProvider.overrideWithValue(true),
      routinesRepositoryProvider.overrideWithValue(routinesRepo),
      exerciseRepositoryProvider.overrideWithValue(exerciseRepo),
      workoutSessionRepositoryProvider.overrideWithValue(sessionRepo),
      workoutLogRepositoryProvider.overrideWithValue(logRepository ?? logRepo),
      userProfileRepositoryProvider.overrideWithValue(userProfileRepo),
      workoutNotificationServiceProvider.overrideWithValue(notificationService),
      trophyRepositoryProvider.overrideWithValue(trophyRepo),
      routineRepetitionUnitProvider.overrideWith(
        (ref) => Stream<List<RepetitionUnit>>.value(repetitionUnits),
      ),
      routineWeightUnitProvider.overrideWith((ref) => Stream.value(weightUnits)),
      ...extraOverrides,
    ],
    child: MaterialApp(
      locale: const Locale('pt', 'BR'),
      localizationsDelegates: appLocalizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      navigatorKey: _navigator,
      home: TextButton(
        onPressed: () => _navigator.currentState!.push(
          MaterialPageRoute<void>(
            settings: const RouteSettings(arguments: GymModeArguments(routineId, dayId, iteration)),
            builder: (_) => const GymModeScreen(),
          ),
        ),
        child: const SizedBox(),
      ),
    ),
  );

  /// Opens gym mode for the day, in a fresh app: a [ProviderScope] of its
  /// own, as after the app was closed. The database and the stored
  /// preferences stay. [hooks] builds the hooks the assembly mounts, with
  /// the container of the scope — the rest listens to it —, and being null
  /// keeps the hooks the app installs (the wiring test). [logRepository]
  /// replaces the reads of the sets. [extraOverrides] mounts what only one
  /// assembly has: the notice service of the rest, the wellness repository
  /// of the wiring test.
  Future<void> openGym(
    WidgetTester tester, {
    WorkoutHooks Function(Ref ref)? hooks,
    WorkoutLogRepository? logRepository,
    List<Override> extraOverrides = const [],
  }) async {
    tester.view.physicalSize = const Size(1080, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(
      _render(hooks: hooks, logRepository: logRepository, extraOverrides: extraOverrides),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(TextButton));
    await tester.pumpAndSettle();
  }

  /// Opens gym mode with [hooks] mounted: the case of the tests of this
  /// harness
  Future<void> open(
    WidgetTester tester,
    WorkoutHooks hooks, {
    WorkoutLogRepository? logRepository,
  }) => openGym(tester, hooks: (_) => hooks, logRepository: logRepository);

  /// The gym state of the app on screen
  GymModeState gymState(WidgetTester tester) => container(tester).read(gymStateProvider);

  ProviderContainer container(WidgetTester tester) =>
      ProviderScope.containerOf(tester.element(find.byType(PageView)));

  /// Shows the page at [index]
  Future<void> jumpTo(WidgetTester tester, int index) async {
    tester.widget<PageView>(find.byType(PageView)).controller!.jumpToPage(index);
    await tester.pumpAndSettle();
  }

  /// Waits until [condition] holds, so a read of the database after it
  /// cannot arrive before the write did: the writes of the app answer in
  /// real time, so [condition] is asked again after every turn of the real
  /// event loop, and the pumps in between only draw the frames the write
  /// scheduled — the clock of the test, and with it a running rest, does not
  /// move. Fails with [what] when [timeout] runs out first.
  Future<void> waitUntil(
    WidgetTester tester,
    bool Function() condition, {
    required String what,
    Duration timeout = const Duration(seconds: 10),
  }) async {
    final deadline = DateTime.now().add(timeout);
    await tester.pump();
    while (!condition()) {
      if (DateTime.now().isAfter(deadline)) {
        fail('Timed out after ${timeout.inSeconds} s waiting for $what');
      }
      // One turn of the real event loop: the time the write needs to answer
      await tester.runAsync(() => Future<void>(() {}));
      await tester.pump();
    }
  }

  /// The sets stored for the exercise, oldest first, read back from the
  /// database
  Future<List<Log>> storedLogs(WidgetTester tester, int exerciseId) async {
    final logs = await tester.runAsync(
      () => logRepo.watchLogsByExerciseDrift(exerciseId: exerciseId).first,
    );
    return logs!.reversed.toList();
  }

  /// Stores a set of an earlier workout
  Future<void> addEarlierLog(
    WidgetTester tester, {
    required int exerciseId,
    required DateTime date,
    required num reps,
    required num weight,
    num? rir,
  }) async {
    final log = Log(
      exerciseId: exerciseId,
      routineId: routineId,
      iteration: iteration,
      slotEntryId: squatsEntry,
      repetitions: reps,
      weight: weight,
      rir: rir,
      date: date,
    );
    await tester.runAsync(() => db.into(db.workoutLogTable).insert(log.toCompanion()));
  }
}
