/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';

/// What the person answered in the closing so far. A null field is "not
/// answered"; see [Closing].
class ClosingDraft {
  final int? effort;
  final List<Pain>? pains;

  const ClosingDraft({this.effort, this.pains});

  bool get isEmpty => effort == null && pains == null;

  Closing toClosing() => Closing(effort: effort, pains: pains);
}

class ClosingDraftNotifier extends Notifier<ClosingDraft> {
  @override
  ClosingDraft build() => const ClosingDraft();

  void setEffort(int? effort) => state = ClosingDraft(effort: effort, pains: state.pains);

  void setPains(List<Pain>? pains) => state = ClosingDraft(effort: state.effort, pains: pains);

  void clear() => state = const ClosingDraft();
}

/// One workout: the day of the plan alone does not tell it, because the same
/// day of the same routine is trained again in another iteration, or twice in
/// the same one. The start of the workout tells those apart (it is an instant,
/// so a workout that crosses midnight is still one).
///
/// Two occurrences are the same workout only when they are the same object
/// (`identical`): [currentWorkoutProvider] keeps one while the workout lasts,
/// summary included, and makes a new one when another workout starts. So a
/// start that is not known never matches another workout.
class WorkoutOccurrence {
  final int? routineId;
  final int dayId;

  /// When the workout started; null when it was first seen with no workout in
  /// progress, and then it is not known
  final DateTime? startedAt;

  // Not const: a const one would be shared by every workout with the same ids
  WorkoutOccurrence._(this.routineId, this.dayId, this.startedAt);

  factory WorkoutOccurrence.of(GymModeState gym) =>
      WorkoutOccurrence._(gym.routine.id, gym.dayId, gym.isInitialized ? gym.workoutStart : null);

  /// The workout that [gym] shows, now that it changed: still this one when it
  /// is the same routine and day and no other workout started — the summary
  /// clears the gym state, start included, and going back from it is still
  /// this workout — and a new occurrence otherwise.
  WorkoutOccurrence followedBy(GymModeState gym) {
    final sameDay = gym.routine.id == routineId && gym.dayId == dayId;
    final noOtherStart = !gym.isInitialized || (startedAt != null && gym.workoutStart == startedAt);
    return sameDay && noOtherStart ? this : WorkoutOccurrence.of(gym);
  }
}

/// Follows the gym state and keeps the [WorkoutOccurrence] of the workout on
/// the screen. Its state survives the `clear()` of the summary, which resets
/// the start of the workout in the gym state. Once read, it follows the gym
/// state for as long as the container lives: Riverpod only stops the
/// listening of a provider whose listeners went away, and nothing listens to
/// this one, it is only read.
class CurrentWorkoutNotifier extends Notifier<WorkoutOccurrence> {
  @override
  WorkoutOccurrence build() {
    ref.listen<GymModeState>(gymStateProvider, (_, gym) => state = state.followedBy(gym));
    return WorkoutOccurrence.of(ref.read(gymStateProvider));
  }
}

/// The workout the closing on the screen belongs to.
final currentWorkoutProvider = NotifierProvider<CurrentWorkoutNotifier, WorkoutOccurrence>(
  CurrentWorkoutNotifier.new,
);

/// What a closing whose save failed left behind: the answers, where and when
/// they were meant to be stored, and the workout they belong to. The retry
/// (see `closing_hooks.dart`) stores it once and only then the draft is
/// cleared.
class PendingClosingSave {
  final ClosingDraft draft;
  final DateTime at;
  final WorkoutOccurrence workout;

  const PendingClosingSave({required this.draft, required this.at, required this.workout});

  int get routineId => workout.routineId!;
  int get dayId => workout.dayId;
}

class PendingClosingSaveNotifier extends Notifier<PendingClosingSave?> {
  @override
  PendingClosingSave? build() => null;

  void remember(PendingClosingSave pending) => state = pending;

  void forget() => state = null;
}

/// The closing that was not stored, kept for the retry. While it is set, the
/// end of the workout does not clear [closingDraftProvider].
final pendingClosingSaveProvider =
    NotifierProvider<PendingClosingSaveNotifier, PendingClosingSave?>(
      PendingClosingSaveNotifier.new,
    );

/// The answers of the closing, kept outside the page so a rebuild of the
/// screen does not lose them.
final closingDraftProvider = NotifierProvider<ClosingDraftNotifier, ClosingDraft>(
  ClosingDraftNotifier.new,
);
