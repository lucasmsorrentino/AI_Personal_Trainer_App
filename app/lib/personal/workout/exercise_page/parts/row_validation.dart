/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/validators.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/personal/text_load/form/text_load_strings.dart';

/// What keeps a draft of a row from being stored (see [rowProblem])
enum RowProblem {
  /// The unit is `texto` and the text is empty
  emptyLoad,

  /// The unit is `texto` and the text is over [Log.maxWeightTextChars]
  tooLongLoad,

  /// A set without repetitions and without load (the rule of wger)
  incomplete,
}

/// What keeps [draft] from being stored, or null when it can be. Every
/// write of a set passes here: the check of the row ([rowError]) and the end
/// of a count of the execution timer, which has no screen to warn on.
///
/// With the unit `texto` (RF-20) the load is the text: 1 to
/// [Log.maxWeightTextChars] characters once the ends are trimmed — the check
/// itself enforces the cap, so a text that arrived without passing through
/// the field (a seed of the last set) is refused too. With any other unit,
/// the rule of wger for a set without repetitions and without load.
RowProblem? rowProblem(Log draft) {
  // The drafts of a row carry their unit object: chosen in the menu, seeded
  // or carried from a stored set, which the repository reads with its units
  if (isTextWeightUnit(draft.weightUnitObj)) {
    final text = (draft.weightText ?? '').trim();
    if (text.isEmpty) {
      return RowProblem.emptyLoad;
    }
    // Code points, the unit in which Python and Postgres measure a text; the
    // UTF-16 length would count a symbol like U+1F7E2 twice
    if (text.runes.length > Log.maxWeightTextChars) {
      return RowProblem.tooLongLoad;
    }
    return null;
  }
  return isWorkoutLogComplete(repetitions: draft.repetitions, weight: draft.weight)
      ? null
      : RowProblem.incomplete;
}

/// The warning that keeps [draft] from being stored ([rowProblem]), or null
/// when it can be. An empty text load asks for the load instead of storing.
String? rowError(BuildContext context, Log draft) => switch (rowProblem(draft)) {
  null => null,
  RowProblem.emptyLoad => TextLoadStrings.of(context).emptyLoad,
  RowProblem.tooLongLoad => TextLoadStrings.of(context).tooLongLoad,
  RowProblem.incomplete => AppLocalizations.of(context).weightOrRepsRequired,
};
