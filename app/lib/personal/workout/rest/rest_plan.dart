/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';

/// The rest between two exercises of a block that changes exercise: 60 s,
/// the same number the Coach service uses to estimate the duration of a
/// workout.
const transitionRest = Duration(seconds: 60);

/// The blocks that change exercise with a transition rest: strength,
/// unilateral and stability, prevention. A prep block does not, and neither
/// does an unknown one (a routine written by hand).
const _transitionBlocks = {PlanBlock.strength, PlanBlock.unilateralStability, PlanBlock.prevention};

/// How long to rest after the checked [row] of [page] was stored (RF-04), in
/// this order:
///
/// 1. the set leaves every row of the screen done and the screen is the last
///    exercise of the day: null, the workout is over;
/// 2. the set leaves every row of the screen done and the block is strength,
///    unilateral and stability or prevention: [transitionRest];
/// 3. a missing or zero rest of the plan: null, there is nothing to rest;
/// 4. anything else: the rest of the plan.
///
/// The block comes from the comment of the slot, read with `parseSlotComment`
/// (`lib/personal/plan_notes/`). A prep block or an unknown one (a routine
/// written by hand) never gets the transition: it falls into rules 3 and 4.
Duration? restAfter({
  required PageEntry page,
  required SetRowInfo row,
  required GymModeState state,
}) => restDecisionAfter(page: page, row: row, state: state).duration;

/// The single decision used by [restAfter] and the check event. Keeping the
/// transition flag beside its duration prevents the check from re-evaluating
/// the transition rules independently.
({Duration? duration, bool isTransition}) restDecisionAfter({
  required PageEntry page,
  required SetRowInfo row,
  required GymModeState state,
}) {
  final screenComplete = state.allLogsDone(page);
  if (screenComplete && _isLastExerciseOfTheDay(page, state)) {
    return (duration: null, isTransition: false);
  }
  if (screenComplete && _transitionBlocks.contains(_blockOf(row, state))) {
    return (duration: transitionRest, isTransition: true);
  }

  final planned = row.config.restTime;
  if (planned == null || planned <= 0) {
    return (duration: null, isTransition: false);
  }
  return (duration: Duration(seconds: planned.toInt()), isTransition: false);
}

/// The transition rest of rule 2 ([transitionRest]), or null when the checked
/// [row] does not complete an exercise that changes with a transition: the
/// screen still has sets to do, the block is not one of the transition
/// blocks, or the workout is over (rule 1).
Duration? transitionAfter({
  required PageEntry page,
  required SetRowInfo row,
  required GymModeState state,
}) => restDecisionAfter(page: page, row: row, state: state).isTransition ? transitionRest : null;

/// Whether no set comes after [page] in the workout: the next screen is the
/// session, the workout is over.
bool _isLastExerciseOfTheDay(PageEntry page, GymModeState state) =>
    state.getNextLogPage(_lastLogIndexOf(page)) == null;

/// The highest page index of the sets of [page]: they share one index on an
/// exercise screen, each has its own one in the wger pages.
int _lastLogIndexOf(PageEntry page) {
  var last = -1;
  for (final slotPage in page.slotPages) {
    if (slotPage.type == SlotPageType.log && slotPage.pageIndex > last) {
      last = slotPage.pageIndex;
    }
  }
  return last;
}

/// The block of the slot the checked [row] belongs to, read from the comment
/// of the slot in the day being trained. A slot that cannot be found (no
/// workout open, an added exercise) is an unknown block, which never gets
/// the transition.
PlanBlock _blockOf(SetRowInfo row, GymModeState state) {
  for (final dayData in state.routine.dayDataGym) {
    if (dayData.iteration != state.iteration || dayData.day?.id != state.dayId) {
      continue;
    }
    for (final slot in dayData.slots) {
      if (slot.setConfigs.any((config) => config.slotEntryId == row.config.slotEntryId)) {
        return parseSlotComment(slot.comment).block;
      }
    }
  }
  return PlanBlock.unknown;
}
