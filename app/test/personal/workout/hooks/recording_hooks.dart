/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';

/// A test hook: does what it is told and writes down every callback it gets,
/// as `<name>.<member>`, in [calls].
class RecordingHooks extends WorkoutHooks {
  final String name;
  final List<String> calls;
  final List<PageEntry> Function(List<PageEntry>)? arrange;
  final Widget? Function(PageEntry page)? drawExercise;
  final bool replacesNotification;
  final List<Widget> startSections;
  final List<Widget> sessionSections;

  /// Whether the callbacks throw, after writing themselves down
  final bool throwing;

  /// The states [onWorkoutStarted] got
  final startedStates = <GymModeState>[];

  RecordingHooks({
    this.name = 'hook',
    List<String>? calls,
    this.arrange,
    this.drawExercise,
    this.replacesNotification = false,
    this.startSections = const [],
    this.sessionSections = const [],
    this.throwing = false,
  }) : calls = calls ?? [];

  void _record(String member) {
    calls.add('$name.$member');
    if (throwing) {
      throw StateError('HOOK-FAILURE in $name.$member');
    }
  }

  @override
  List<PageEntry> arrangePages(List<PageEntry> pages) => arrange?.call(pages) ?? pages;

  @override
  Widget? exercisePage(BuildContext context, PageController controller, PageEntry page) =>
      drawExercise?.call(page);

  @override
  bool get replacesWorkoutNotification => replacesNotification;

  @override
  List<Widget> startPageSections(BuildContext context) => startSections;

  @override
  List<Widget> sessionPageSections(BuildContext context) => sessionSections;

  @override
  Future<void> onSessionSaved(WidgetRef ref) async => _record('onSessionSaved');

  @override
  void onWorkoutStarted(GymModeState state) {
    startedStates.add(state);
    _record('onWorkoutStarted');
  }

  @override
  void onWorkoutCleared() => _record('onWorkoutCleared');
}
