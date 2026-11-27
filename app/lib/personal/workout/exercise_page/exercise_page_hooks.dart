/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page.dart';
import 'package:wger/personal/workout/exercise_page/parts/rest_events.dart' as rest_events;
import 'package:wger/personal/workout/hooks/page_arrangement.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';

/// The gym mode with one screen per exercise, see [ExercisePage]: the sets of
/// an exercise share one page index, without the overview and rest screens
/// of wger, and the screen draws every exercise page.
class ExercisePageHooks extends WorkoutHooks {
  const ExercisePageHooks({this.onSetChecked = rest_events.onSetChecked});

  /// Handed to every [ExercisePage]; [rest_events.onSetChecked] in the app
  final SetCheckedCallback onSetChecked;

  @override
  List<PageEntry> arrangePages(List<PageEntry> pages) => onePagePerExercise(pages);

  /// The exercise screen for every exercise page. A page without sets takes
  /// no page index (`lib/personal/workout/README.md`) and is left to wger.
  @override
  Widget? exercisePage(BuildContext context, PageController controller, PageEntry page) =>
      page.type == PageType.set && page.slotPages.isNotEmpty
      ? ExercisePage(controller: controller, page: page, onSetChecked: onSetChecked)
      : null;

  @override
  bool get replacesWorkoutNotification => true;
}
