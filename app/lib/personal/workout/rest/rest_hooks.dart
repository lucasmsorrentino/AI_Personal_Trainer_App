/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/rest/rest_notice.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';

/// The rest of the exercise screen (RF-04) in the gym mode: ending the
/// workout also ends the rest and cancels the notice that was scheduled for
/// its end. It is installed with the other hooks in `installedWorkoutHooks`
/// (`installed_hooks.dart`).
class RestHooks extends WorkoutHooks {
  RestHooks(this._ref);

  final Ref _ref;

  @override
  void onWorkoutCleared() {
    _ref.read(restProvider.notifier).end();
    _ref.read(restNoticeProvider).update();
  }
}
