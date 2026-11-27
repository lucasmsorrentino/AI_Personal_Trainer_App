/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/personal/wellness/checkin/checkin_hooks.dart';
import 'package:wger/personal/wellness/closing/closing_hooks.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';
import 'package:wger/personal/workout/hooks/composite_workout_hooks.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';
import 'package:wger/personal/workout/rest/rest_hooks.dart';
import 'package:wger/personal/workout/version/version_hooks.dart';

/// The hooks the app runs with, in order: the version of the day takes out the
/// sets that do not enter before the exercise screen gathers those that stay,
/// and the rest follows. The sections of the start page and of the session page
/// come in this order too: the version selector, then the check-in card, and
/// the closing above the session form. A function because [VersionHooks] and
/// [RestHooks] read providers.
List<WorkoutHooks> installedWorkoutHooks(Ref ref) => [
  VersionHooks(ref),
  const ExercisePageHooks(),
  RestHooks(ref),
  AlternativesHooks(),
  CheckInHooks(),
  ClosingHooks(),
];

/// When not null, used instead of [installedWorkoutHooks]. The test setup sets
/// it to an empty list, so the wger tests keep testing the wger screens.
@visibleForTesting
List<WorkoutHooks>? debugInstalledWorkoutHooks;

/// The hooks the gym mode asks, all installed ones as one
final workoutHooksProvider = Provider<WorkoutHooks>(
  (ref) => CompositeWorkoutHooks(debugInstalledWorkoutHooks ?? installedWorkoutHooks(ref)),
);
