/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:collection/collection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_repository.dart';

/// What the user changed in the rows of the running workout, by the key of
/// the set. A row without an entry here shows its stored set or its seed.
///
/// A new workout (a new start of the gym state) starts without changes.
final rowDraftsProvider = NotifierProvider<RowDrafts, Map<String, Log>>(RowDrafts.new);

class RowDrafts extends Notifier<Map<String, Log>> {
  /// The keys whose draft the person gave a load to — the field of the load,
  /// the text load or the unit (`setLoad`). The load of a set checked later
  /// does not replace what they typed (T-199); a draft born of a repetitions
  /// or RiR edit only keeps receiving it.
  Set<String> _loadTyped = {};

  @override
  Map<String, Log> build() {
    ref.watch(gymStateProvider.select((state) => state.workoutStart));
    // A new workout starts without changes — the typed loads as well
    _loadTyped = {};
    return const {};
  }

  /// The row [key] now shows [draft]
  void set(String key, Log draft) => state = {...state, key: draft};

  /// The row [key] now shows [draft], whose load the person set. The load
  /// cells write here; the repetitions and RiR cells write through [set].
  void setLoad(String key, Log draft) {
    _loadTyped.add(key);
    set(key, draft);
  }

  /// The row [key] goes back to its stored set or its seed
  void remove(String key) {
    _loadTyped.remove(key);
    state = {...state}..remove(key);
  }

  /// The load of the set [from], just checked, reaches the drafts of [keys]
  /// — value and unit, or the text load with its unit (RF-20), a null text
  /// included: what stays is what [from] carries, not what the row had.
  /// The drafts whose load the person set ([setLoad]) keep what they typed:
  /// a draft born of repetitions or RiR only takes the carried load.
  void carryLoad(Log from, Iterable<String> keys) {
    final changed = {
      for (final key in keys)
        if (!_loadTyped.contains(key))
          if (state[key] case final draft?)
            key: draft.copyWith()
              ..weight = from.weight
              ..weightUnitId = from.weightUnitId
              ..weightUnitObj = from.weightUnitObj
              ..weightText = from.weightText,
    };
    if (changed.isNotEmpty) {
      state = {...state, ...changed};
    }
  }
}

/// The set logged last for an exercise before `before` (the start of the
/// running workout), in any routine; null if there is none. For «valores da
/// última série»: the sets of this workout are left out, so checking a set
/// does not change the seed of the other rows (only its load carries
/// through the seed, `lastCheckedOfEntry`, and `seedDraft`).
final lastExerciseLogBeforeProvider = StreamProvider.autoDispose
    .family<Log?, ({int exerciseId, DateTime before})>(
      (ref, arg) => ref
          .watch(workoutLogRepositoryProvider)
          .watchLogsByExerciseDrift(exerciseId: arg.exerciseId)
          .map((logs) => logs.firstWhereOrNull((log) => log.date.isBefore(arg.before))),
    );
