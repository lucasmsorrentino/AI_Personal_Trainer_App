/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mockito/mockito.dart';
import 'package:wger/database/powersync/database.dart';
import 'package:wger/features/exercises/models/equipment.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/exercises/providers/exercises_notifier.dart';
import 'package:wger/features/routines/models/day.dart';
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';

import '../../../../test_data/exercises.dart';
import '../alternatives/alternatives_harness.dart';
import 'exercise_page_harness.dart';

/// A Wednesday evening, a week after the earlier workouts of the tests
final _now = DateTime(2026, 11, 18, 18, 0);

// The ids of the equipment of wger, written out here: the shared fixture
// numbers them in its own way
const _barbell = Equipment(id: 1, name: 'Barbell');
const _dumbbell = Equipment(id: 3, name: 'Dumbbell');
const _gymMat = Equipment(id: 4, name: 'Gym mat');

const _goblinName = 'Agachamento taça com halter';

/// The goblin squat of the swap tests, done with a dumbbell of wger
final _goblinWithDumbbell = goblinSquat.copyWith(equipment: const [_dumbbell]);

/// The routine of one exercise with three sets of 10 repetitions, written
/// with [comment] on every set
Routine _routineOf(Exercise exercise, String comment) {
  final day = Day(id: dayId, routineId: routineId, name: 'Pernas');
  final set = SetConfigData(
    exerciseId: exercise.id,
    exercise: exercise,
    slotEntryId: squatsEntry,
    nrOfSets: 1,
    repetitions: 10,
    repetitionsUnitId: repetitions.id,
    repetitionsUnit: repetitions,
    weight: 32,
    weightUnitId: kg.id,
    weightUnit: kg,
    rir: 2,
    comment: comment,
    textRepr: '10 × 32 kg',
  );
  DayData dayData() => DayData(
    iteration: iteration,
    date: DateTime(2026, 11, 18),
    day: day,
    slots: [
      SlotData(exerciseIds: [exercise.id], setConfigs: [set, set, set]),
    ],
  );

  return Routine(
    id: routineId,
    created: DateTime(2026, 11, 1),
    name: 'Rotina do implemento',
    start: DateTime(2026, 11, 1),
    end: DateTime(2026, 12, 31),
    days: [day],
    dayData: [dayData()],
    dayDataGym: [dayData()],
    isHydrated: true,
  );
}

/// The gym mode over [_routineOf], with the alternative of the swap tests
class _ImplementHarness extends SwapHarness {
  _ImplementHarness(super.db, {required Exercise exercise, required String comment})
    : _own = _routineOf(exercise, comment) {
    when(exerciseRepo.watchAllDrift()).thenAnswer(
      (_) => Stream.value(ExerciseState([...getTestExercises(), exercise, _goblinWithDumbbell])),
    );
  }

  final Routine _own;

  @override
  Routine get routine => _own;
}

void main() {
  ExercisePageHarness.setUpAll();

  late DriftPowersyncDatabase db;
  late _ImplementHarness harness;

  /// Runs [body] with the gym mode open on [exercise], its three sets written
  /// with [comment] (the entry comment the Coach writes)
  void screenTest(
    String description, {
    required String comment,
    Exercise? exercise,
    Future<void> Function(WidgetTester tester)? seed,
    required Future<void> Function(WidgetTester tester) body,
  }) {
    testWidgets(description, timeout: const Timeout(Duration(minutes: 2)), (tester) async {
      db = (await tester.runAsync(ExercisePageHarness.openDatabase))!;
      addTearDown(db.close);
      harness = _ImplementHarness(db, exercise: exercise ?? testSquats, comment: comment);
      await withClock(Clock.fixed(_now), () async {
        await seed?.call(tester);
        await harness.open(
          tester,
          CompositeWorkoutHooks([const ExercisePageHooks(), AlternativesHooks()]),
        );
        await harness.jumpTo(tester, squatsPage);
        await body(tester);
      });
      // The app goes away first, so the queries it watches end on the fake
      // clock of the test, before the database closes
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(seconds: 1));
    });
  }

  // One line of convention under the load field of each of the three sets
  const eachDumbbell = 'kg em cada halter';
  const barCounted = 'kg na barra, contando a barra';
  const eachKettlebell = 'kg em cada kettlebell';

  screenTest(
    'the load field says kilos in each dumbbell',
    comment: '[curta] · 2 halteres',
    body: (tester) async {
      expect(find.text(eachDumbbell), findsNWidgets(3));
      expect(find.text(barCounted), findsNothing);
    },
  );

  screenTest(
    'the load field says kilos in each dumbbell for one dumbbell too',
    comment: '[curta] · 1 halter',
    body: (tester) async {
      expect(find.text(eachDumbbell), findsNWidgets(3));
    },
  );

  screenTest(
    'the load field says kilos in each kettlebell',
    comment: '[curta] · kettlebell',
    body: (tester) async {
      expect(find.text(eachKettlebell), findsNWidgets(3));
      expect(find.text(eachDumbbell), findsNothing);
    },
  );

  screenTest(
    'the instruction on the screen says the implement in words',
    comment: '[curta] · 2 halteres',
    body: (tester) async {
      expect(find.textContaining('Faça com dois halteres.'), findsOneWidget);
    },
  );

  screenTest(
    'the load field says the bar is counted',
    comment: '[curta] · barra',
    body: (tester) async {
      expect(find.text(barCounted), findsNWidgets(3));
      expect(find.text(eachDumbbell), findsNothing);
    },
  );

  screenTest(
    'a note without implement and an exercise without equipment leave the load field as before',
    comment: '[curta]',
    body: (tester) async {
      expect(find.textContaining('em cada'), findsNothing);
      expect(find.textContaining('barra'), findsNothing);
      expect(find.text('kg'), findsNWidgets(3));
    },
  );

  /// The sets of the workout of 11/11, [reps] repetitions with [weight] kg
  Future<void> Function(WidgetTester) earlierSets({required List<int> reps, required num weight}) {
    return (tester) async {
      for (final (index, count) in reps.indexed) {
        await harness.addEarlierLog(
          tester,
          exerciseId: testSquats.id,
          date: DateTime(2026, 11, 11, 18, index),
          reps: count,
          weight: weight,
        );
      }
    };
  }

  group('last time writes the load with the implement', () {
    screenTest(
      'last time says two dumbbells of sixteen kilos',
      comment: '[curta] · 2 halteres',
      seed: earlierSets(reps: [10, 9], weight: 16),
      body: (tester) async {
        expect(
          find.text('Última vez (11/11): 10 × 2 halteres de 16 kg · 9 × 2 halteres de 16 kg'),
          findsOneWidget,
        );
      },
    );

    screenTest(
      'last time says one dumbbell of sixteen kilos',
      comment: '[curta] · 1 halter',
      seed: earlierSets(reps: [10], weight: 16),
      body: (tester) async {
        expect(find.text('Última vez (11/11): 10 × 1 halter de 16 kg'), findsOneWidget);
      },
    );

    screenTest(
      'last time says the bar with thirty-two kilos',
      comment: '[curta] · barra',
      seed: earlierSets(reps: [8], weight: 32),
      body: (tester) async {
        expect(find.text('Última vez (11/11): 8 × barra com 32 kg'), findsOneWidget);
      },
    );

    screenTest(
      'last time without an implement keeps the load as before',
      comment: '[curta]',
      seed: earlierSets(reps: [10], weight: 16),
      body: (tester) async {
        expect(find.text('Última vez (11/11): 10 × 16 kg'), findsOneWidget);
      },
    );

    screenTest(
      'last time with a dumbbell from the wger equipment does not say how many',
      comment: '[curta]',
      exercise: testSquats.copyWith(equipment: const [_dumbbell]),
      seed: earlierSets(reps: [10], weight: 16),
      body: (tester) async {
        expect(find.text('Última vez (11/11): 10 × 16 kg'), findsOneWidget);
      },
    );

    screenTest(
      'last time with a barbell from the wger equipment says the bar',
      comment: '[curta]',
      exercise: testSquats.copyWith(equipment: const [_barbell]),
      seed: earlierSets(reps: [10], weight: 32),
      body: (tester) async {
        expect(find.text('Última vez (11/11): 10 × barra com 32 kg'), findsOneWidget);
      },
    );
  });

  group('without an implement in the note the wger equipment decides', () {
    screenTest(
      'without an implement in the note the wger equipment decides: a barbell is the bar',
      comment: '[curta]',
      exercise: testSquats.copyWith(equipment: const [_barbell]),
      body: (tester) async {
        expect(find.text(barCounted), findsNWidgets(3));
      },
    );

    screenTest(
      'without an implement in the note the wger equipment decides: a dumbbell is each dumbbell',
      comment: '[curta]',
      exercise: testSquats.copyWith(equipment: const [_dumbbell]),
      body: (tester) async {
        expect(find.text(eachDumbbell), findsNWidgets(3));
      },
    );

    screenTest(
      'without an implement in the note the wger equipment decides: other equipment says nothing',
      comment: '[curta]',
      exercise: testSquats.copyWith(equipment: const [_gymMat]),
      body: (tester) async {
        expect(find.textContaining('em cada'), findsNothing);
        expect(find.textContaining('barra'), findsNothing);
      },
    );

    screenTest(
      'the implement of the note wins over the wger equipment',
      comment: '[curta] · 2 halteres',
      exercise: testSquats.copyWith(equipment: const [_barbell]),
      body: (tester) async {
        expect(find.text(eachDumbbell), findsNWidgets(3));
        expect(find.text(barCounted), findsNothing);
      },
    );
  });

  group('a swap to another implement changes the load wording', () {
    const note = '[curta] · barra Alt.: $_goblinName (412)';

    screenTest(
      'a swap to another implement changes the load wording',
      comment: note,
      body: (tester) async {
        expect(find.text(barCounted), findsNWidgets(3));

        await harness.tapAlternative(tester, _goblinName);

        expect(find.text(eachDumbbell), findsNWidgets(3));
        expect(find.text(barCounted), findsNothing);
        // The load is not converted: the target of the plan stays
        expect(
          tester
              .widget<EditableText>(
                find.descendant(
                  of: find.byKey(ValueKey('load-${setKey(squatsEntry, 1)}')),
                  matching: find.byType(EditableText),
                  matchRoot: true,
                ),
              )
              .controller
              .text,
          '32',
        );
      },
    );

    screenTest(
      'a swap to another implement changes the instruction too',
      comment: note,
      body: (tester) async {
        expect(find.textContaining('Faça com a barra.'), findsOneWidget);

        await harness.tapAlternative(tester, _goblinName);

        expect(find.textContaining('Faça com halteres.'), findsOneWidget);
        expect(find.textContaining('Faça com a barra.'), findsNothing);
      },
    );

    screenTest(
      'after a swap last time writes the load with the implement of the new exercise',
      comment: note,
      seed: (tester) => harness.addEarlierLog(
        tester,
        exerciseId: 412,
        date: DateTime(2026, 11, 11, 18, 0),
        reps: 10,
        weight: 16,
      ),
      body: (tester) async {
        await harness.tapAlternative(tester, _goblinName);

        // A dumbbell of wger, without a count: only the load, not the bar of the note
        expect(find.text('Última vez (11/11): 10 × 16 kg'), findsOneWidget);
      },
    );

    screenTest(
      'undoing the swap brings back the convention of the note',
      comment: note,
      body: (tester) async {
        await harness.tapAlternative(tester, _goblinName);
        await tester.tap(find.text('Desfazer'));
        await tester.pumpAndSettle();

        expect(find.text(barCounted), findsNWidgets(3));
        expect(find.text(eachDumbbell), findsNothing);
      },
    );
  });
}
