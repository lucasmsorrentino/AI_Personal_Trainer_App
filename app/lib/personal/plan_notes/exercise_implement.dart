/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/core/consts.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/personal/plan_notes/implement.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';

/// ID of the equipment entry for dumbbell in wger
const _idEquipmentDumbbell = 3;

/// The implement the screen of a set uses to say what the load means: the one
/// the entry [comment] carries (SPEC-004 version 3) and, without one, the
/// wger equipment of [exercise] — barbell is the bar, dumbbell is a dumbbell
/// without saying how many. Null says nothing: the screen shows only the
/// number, as before.
///
/// A [swapped] row (an alternative or another exercise took the place of the
/// plan, RF-03) ignores the comment: it describes the exercise of the plan,
/// and the load is not converted, so the convention is the new exercise's.
Implement? implementFor({
  required String comment,
  required Exercise exercise,
  bool swapped = false,
}) {
  if (!swapped) {
    final noted = parseEntryComment(comment).implement;
    if (noted != null) {
      return noted;
    }
  }

  for (final equipment in exercise.equipment) {
    if (equipment.id == ID_EQUIPMENT_BARBELL) {
      return Implement.barbell;
    }
    if (equipment.id == _idEquipmentDumbbell) {
      return Implement.dumbbell;
    }
  }
  return null;
}
