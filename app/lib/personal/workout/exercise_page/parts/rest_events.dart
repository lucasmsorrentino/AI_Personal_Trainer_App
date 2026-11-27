/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/set_check.dart';
import 'package:wger/personal/workout/rest/rest_notice.dart';
import 'package:wger/personal/workout/rest/rest_plan.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';

/// Called once a new set of [page] was stored by its check, with the row as
/// it is after the check. Not called for a correction.
///
/// Starts the rest the set asks for, see [startRestAfter].
void onSetChecked(WidgetRef ref, {required PageEntry page, required SetRowInfo row}) =>
    startRestAfter(ref.read, page: page, row: row);

/// Starts the rest the new set [row] of [page] asks for ([restAfter]),
/// counted from [from] (now by default; the end of the count for a set the
/// execution timer stored): a new rest replaces whatever is running, and no
/// rest to take, or one that already ran out, ends the running one without
/// an alert. Reading the notice scheduler here keeps it alive from the first
/// rest on, watching for the app going to the background.
void startRestAfter(
  ProviderRead read, {
  required PageEntry page,
  required SetRowInfo row,
  DateTime? from,
}) {
  read(restNoticeProvider);
  final state = read(gymStateProvider);
  final decision = restDecisionAfter(page: page, row: row, state: state);
  final rest = decision.duration;
  if (rest == null) {
    read(restProvider.notifier).end();
    return;
  }

  read(restProvider.notifier).start(
    setKey: row.key,
    duration: rest,
    transition: decision.isTransition,
    startedAt: from,
  );
}
