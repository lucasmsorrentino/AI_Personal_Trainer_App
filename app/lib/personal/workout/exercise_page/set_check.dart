/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show ProviderListenable;
import 'package:logging/logging.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_notifier.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/row_drafts.dart';

/// Reads a provider: the `read` of a widget's ref or of a provider's ref, so
/// the check of a row and the end of a count share one way to store a set.
typedef ProviderRead = T Function<T>(ProviderListenable<T> provider);

/// The sets whose write is running, by key: a second check of the same set
/// meanwhile (its check and the end of its count at once) stores nothing.
final _storingSetsProvider = Provider<Set<String>>((ref) => <String>{});

final _logger = Logger('SetCheck');

/// [at] as the log writes it: ISO 8601 with its offset from UTC, so the line
/// says in which zone the write happened
String _stamp(DateTime at) {
  final offset = at.timeZoneOffset;
  final sign = offset.isNegative ? '-' : '+';
  final hours = offset.inHours.abs().toString().padLeft(2, '0');
  final minutes = (offset.inMinutes.abs() % 60).toString().padLeft(2, '0');
  return '${at.toIso8601String()}$sign$hours:$minutes';
}

/// Stores [draft] as the set [row] of [page], as its check does: a new set
/// with the date [at] (now by default), or the same set again when [draft]
/// was stored before. Then the row is marked done, its changes are dropped
/// and, for a new set, its load carries to the rows of the same entry not
/// checked yet.
///
/// Returns the set stored, or null when a write of the same set was already
/// running (nothing is done then). A failed write throws; the row stays as
/// it was.
///
/// The log has one line per check, at INFO when the set is stored (the slot
/// entry, the number of the set, the time and «new» or «edit»), at WARNING
/// when the write fails (the same identifiers and the type of the error) and
/// at INFO when the check is ignored. No load, repetitions or other data go
/// into it.
Future<Log?> storeSet(
  ProviderRead read, {
  required PageEntry page,
  required SetRowInfo row,
  required Log draft,
  DateTime? at,
}) async {
  final storing = read(_storingSetsProvider);
  if (!storing.add(row.key)) {
    _logger.info(
      'Set check ignored: slot entry ${row.config.slotEntryId}, set ${row.number}, '
      'already being stored',
    );
    return null;
  }
  try {
    // Read before the write: the screen may be gone when it ends
    final gym = read(gymStateProvider.notifier);
    final drafts = read(rowDraftsProvider.notifier);
    final logs = read(workoutLogProvider);
    final state = read(gymStateProvider);
    final isNew = draft.id == null;
    final stored = isNew ? draft.copyWith(date: at ?? clock.now()) : draft.copyWith();
    final sameEntry = [
      for (final other in rowsOf(page, state))
        if (!other.done &&
            other.key != row.key &&
            other.config.slotEntryId == row.config.slotEntryId)
          other.key,
    ];

    try {
      if (isNew) {
        await logs.addEntry(stored, dayId: state.dayId);
      } else {
        await logs.updateEntry(stored);
      }
    } catch (e) {
      _logger.warning(
        'Set write failed: slot entry ${row.config.slotEntryId}, set ${row.number}, '
        'error ${e.runtimeType}',
      );
      rethrow;
    }
    _logger.info(
      'Set stored: slot entry ${row.config.slotEntryId}, set ${row.number}, '
      'at ${_stamp(clock.now())}, ${isNew ? 'new' : 'edit'}',
    );

    gym.markSlotPageAsDone(row.key, isDone: true, log: stored);
    drafts.remove(row.key);
    if (isNew) {
      // The rows not checked yet; those without a draft take the load from
      // their seed (lastCheckedOfEntry)
      drafts.carryLoad(stored, sameEntry);
    }
    return stored;
  } finally {
    storing.remove(row.key);
  }
}
