/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/i18n.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/number_field.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_cell.dart';
import 'package:wger/personal/workout/repetition_units.dart';

/// The repetitions of [row]: a numeric field, with the unit after the number
/// when it is not «repetitions» (seconds, minutes…). A set in seconds gets
/// the execution timer beside the field, see [TimedRepsCell].
class RepsCell extends StatelessWidget {
  const RepsCell({
    super.key,
    required this.row,
    required this.draft,
    required this.onChanged,
    required this.onCheck,
  });

  final SetRowInfo row;

  /// The values the row shows
  final Log draft;

  /// The repetitions typed, null when the field is empty
  final ValueChanged<num?> onChanged;

  /// Checks the row, as its check does. Not used: the end of the count of a
  /// set in seconds is the workout's (`exerciseTimerProvider`), so it stores
  /// the set with the screen of another exercise in view too
  final VoidCallback onCheck;

  @override
  Widget build(BuildContext context) {
    final unit = draft.repetitionsUnitObj;
    if (isSecondsRow(unitId: draft.repetitionsUnitId, unit: unit)) {
      return TimedRepsCell(row: row, draft: draft, onChanged: onChanged);
    }

    final showUnit = unit != null && unit.id != REP_UNIT_REPETITIONS_ID;

    return NumberField(
      key: ValueKey('reps-${row.key}'),
      value: draft.repetitions,
      suffixText: showUnit ? getServerStringTranslation(unit.name, context) : null,
      onChanged: onChanged,
    );
  }
}
