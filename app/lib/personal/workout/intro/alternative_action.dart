/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';

/// What happens when the user picks an alternative of an exercise
/// (RF-18). The [context] is the one of the exercise screen, not of the
/// sheet: the action opens another screen, and the sheet's context stops
/// being valid the moment the sheet closes.
typedef AlternativePick =
    void Function(BuildContext context, SetRowInfo row, AlternativeRef alternative);

/// What happens when the user says he did another exercise. The same
/// [context] rule as [AlternativePick]; [row] is the first row of the
/// exercise on the screen.
typedef OtherExercisePick = void Function(BuildContext context, SetRowInfo row);

/// The touch on an alternative arrives here: the swap of the exercise. The type
/// stays nullable: a slot without an action is how the sheet drops the touch.
// ignore: unnecessary_nullable_for_final_variable_declarations -- the slot type is nullable by contract (T-109)
const AlternativePick? alternativeAction = pickAlternative;

/// The «I did another exercise» button calls this: opens the exercise search.
// ignore: unnecessary_nullable_for_final_variable_declarations -- the slot type is nullable by contract (T-109)
const OtherExercisePick? otherExerciseAction = pickOtherExercise;
