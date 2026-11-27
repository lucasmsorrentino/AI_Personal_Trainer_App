/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:collection/collection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/snackbar.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/exercises/providers/exercises_notifier.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/l10n/personal_locale.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/alternatives/alternatives_strings.dart';
import 'package:wger/personal/workout/alternatives/other_exercise_page.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_provider.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/intro/instruction.dart';

/// The original exercise of every swap of this workout, by the id of the
/// exercise that took its place. Emptied when the workout ends, see
/// [AlternativesHooks].
final swappedExercisesProvider = NotifierProvider<SwappedExercises, Map<int, Exercise>>(
  SwappedExercises.new,
);

class SwappedExercises extends Notifier<Map<int, Exercise>> {
  @override
  Map<int, Exercise> build() => const {};

  void remember(int exerciseId, Exercise original) => state = {...state, exerciseId: original};

  void forget(int exerciseId) => state = {...state}..remove(exerciseId);

  void clear() => state = const {};
}

/// How a row of the workout stands after a swap (T-142): the exercise the
/// plan wrote for it and whether the exercise now on the row is done the
/// same way.
@immutable
class RowSwap {
  const RowSwap({required this.planExercise, required this.sameWay});

  /// The exercise of the plan: the note, the alternatives and the targets of
  /// the row are written for it
  final Exercise planExercise;

  /// False after «Não, é diferente»: the targets of the row are not the new
  /// exercise's, so the screen does not show them and the timer is gone
  final bool sameWay;
}

/// The rows of the workout whose exercise is not the one of the plan, by the
/// key of the row (its log slot page, `log:ENTRY:N`, which a swap does not
/// change). A row back on the exercise of the plan leaves the map. Emptied
/// when the workout ends, see [AlternativesHooks].
final rowSwapsProvider = NotifierProvider<RowSwaps, Map<String, RowSwap>>(RowSwaps.new);

class RowSwaps extends Notifier<Map<String, RowSwap>> {
  @override
  Map<String, RowSwap> build() => const {};

  /// The rows [keys] went from the exercise [from] to [to], done the same way
  /// as the exercise of the plan or not ([sameWay])
  void swapped(
    Iterable<String> keys, {
    required Exercise from,
    required Exercise to,
    required bool sameWay,
  }) {
    final next = {...state};
    for (final key in keys) {
      final plan = state[key]?.planExercise ?? from;
      if (plan.id == to.id) {
        next.remove(key);
      } else {
        next[key] = RowSwap(planExercise: plan, sameWay: sameWay);
      }
    }
    state = next;
  }

  /// The rows [keys] went back to the exercise [to] by «Desfazer»; [before]
  /// is how they stood before the swap that is undone
  void undone(
    Iterable<String> keys, {
    required Exercise to,
    required Map<String, RowSwap?> before,
  }) {
    final next = {...state};
    for (final key in keys) {
      final swap = before.containsKey(key) ? before[key] : state[key];
      if (swap == null || swap.planExercise.id == to.id) {
        next.remove(key);
      } else {
        next[key] = swap;
      }
    }
    state = next;
  }

  void clear() => state = const {};
}

/// The notice after a swap stays on screen this long
const _noticeDuration = Duration(seconds: 6);

/// The touch on an alternative of the explanations: swaps the exercise of
/// [row] for the one of [alternative], looked up in the local database.
///
/// Reads everything it needs from [context] before it changes the workout:
/// the swap rebuilds the pages of the workout, and the context may be gone.
void pickAlternative(BuildContext context, SetRowInfo row, AlternativeRef alternative) {
  final exerciseId = alternative.exerciseId;
  if (exerciseId == null) {
    return;
  }
  final container = ProviderScope.containerOf(context, listen: false);
  final messenger = ScaffoldMessenger.of(context);
  final strings = AlternativesStrings.of(context);
  final languageCode = Localizations.localeOf(context).languageCode;
  final original = row.config.exercise;

  if (_allSetsLogged(container, original)) {
    showSnackbar(context, strings.allSetsLogged);
    return;
  }
  final next = container.read(exercisesProvider).value?.getByIdOrNull(exerciseId);
  if (next == null) {
    showSnackbar(context, strings.alternativeNotFound);
    return;
  }

  // The Coach only offers an alternative done the same way as the exercise
  // (RF-18): one touch, and the targets of the plan stay
  _swap(
    container: container,
    messenger: messenger,
    strings: strings,
    languageCode: languageCode,
    original: original,
    next: next,
    sameWay: true,
  );
}

/// «Fiz outro exercício»: opens the search, asks whether the exercise chosen
/// is done the same way as the one of the plan and swaps the exercise of
/// [row] for it (T-142).
///
/// Like [pickAlternative], reads from [context] before the first `await`
/// and never uses it afterwards.
Future<void> pickOtherExercise(BuildContext context, SetRowInfo row) async {
  final container = ProviderScope.containerOf(context, listen: false);
  final messenger = ScaffoldMessenger.of(context);
  final navigator = Navigator.of(context);
  final strings = AlternativesStrings.of(context);
  final languageCode = Localizations.localeOf(context).languageCode;
  final portuguese = isPortuguese(context);
  final original = row.config.exercise;

  if (_allSetsLogged(container, original)) {
    showSnackbar(context, strings.allSetsLogged);
    return;
  }

  final choice = await navigator.push<OtherExerciseChoice>(
    MaterialPageRoute(
      fullscreenDialog: true,
      builder: (_) => OtherExercisePage(
        current: original,
        planExercise: container.read(rowSwapsProvider)[row.key]?.planExercise ?? original,
        planInstruction: _planInstruction(
          container.read(gymStateProvider),
          row,
          portuguese: portuguese,
        ),
      ),
    ),
  );
  if (choice == null) {
    return;
  }

  _swap(
    container: container,
    messenger: messenger,
    strings: strings,
    languageCode: languageCode,
    original: original,
    next: choice.exercise,
    sameWay: choice.sameWay,
  );
}

/// Swaps back the exercise [exerciseId], which took the place of another one,
/// and forgets the swap. Nothing happens for an exercise that was not swapped.
/// [before] is how the rows stood ([rowSwapsProvider]) before the swap.
void undoSwap(
  ProviderContainer container,
  int exerciseId, {
  Map<String, RowSwap?> before = const {},
}) {
  final original = container.read(swappedExercisesProvider)[exerciseId];
  if (original == null) {
    return;
  }
  final keys = _rowKeysOf(container.read(gymStateProvider), exerciseId);
  container
      .read(gymStateProvider.notifier)
      .replaceExercises(originalExerciseId: exerciseId, newExercise: original);
  container.read(swappedExercisesProvider.notifier).forget(exerciseId);
  container.read(rowSwapsProvider.notifier).undone(keys, to: original, before: before);
}

/// Whether the workout has sets of [exercise] and every one is logged
bool _allSetsLogged(ProviderContainer container, Exercise exercise) {
  final state = container.read(gymStateProvider);
  final logPages = [
    for (final page in state.pages)
      for (final slotPage in page.slotPages)
        if (slotPage.type == SlotPageType.log && slotPage.setConfigData?.exerciseId == exercise.id)
          slotPage,
  ];
  return logPages.isNotEmpty && logPages.every((slotPage) => state.progressOf(slotPage.key).done);
}

/// The keys of the rows of the workout with the exercise [exerciseId]: the
/// rows `replaceExercises` swaps
List<String> _rowKeysOf(GymModeState state, int exerciseId) => [
  for (final page in state.pages)
    for (final slotPage in page.slotPages)
      if (slotPage.type == SlotPageType.log && slotPage.setConfigData?.exerciseId == exerciseId)
        slotPage.key,
];

/// The instruction of the plan for the exercise of [row], as the exercise
/// screen writes it: on a superset, the sentence of that exercise alone
String _planInstruction(GymModeState state, SetRowInfo row, {required bool portuguese}) {
  final page = state.pages.firstWhereOrNull(
    (page) => page.slotPages.any((slotPage) => slotPage.key == row.key),
  );
  if (page == null) {
    return '';
  }
  final rows = rowsOf(page, state);
  final own = [
    for (final other in rows)
      if (other.config.exerciseId == row.config.exerciseId) other,
  ];
  return own.length == rows.length
      ? instructionFor(own, portuguese: portuguese)
      : supersetInstructionFor(own, portuguese: portuguese);
}

void _swap({
  required ProviderContainer container,
  required ScaffoldMessengerState messenger,
  required AlternativesStrings strings,
  required String languageCode,
  required Exercise original,
  required Exercise next,
  required bool sameWay,
}) {
  if (next.id == original.id) {
    return;
  }

  final gym = container.read(gymStateProvider);
  // `replaceExercises` swaps on every page: undoing a swap to an exercise that
  // was already in the workout would swap both back
  final alreadyInWorkout = gym.pages.any(
    (page) => page.slotPages.any((slotPage) => slotPage.setConfigData?.exerciseId == next.id),
  );
  final swaps = container.read(swappedExercisesProvider.notifier);
  final first = container.read(swappedExercisesProvider)[original.id] ?? original;
  final keys = _rowKeysOf(gym, original.id);
  final rowSwaps = container.read(rowSwapsProvider);
  final before = {for (final key in keys) key: rowSwaps[key]};

  if (!sameWay) {
    // The count of the plan does not hold for an exercise done another way:
    // one already running stops here, before its end stores the set of the
    // new exercise; the set is checked by hand
    keys.forEach(container.read(exerciseTimerProvider.notifier).remove);
  }
  container
      .read(gymStateProvider.notifier)
      .replaceExercises(originalExerciseId: original.id, newExercise: next);
  swaps.forget(original.id);
  container
      .read(rowSwapsProvider.notifier)
      .swapped(keys, from: original, to: next, sameWay: sameWay);

  final canUndo = !alreadyInWorkout && first.id != next.id;
  if (canUndo) {
    swaps.remember(next.id, first);
  } else {
    // Whatever the new exercise was remembered for no longer holds: it now
    // stands for more than one original
    swaps.forget(next.id);
  }

  messenger
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(strings.swappedFor(next.getTranslation(languageCode).name)),
        duration: _noticeDuration,
        action: canUndo
            ? SnackBarAction(
                label: strings.undo,
                onPressed: () => undoSwap(container, next.id, before: before),
              )
            : null,
      ),
    );
}

/// Forgets the swaps, and how the rows stand, when the workout ends.
class AlternativesHooks extends WorkoutHooks {
  AlternativesHooks();

  /// The container of the screens the workout showed: `onWorkoutCleared` has
  /// no `ref`, and the swaps live in a provider
  ProviderContainer? _container;

  @override
  List<Widget> startPageSections(BuildContext context) {
    _container = ProviderScope.containerOf(context, listen: false);
    return const [];
  }

  @override
  List<Widget> sessionPageSections(BuildContext context) {
    _container = ProviderScope.containerOf(context, listen: false);
    return const [];
  }

  @override
  void onWorkoutCleared() {
    _container?.read(swappedExercisesProvider.notifier).clear();
    _container?.read(rowSwapsProvider.notifier).clear();
  }
}
