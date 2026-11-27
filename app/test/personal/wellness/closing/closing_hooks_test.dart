/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/mockito.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/session.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/workout_session_repository.dart';
import 'package:wger/features/routines/widgets/forms/session.dart';
import 'package:wger/features/routines/widgets/gym_mode/session_page.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/l10n/localizations_delegates.dart';
import 'package:wger/personal/wellness/checkin/checkin_providers.dart';
import 'package:wger/personal/wellness/closing/closing_hooks.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';
import 'package:wger/personal/wellness/data/wellness_repository.dart';
import 'package:wger/personal/wellness/widgets/pain_input.dart';
import 'package:wger/personal/workout/installed_hooks.dart';

import '../../../../test_data/routines.dart';
import '../../workout/hooks/gym_mode_harness.mocks.dart';

/// One call of `saveClosing`
class SavedClosing {
  final Closing closing;
  final DateTime at;
  final int routineId;
  final int dayId;

  SavedClosing(this.closing, this.at, this.routineId, this.dayId);
}

/// The wellness repository at the edge of the closing: writes down what it is
/// asked to save, or fails when told to.
class FakeWellnessRepository extends Fake implements WellnessRepository {
  final saved = <SavedClosing>[];

  /// When not null, the next saves throw it
  Object? failWith;

  @override
  Future<void> saveClosing(
    Closing closing, {
    required DateTime at,
    required int routineId,
    required int dayId,
  }) async {
    if (failWith != null) {
      throw failWith!;
    }
    saved.add(SavedClosing(closing, at, routineId, dayId));
  }
}

final _now = DateTime(2021, 5, 1, 13, 0);

/// The clock of the day after, when the next workout of the routine is trained
final _day2 = DateTime(2021, 5, 2, 13, 0);

/// When the closing of day 1 was saved (and failed): its own instant, kept
/// by the pending save when another workout is trained in between
final _day1Save = DateTime(2021, 5, 1, 12, 0);

/// A week after the first workout, when the same day of the plan is trained again
final _week2 = DateTime(2021, 5, 8, 13, 0);

/// Later in the first week, a day that has no session of the test routine yet
final _laterThatWeek = DateTime(2021, 5, 4, 13, 0);

void main() {
  late MockWorkoutSessionRepository sessionRepo;
  late FakeWellnessRepository wellness;
  late ProviderContainer container;
  final testRoutine = getTestRoutine();

  setUp(() {
    SharedPreferencesAsyncPlatform.instance = InMemorySharedPreferencesAsync.empty();
    wellness = FakeWellnessRepository();
    sessionRepo = MockWorkoutSessionRepository();
    when(sessionRepo.watchAllDrift()).thenAnswer(
      (_) => Stream<List<WorkoutSession>>.multi((c) => c.add(testRoutine.sessions)),
    );
    when(sessionRepo.editLocalDrift(any)).thenAnswer((_) async => testRoutine.sessions[0]);

    container = ProviderContainer.test(
      overrides: [
        workoutHooksProvider.overrideWithValue(ClosingHooks()),
        workoutSessionRepositoryProvider.overrideWithValue(sessionRepo),
        wellnessRepositoryProvider.overrideWith((ref) async => wellness),
      ],
    );
    final notifier = container.read(gymStateProvider.notifier);
    notifier.state = notifier.state.copyWith(
      showExercisePages: true,
      showTimerPages: true,
      dayId: 1,
      iteration: 1,
      routine: testRoutine,
    );
    notifier.calculatePages();
  });

  /// The session page and, after it, a page to tell that the screen moved on
  Widget renderSessionPage() {
    final pageController = PageController();

    return UncontrolledProviderScope(
      container: container,
      child: MaterialApp(
        locale: const Locale('pt'),
        localizationsDelegates: appLocalizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: PageView(
            controller: pageController,
            children: [
              SessionPage(pageController),
              const Center(child: Text('next page')),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> open(WidgetTester tester) async {
    tester.view.physicalSize = const Size(1000, 3000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();
  }

  /// A phone-sized screen, 390 x 844, with a keyboard of [keyboard] pixels
  Future<void> openOnPhone(WidgetTester tester, {double keyboard = 0}) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    tester.view.viewInsets = FakeViewPadding(bottom: keyboard);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();
  }

  Future<void> chooseEffort(WidgetTester tester, int n) async {
    await tester.tap(find.byKey(ValueKey('closing-effort-$n')));
    await tester.pumpAndSettle();
  }

  /// A pain of intensity 5 in the left knee
  Future<void> reportLeftKneePain(WidgetTester tester) async {
    await tester.ensureVisible(find.text('Com dor'));
    await tester.tap(find.text('Com dor'));
    await tester.pumpAndSettle();
    final card = find.byKey(const ValueKey('pain-0'));
    for (final text in ['5', 'Joelho', 'Esquerdo']) {
      final chip = find.descendant(of: card, matching: find.text(text));
      await tester.ensureVisible(chip);
      await tester.tap(chip);
      await tester.pumpAndSettle();
    }
  }

  /// Whether the chip with [text] in the first pain card is the chosen one
  bool painChipSelected(WidgetTester tester, String text) => tester
      .widget<ChoiceChip>(
        find.descendant(
          of: find.byKey(const ValueKey('pain-0')),
          matching: find.widgetWithText(ChoiceChip, text),
        ),
      )
      .selected;

  /// The pain of [reportLeftKneePain], as the repository must receive it
  void expectLeftKneePain(Closing closing) {
    expect(closing.pains, hasLength(1));
    final pain = closing.pains!.single;
    expect(pain.intensity, 5);
    expect(pain.region, BodyRegion.knee);
    expect(pain.side, BodySide.left);
    expect(pain.note, '');
  }

  Future<void> saveSession(WidgetTester tester) async {
    await tester.tap(find.byKey(const ValueKey('save-button')));
    await tester.pumpAndSettle();
  }

  /// Opens another day of the routine as the next workout
  void openWorkoutDay(int dayId) {
    final notifier = container.read(gymStateProvider.notifier);
    notifier.state = notifier.state.copyWith(dayId: dayId);
    notifier.calculatePages();
  }

  /// The workout of the setup is in progress, as it is when its session is saved
  void markWorkoutInProgress() {
    final notifier = container.read(gymStateProvider.notifier);
    notifier.state = notifier.state.copyWith(isInitialized: true);
  }

  /// The same day of the same routine trained again: the ids do not change,
  /// the workout does (another iteration, or the same one started again)
  void openWorkoutAgain({required int iteration}) {
    final notifier = container.read(gymStateProvider.notifier);
    // The test routine plans only its first iteration: the later one repeats it
    final planned = testRoutine.dayDataGym.where((d) => d.iteration == 1);
    final routine = testRoutine.copyWith(
      dayDataGym: [
        ...planned,
        if (iteration != 1)
          for (final d in planned)
            DayData(
              iteration: iteration,
              date: d.date,
              label: d.label,
              day: d.day,
              slots: d.slots,
            ),
      ],
    );
    notifier.state = notifier.state.copyWith(
      isInitialized: true,
      iteration: iteration,
      workoutStart: clock.now(),
      routine: routine,
    );
    notifier.calculatePages();
  }

  /// Back to the session page, where the closing is answered and saved
  Future<void> backToSessionPage(WidgetTester tester) async {
    tester.widget<PageView>(find.byType(PageView)).controller!.jumpToPage(0);
    await tester.pumpAndSettle();
  }

  bool effortSelected(WidgetTester tester, int n) =>
      tester.widget<ChoiceChip>(find.byKey(ValueKey('closing-effort-$n'))).selected;

  /// A test that runs on the day of the test routine's session, so the page finds it
  void scenario(String name, Future<void> Function(WidgetTester tester) body) =>
      testWidgets(name, (tester) => withClock(Clock.fixed(_now), () => body(tester)));

  scenario('the section shows the effort scale and the pain input above the session form', (
    tester,
  ) async {
    await open(tester);

    expect(find.text('Esforço geral'), findsOneWidget);
    expect(find.text('muito leve'), findsOneWidget);
    expect(find.text('máximo'), findsOneWidget);
    for (var n = 0; n <= 10; n++) {
      expect(find.byKey(ValueKey('closing-effort-$n')), findsOneWidget);
      expect(effortSelected(tester, n), isFalse);
    }
    expect(find.byKey(const ValueKey('closing-effort-11')), findsNothing);
    expect(find.text('Dores depois do treino'), findsOneWidget);
    expect(find.byType(PainInput), findsOneWidget);
    expect(
      tester.getTopLeft(find.byType(PainInput)).dy,
      lessThan(tester.getTopLeft(find.byType(SessionForm)).dy),
    );
  });

  scenario('saving the session saves the closing with effort and pains', (tester) async {
    await open(tester);

    await chooseEffort(tester, 7);
    await reportLeftKneePain(tester);
    await saveSession(tester);

    expect(wellness.saved, hasLength(1));
    final call = wellness.saved.single;
    expect(call.closing.effort, 7);
    expectLeftKneePain(call.closing);
    expect(call.routineId, 1);
    expect(call.dayId, 1);
    expect(call.at, _now);
  });

  scenario('an empty closing saves nothing', (tester) async {
    await open(tester);

    await saveSession(tester);

    expect(wellness.saved, isEmpty);
    verify(sessionRepo.editLocalDrift(any)).called(1);
    expect(find.text('next page'), findsOneWidget);
  });

  scenario('only the effort answered saves only the effort', (tester) async {
    await open(tester);

    await chooseEffort(tester, 0);
    await saveSession(tester);

    expect(wellness.saved, hasLength(1));
    expect(wellness.saved.single.closing.effort, 0);
    expect(wellness.saved.single.closing.pains, isNull);
  });

  scenario('the session is saved and the page moves on when the closing save fails', (
    tester,
  ) async {
    wellness.failWith = StateError('disk full');
    await open(tester);

    await chooseEffort(tester, 7);
    await saveSession(tester);

    verify(sessionRepo.editLocalDrift(any)).called(1);
    expect(find.text('next page'), findsOneWidget);
  });

  scenario('a failed closing save keeps the draft and shows the retry', (tester) async {
    wellness.failWith = StateError('disk full');
    await open(tester);

    await chooseEffort(tester, 7);
    await reportLeftKneePain(tester);
    await saveSession(tester);

    verify(sessionRepo.editLocalDrift(any)).called(1);
    expect(find.text('next page'), findsOneWidget);
    expect(wellness.saved, isEmpty);
    expect(find.text('Não deu para salvar o esforço e as dores. Tente de novo.'), findsOneWidget);
    expect(find.text('Tentar de novo'), findsOneWidget);

    // The workout ends and the answers are still there, waiting for the retry
    container.read(gymStateProvider.notifier).clear();
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();

    expect(effortSelected(tester, 7), isTrue);
    expect(find.byKey(const ValueKey('pain-0')), findsOneWidget);
    expect(painChipSelected(tester, '5'), isTrue);
    expect(painChipSelected(tester, 'Joelho'), isTrue);
    expect(painChipSelected(tester, 'Esquerdo'), isTrue);
  });

  scenario('retrying after a failure stores the closing once and clears the draft', (tester) async {
    wellness.failWith = StateError('disk full');
    await open(tester);

    await chooseEffort(tester, 7);
    await reportLeftKneePain(tester);
    await saveSession(tester);

    wellness.failWith = null;
    expect(find.text('Não deu para salvar o esforço e as dores. Tente de novo.'), findsOneWidget);
    await tester.tap(find.text('Tentar de novo'));
    await tester.pumpAndSettle();

    expect(wellness.saved, hasLength(1));
    final call = wellness.saved.single;
    expect(call.closing.effort, 7);
    expectLeftKneePain(call.closing);
    expect(call.routineId, 1);
    expect(call.dayId, 1);
    expect(call.at, _now);
    expect(find.text('Não deu para salvar o esforço e as dores. Tente de novo.'), findsNothing);

    // The draft is gone: the answers do not come back on the next save
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();

    expect(effortSelected(tester, 7), isFalse);
    await saveSession(tester);
    expect(wellness.saved, hasLength(1));
  });

  scenario('a pending closing is not saved into another workout day', (tester) async {
    wellness.failWith = StateError('disk full');
    await open(tester);

    await chooseEffort(tester, 7);
    await saveSession(tester);

    // The notice is dismissed by hand: the pending closing stays behind
    // without its retry button
    await tester.fling(find.byType(SnackBar), const Offset(0, 400), 1000);
    await tester.pumpAndSettle();
    expect(find.byType(SnackBar), findsNothing);

    // The workout ends and another day of the routine is trained, with the
    // repository back
    container.read(gymStateProvider.notifier).clear();
    openWorkoutDay(2);
    wellness.failWith = null;
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();

    // The new day starts clean: the answers of the day that failed are not
    // this day's closing
    expect(effortSelected(tester, 7), isFalse);
    await saveSession(tester);

    verify(sessionRepo.editLocalDrift(any)).called(2);
    expect(wellness.saved, isEmpty);
    expect(find.text('next page'), findsOneWidget);
  });

  scenario('the pending closing still saves on its original day after another day was saved', (
    tester,
  ) async {
    wellness.failWith = StateError('disk full');
    await open(tester);

    await chooseEffort(tester, 7);
    await reportLeftKneePain(tester);
    await withClock(Clock.fixed(_day1Save), () => saveSession(tester));

    // Another day is trained while the day-1 closing waits, and the clock has
    // moved on with it
    container.read(gymStateProvider.notifier).clear();
    await withClock(Clock.fixed(_day2), () async {
      openWorkoutDay(2);
      wellness.failWith = null;
      await backToSessionPage(tester);
      await saveSession(tester);

      // Day 2 gets no closing of its own: nothing was answered there
      expect(wellness.saved, isEmpty);
      expect(find.text('Tentar de novo'), findsOneWidget);

      await tester.tap(find.text('Tentar de novo'));
      await tester.pumpAndSettle();
    });

    // The retry stored the day-1 closing once, under its own day and time
    expect(wellness.saved, hasLength(1));
    final call = wellness.saved.single;
    expect(call.closing.effort, 7);
    expectLeftKneePain(call.closing);
    expect(call.routineId, 1);
    expect(call.dayId, 1);
    expect(call.at, _day1Save);
    expect(find.text('Não deu para salvar o esforço e as dores. Tente de novo.'), findsNothing);

    // and the draft is gone: no day gets the old answers any more
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();

    expect(effortSelected(tester, 7), isFalse);
    await saveSession(tester);
    expect(wellness.saved, hasLength(1));
  });

  scenario('retrying an old closing does not erase the answers of the new workout', (tester) async {
    wellness.failWith = StateError('disk full');
    await open(tester);

    await chooseEffort(tester, 7);
    await saveSession(tester);

    container.read(gymStateProvider.notifier).clear();
    openWorkoutDay(2);
    wellness.failWith = null;
    await backToSessionPage(tester);

    // The person answers the closing of day 2 and saves it
    await chooseEffort(tester, 3);
    await saveSession(tester);
    expect(wellness.saved, hasLength(1));
    expect(wellness.saved.single.closing.effort, 3);
    expect(wellness.saved.single.dayId, 2);

    // The answers of day 2 stay on the screen through a rebuild of the page,
    // even with the day-1 closing still pending
    await backToSessionPage(tester);
    expect(effortSelected(tester, 3), isTrue);

    // The retry of the day-1 closing stores it, once, on its own day
    await tester.tap(find.text('Tentar de novo'));
    await tester.pumpAndSettle();
    expect(wellness.saved, hasLength(2));
    final retried = wellness.saved.last;
    expect(retried.closing.effort, 7);
    expect(retried.dayId, 1);
    expect(retried.at, _now);

    // and the answers of day 2 are still there
    expect(effortSelected(tester, 3), isTrue);
  });

  // The same day of the plan, trained again: same routine id and day id, so
  // only the workout itself tells which closing belongs to which
  final trainedAgain = [
    (when: 'in another iteration', iteration: 2, at: _week2),
    (when: 'in the same iteration, started again', iteration: 1, at: _laterThatWeek),
  ];
  for (final again in trainedAgain) {
    scenario(
      'a pending closing is not saved into the same day of the plan trained again ${again.when}',
      (
        tester,
      ) async {
        when(sessionRepo.addLocalDrift(any)).thenAnswer((_) async => testRoutine.sessions[0]);
        wellness.failWith = StateError('disk full');
        markWorkoutInProgress();
        await open(tester);

        await chooseEffort(tester, 7);
        await withClock(Clock.fixed(_day1Save), () => saveSession(tester));

        // The notice is dismissed by hand: the pending closing stays behind
        await tester.fling(find.byType(SnackBar), const Offset(0, 400), 1000);
        await tester.pumpAndSettle();
        expect(find.byType(SnackBar), findsNothing);

        container.read(gymStateProvider.notifier).clear();
        await withClock(Clock.fixed(again.at), () async {
          openWorkoutAgain(iteration: again.iteration);
          wellness.failWith = null;
          await tester.pumpWidget(const SizedBox());
          await tester.pumpWidget(renderSessionPage());
          await tester.pumpAndSettle();

          // The new workout starts clean and, with nothing answered, saves no closing
          expect(effortSelected(tester, 7), isFalse);
          await saveSession(tester);
        });

        verify(sessionRepo.addLocalDrift(any)).called(1);
        expect(wellness.saved, isEmpty);
        expect(find.text('next page'), findsOneWidget);
      },
    );
  }

  scenario(
    'a closing that failed after going back from the summary is not saved into the same day of the plan trained again',
    (tester) async {
      when(sessionRepo.addLocalDrift(any)).thenAnswer((_) async => testRoutine.sessions[0]);
      markWorkoutInProgress();
      await open(tester);

      // The session is saved with no closing and the summary shows: the real
      // gym mode clears the workout there, and the summary can go back
      await saveSession(tester);
      container.read(gymStateProvider.notifier).clear();
      await backToSessionPage(tester);

      // Back on the session page of that same workout, the closing is
      // answered and its save fails; the notice is dismissed by hand
      wellness.failWith = StateError('disk full');
      await chooseEffort(tester, 7);
      await withClock(Clock.fixed(_day1Save), () => saveSession(tester));
      expect(find.text('Tentar de novo'), findsOneWidget);
      await tester.fling(find.byType(SnackBar), const Offset(0, 400), 1000);
      await tester.pumpAndSettle();
      container.read(gymStateProvider.notifier).clear();

      // A week later the same day of the plan is another workout
      await withClock(Clock.fixed(_week2), () async {
        openWorkoutAgain(iteration: 2);
        wellness.failWith = null;
        await tester.pumpWidget(const SizedBox());
        await tester.pumpWidget(renderSessionPage());
        await tester.pumpAndSettle();

        // It starts clean and, with nothing answered, saves no closing
        expect(effortSelected(tester, 7), isFalse);
        await saveSession(tester);
      });

      expect(wellness.saved, isEmpty);
      expect(find.text('next page'), findsOneWidget);
    },
  );

  scenario(
    'a closing of a workout whose start is not known is not saved into the same day of the plan trained again',
    (tester) async {
      when(sessionRepo.addLocalDrift(any)).thenAnswer((_) async => testRoutine.sessions[0]);
      // The session page shows with no workout in progress: its start is not known
      wellness.failWith = StateError('disk full');
      await open(tester);

      await chooseEffort(tester, 7);
      await withClock(Clock.fixed(_day1Save), () => saveSession(tester));
      await tester.fling(find.byType(SnackBar), const Offset(0, 400), 1000);
      await tester.pumpAndSettle();
      container.read(gymStateProvider.notifier).clear();

      await withClock(Clock.fixed(_week2), () async {
        openWorkoutAgain(iteration: 2);
        wellness.failWith = null;
        await tester.pumpWidget(const SizedBox());
        await tester.pumpWidget(renderSessionPage());
        await tester.pumpAndSettle();

        // The unknown start is not taken for this workout's: it starts clean
        expect(effortSelected(tester, 7), isFalse);
        await saveSession(tester);
      });

      expect(wellness.saved, isEmpty);
      expect(find.text('next page'), findsOneWidget);
    },
  );

  scenario(
    'retrying the closing of an earlier workout of the same day keeps the answers of the new one',
    (
      tester,
    ) async {
      when(sessionRepo.addLocalDrift(any)).thenAnswer((_) async => testRoutine.sessions[0]);
      wellness.failWith = StateError('disk full');
      markWorkoutInProgress();
      await open(tester);

      await chooseEffort(tester, 7);
      await withClock(Clock.fixed(_day1Save), () => saveSession(tester));

      container.read(gymStateProvider.notifier).clear();
      await withClock(Clock.fixed(_week2), () async {
        openWorkoutAgain(iteration: 2);
        wellness.failWith = null;
        await backToSessionPage(tester);

        // The new workout answers and saves its own closing; the old one still waits
        expect(effortSelected(tester, 7), isFalse);
        await chooseEffort(tester, 3);
        await saveSession(tester);
        expect(wellness.saved, hasLength(1));
        expect(wellness.saved.single.closing.effort, 3);
        expect(wellness.saved.single.at, _week2);

        await backToSessionPage(tester);
        expect(effortSelected(tester, 3), isTrue);
        expect(find.text('Tentar de novo'), findsOneWidget);

        await tester.tap(find.text('Tentar de novo'));
        await tester.pumpAndSettle();
      });

      // The retry stored the first closing once, at its own instant
      expect(wellness.saved, hasLength(2));
      final retried = wellness.saved.last;
      expect(retried.closing.effort, 7);
      expect(retried.dayId, 1);
      expect(retried.at, _day1Save);

      // and the answers of the new workout are still on the screen
      expect(effortSelected(tester, 3), isTrue);
    },
  );

  scenario('the draft survives a rebuild of the page', (tester) async {
    await open(tester);
    await chooseEffort(tester, 7);
    await reportLeftKneePain(tester);

    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();

    expect(effortSelected(tester, 7), isTrue);
    expect(find.byKey(const ValueKey('pain-0')), findsOneWidget);
    expect(painChipSelected(tester, '5'), isTrue);
    expect(painChipSelected(tester, 'Joelho'), isTrue);
    expect(painChipSelected(tester, 'Esquerdo'), isTrue);
    await saveSession(tester);
    expect(wellness.saved.single.closing.effort, 7);
    expectLeftKneePain(wellness.saved.single.closing);
  });

  scenario('the draft is cleared when the workout ends', (tester) async {
    await open(tester);
    await chooseEffort(tester, 7);

    container.read(gymStateProvider.notifier).clear();
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(renderSessionPage());
    await tester.pumpAndSettle();

    expect(effortSelected(tester, 7), isFalse);
    await saveSession(tester);
    expect(wellness.saved, isEmpty);
  });

  scenario('the upstream fields are untouched', (tester) async {
    await open(tester);

    expect(find.byKey(const ValueKey('impression-toggle-buttons')), findsOneWidget);
    expect(find.byType(ToggleButtons), findsOneWidget);
    expect(find.text('Feedback para o seu Personal de IA'), findsOneWidget);
    expect(find.byKey(const ValueKey('save-button')), findsOneWidget);
  });

  scenario('on a phone with the keyboard open an empty closing leaves the form in reach', (
    tester,
  ) async {
    await openOnPhone(tester, keyboard: 300);

    expect(tester.takeException(), isNull);
    expect(tester.getRect(find.byKey(const ValueKey('save-button'))).bottom, lessThan(844 - 300));
    await saveSession(tester);

    verify(sessionRepo.editLocalDrift(any)).called(1);
    expect(wellness.saved, isEmpty);
    expect(find.text('next page'), findsOneWidget);
  });

  scenario('on a phone a pain can be opened and filled and the session still saves', (
    tester,
  ) async {
    await openOnPhone(tester);

    await chooseEffort(tester, 7);
    await reportLeftKneePain(tester);

    expect(tester.takeException(), isNull);
    expect(tester.getRect(find.byKey(const ValueKey('save-button'))).bottom, lessThan(844));
    await saveSession(tester);

    verify(sessionRepo.editLocalDrift(any)).called(1);
    expect(wellness.saved, hasLength(1));
    expect(wellness.saved.single.closing.effort, 7);
    expectLeftKneePain(wellness.saved.single.closing);
    expect(find.text('next page'), findsOneWidget);
  });
}
