/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/features/routines/models/repetition_unit.dart';

/// The id of the repetition unit «Seconds» on the wger server: the sets in
/// this unit are the ones counted by the execution timer (RF-05).
const repetitionUnitSecondsId = 3;

/// Whether a row counts in seconds (RF-05): its repetition unit is the
/// server's «Seconds» ([repetitionUnitSecondsId]), read from the id — the
/// object may not be loaded, only the id came with the plan. The one rule
/// for the instruction, the cell and the count; no name matching (T-144).
bool isSecondsRow({int? unitId, RepetitionUnit? unit}) =>
    (unit?.id ?? unitId) == repetitionUnitSecondsId;
