/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state.dart';

/// Points where the wger gym mode asks the fork's own code what to do.
///
/// Every member has a default that keeps the wger behaviour, so a hook only
/// overrides what it changes. See `lib/personal/workout/README.md`.
abstract class WorkoutHooks {
  const WorkoutHooks();

  /// Rearranges the pages of the workout, at the end of
  /// `GymStateNotifier.calculatePages`. Default: the same list.
  ///
  /// One index, one screen: slot pages that share a page index are one
  /// screen, which [exercisePage] has to draw.
  List<PageEntry> arrangePages(List<PageEntry> pages) => pages;

  /// The one screen of a page of type [PageType.set], or null for the wger
  /// screens, one per [SlotPageEntry]. Default: null.
  Widget? exercisePage(BuildContext context, PageController controller, PageEntry page) => null;

  /// Whether the fork's own code takes over the workout notification: the
  /// wger controller then shows, schedules and cancels nothing. Default: false.
  bool get replacesWorkoutNotification => false;

  /// Widgets on top of the list of the start page. Default: none.
  List<Widget> startPageSections(BuildContext context) => const [];

  /// Widgets above the session form. Default: none.
  List<Widget> sessionPageSections(BuildContext context) => const [];

  /// Called once the session form saved, before moving on. Default: nothing.
  Future<void> onSessionSaved(WidgetRef ref) async {}

  /// Called when the user starts the workout, with the state just started.
  /// Default: nothing.
  void onWorkoutStarted(GymModeState state) {}

  /// Called when the gym state is cleared. Default: nothing.
  void onWorkoutCleared() {}
}
