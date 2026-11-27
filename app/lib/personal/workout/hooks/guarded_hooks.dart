/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:logging/logging.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';

final _logger = Logger('WorkoutHooks');

/// The callbacks as the wger code calls them: an exception is logged and the
/// workout goes on.
extension GuardedWorkoutHooks on WorkoutHooks {
  Future<void> notifySessionSaved(WidgetRef ref) async {
    try {
      await onSessionSaved(ref);
    } catch (e, stack) {
      _logger.warning('onSessionSaved failed, moving on', e, stack);
    }
  }

  void notifyWorkoutStarted(GymModeState state) =>
      _guard('onWorkoutStarted', () => onWorkoutStarted(state));

  void notifyWorkoutCleared() => _guard('onWorkoutCleared', onWorkoutCleared);

  void _guard(String member, void Function() call) {
    try {
      call();
    } catch (e, stack) {
      _logger.warning('$member failed, moving on', e, stack);
    }
  }
}
