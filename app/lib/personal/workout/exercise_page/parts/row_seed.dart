/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/features/routines/models/log.dart';

/// The values a row that is not checked yet starts with: those of [planned];
/// with [sticky] (the gym mode option «valores da última série») and
/// [lastOfExercise], the values of that set; with [lastCheckedOfEntry], the
/// load of that set, which wins over the one of [lastOfExercise].
///
/// A text load of [lastOfExercise] seeds with [sticky] off as well: the plan
/// carries no text, and repeating the text of the last time is one touch
/// (RF-20). Numeric loads stay with [sticky], today's rule.
///
/// Always a new set of this workout: id, routine, slot entry and iteration
/// are the ones of [planned].
Log seedDraft({
  required Log planned,
  Log? lastCheckedOfEntry,
  Log? lastOfExercise,
  required bool sticky,
}) {
  final draft = planned.copyWith();
  final stickyValues = sticky && lastOfExercise != null;
  if (stickyValues) {
    draft
      ..repetitions = lastOfExercise.repetitions
      ..repetitionsUnitId = lastOfExercise.repetitionsUnitId
      ..repetitionsUnitObj = lastOfExercise.repetitionsUnitObj
      ..rir = lastOfExercise.rir;
  }
  if (stickyValues || _hasTextLoad(lastOfExercise)) {
    _copyLoad(from: lastOfExercise!, to: draft);
  }
  if (lastCheckedOfEntry != null) {
    _copyLoad(from: lastCheckedOfEntry, to: draft);
  }
  return draft;
}

bool _hasTextLoad(Log? log) => log != null && log.weightText != null && log.weightText!.isNotEmpty;

/// The load of [from]: the weight and its unit, or the text load with the
/// unit `texto` (RF-20) — and no text when [from] has none
void _copyLoad({required Log from, required Log to}) => to
  ..weight = from.weight
  ..weightUnitId = from.weightUnitId
  ..weightUnitObj = from.weightUnitObj
  ..weightText = from.weightText;
