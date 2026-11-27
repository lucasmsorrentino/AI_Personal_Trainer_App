/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/workout/hooks/guarded_hooks.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';

/// Several [WorkoutHooks] acting as one, in the order they were installed:
///
/// - [arrangePages] chains, the output of one is the input of the next;
/// - [exercisePage]: the first one that draws the page wins;
/// - [replacesWorkoutNotification]: true if any one replaces it;
/// - the lists of widgets are concatenated;
/// - the callbacks reach every hook, one that throws doesn't stop the others.
class CompositeWorkoutHooks extends WorkoutHooks {
  final List<WorkoutHooks> hooks;

  const CompositeWorkoutHooks(this.hooks);

  @override
  List<PageEntry> arrangePages(List<PageEntry> pages) =>
      hooks.fold(pages, (arranged, hook) => hook.arrangePages(arranged));

  @override
  Widget? exercisePage(BuildContext context, PageController controller, PageEntry page) {
    for (final hook in hooks) {
      final drawn = hook.exercisePage(context, controller, page);
      if (drawn != null) {
        return drawn;
      }
    }
    return null;
  }

  @override
  bool get replacesWorkoutNotification => hooks.any((hook) => hook.replacesWorkoutNotification);

  @override
  List<Widget> startPageSections(BuildContext context) => [
    for (final hook in hooks) ...hook.startPageSections(context),
  ];

  @override
  List<Widget> sessionPageSections(BuildContext context) => [
    for (final hook in hooks) ...hook.sessionPageSections(context),
  ];

  @override
  Future<void> onSessionSaved(WidgetRef ref) async {
    for (final hook in hooks) {
      await hook.notifySessionSaved(ref);
    }
  }

  @override
  void onWorkoutStarted(GymModeState state) {
    for (final hook in hooks) {
      hook.notifyWorkoutStarted(state);
    }
  }

  @override
  void onWorkoutCleared() {
    for (final hook in hooks) {
      hook.notifyWorkoutCleared();
    }
  }
}
