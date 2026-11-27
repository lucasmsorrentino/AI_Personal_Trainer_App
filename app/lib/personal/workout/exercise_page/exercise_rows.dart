/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';

/// One set of the exercise screen: one line, with its fields and its check.
class SetRowInfo {
  const SetRowInfo({
    required this.key,
    required this.config,
    required this.number,
    required this.side,
    required this.showExerciseName,
    required this.done,
    this.logged,
  });

  /// The key of the log slot page of the set, the key of its progress
  final String key;

  /// The target of the set
  final SetConfigData config;

  /// 1, 2, 3… within its own slot entry
  final int number;

  /// The side read from the entry comment, [PlanSide.none] without one
  final PlanSide side;

  /// Whether the screen has more than one exercise
  final bool showExerciseName;

  /// Whether the set was logged in this workout
  final bool done;

  /// The set logged in this workout, if any
  final Log? logged;
}

/// The rows of the exercise screen [page]: one per log slot page, in the
/// order of the page, with the progress of [state].
List<SetRowInfo> rowsOf(PageEntry page, GymModeState state) {
  final logPages = page.slotPages.where((s) => s.type == SlotPageType.log).toList();
  final exerciseIds = {for (final slotPage in logPages) slotPage.setConfigData!.exerciseId};
  final numbers = <int, int>{};

  return [
    for (final slotPage in logPages)
      SetRowInfo(
        key: slotPage.key,
        config: slotPage.setConfigData!,
        number: numbers.update(
          slotPage.setConfigData!.slotEntryId,
          (n) => n + 1,
          ifAbsent: () => 1,
        ),
        side: parseEntryComment(slotPage.setConfigData!.comment).side,
        showExerciseName: exerciseIds.length > 1,
        done: state.progressOf(slotPage.key).done,
        logged: state.progressOf(slotPage.key).loggedEntry,
      ),
  ];
}
