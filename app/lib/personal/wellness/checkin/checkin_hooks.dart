/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/wellness/checkin/checkin_card.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';

/// Puts the pre-workout check-in (RF-07) on the start page of the workout.
class CheckInHooks extends WorkoutHooks {
  final _memory = CheckInMemory();

  CheckInHooks();

  @override
  List<Widget> startPageSections(BuildContext context) => [CheckInCard(memory: _memory)];

  @override
  void onWorkoutCleared() => _memory.reset();
}
