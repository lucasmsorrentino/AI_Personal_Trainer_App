/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:collection/collection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:logging/logging.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/parts/rest_events.dart';
import 'package:wger/personal/workout/exercise_page/parts/row_validation.dart';
import 'package:wger/personal/workout/exercise_page/row_drafts.dart';
import 'package:wger/personal/workout/exercise_page/set_check.dart';

final _logger = Logger('ExerciseTimer');

/// The whole count of the set [key] ended at [endedAt] (RF-05): the set is
/// stored with the values of its row ([rowDraftsProvider], which the start of
/// the count fills), as its check does, whether its screen is in view or not.
/// A new set starts its rest counted from [endedAt]; a rest that already ran
/// out does not start.
///
/// Nothing is stored when the row is gone or shows another exercise (it was
/// replaced during the count), when it is a set already stored with the
/// same values, or when its values can't be stored ([rowProblem], the rule of
/// the check: a text load emptied during the count): the row stays unchecked
/// with them, for the user to correct, and no rest starts. A failed write is logged: the row stays unchecked, with the
/// values of the count, for the user to check.
Future<void> storeTimedSet(Ref ref, {required String key, required DateTime endedAt}) async {
  final state = ref.read(gymStateProvider);
  final page = state.pages.firstWhereOrNull(
    (page) => page.slotPages.any((slotPage) => slotPage.key == key),
  );
  final row = page == null ? null : rowsOf(page, state).firstWhereOrNull((row) => row.key == key);
  final draft = ref.read(rowDraftsProvider)[key];
  if (page == null ||
      row == null ||
      draft == null ||
      draft.exerciseId != row.config.exerciseId ||
      draft.slotEntryId != row.config.slotEntryId ||
      (row.done && draft == row.logged) ||
      rowProblem(draft) != null) {
    return;
  }

  final Log? stored;
  try {
    stored = await storeSet(ref.read, page: page, row: row, draft: draft, at: endedAt);
  } catch (e, stack) {
    _logger.warning('Could not store the set $key at the end of its count', e, stack);
    return;
  }
  if (stored == null || draft.id != null || !ref.mounted) {
    return;
  }

  final checked = rowsOf(page, ref.read(gymStateProvider)).firstWhere((row) => row.key == key);
  startRestAfter(ref.read, page: page, row: checked, from: endedAt);
}
