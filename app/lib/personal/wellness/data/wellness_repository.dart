/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:powersync/powersync.dart' as ps;
import 'package:wger/features/measurements/models/measurement_category.dart';
import 'package:wger/features/measurements/models/measurement_entry.dart';
import 'package:wger/features/measurements/providers/measurement_repository.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';

/// Namespace of the UUIDs v5 of the categories and measurements written here.
/// Shared with the Coach service, which reads the same rows.
const _namespace = '7d3c2a10-5b64-5e1f-8a92-3c4d5e6f7a81';

/// How many entries of a category are read to find the rows a check-in saved
/// before. They are the newest of the day, so this is far more than needed.
const _lookback = 1000;

const _longestNote = 100;

enum _Kind {
  sleep('sleep', 'Check-in: sono', '1–5', 1, 5),
  energy('energy', 'Check-in: energia', '1–5', 1, 5),
  pain('pain', 'Dor', '0–10', 0, 10),
  effort('effort', 'Esforço da sessão', '0–10', 0, 10);

  final String key;
  final String name;
  final String unit;
  final int min;
  final int max;
  const _Kind(this.key, this.name, this.unit, this.min, this.max);
}

/// A measurement to store: one answered item, before ids and dates.
class _Row {
  final _Kind kind;
  final int index;
  final int value;
  final String notes;
  final Pain? pain;

  const _Row(this.kind, this.index, this.value, {this.notes = '', this.pain});
}

/// Writes the check-in and the closing as wger measurements, through the
/// [MeasurementRepository] only, so the sync takes them to the server. The
/// format is in the README of this folder.
///
/// Saving again the same check-in (same routine, day and local date) rewrites
/// its rows: the ones that exist are updated in place, new ones are added and
/// the ones no longer in the answer are removed. An item left unanswered
/// writes nothing and leaves what was stored for it as it is.
class WellnessRepository {
  final MeasurementRepository _measurements;
  final String _userId;

  WellnessRepository(this._measurements, {required String userId}) : _userId = userId;

  Future<void> saveCheckIn(
    CheckIn checkIn, {
    required DateTime at,
    required int routineId,
    required int dayId,
  }) => _save(
    'pre',
    [
      if (checkIn.sleep != null) _Row(_Kind.sleep, 0, checkIn.sleep!),
      if (checkIn.energy != null) _Row(_Kind.energy, 0, checkIn.energy!),
    ],
    checkIn.pains,
    at,
    routineId,
    dayId,
  );

  Future<void> saveClosing(
    Closing closing, {
    required DateTime at,
    required int routineId,
    required int dayId,
  }) => _save(
    'post',
    [if (closing.effort != null) _Row(_Kind.effort, 0, closing.effort!)],
    closing.pains,
    at,
    routineId,
    dayId,
  );

  Future<void> _save(
    String moment,
    List<_Row> answered,
    List<Pain>? pains,
    DateTime at,
    int routineId,
    int dayId,
  ) async {
    final rows = [
      ...answered,
      if (pains != null)
        if (pains.isEmpty)
          const _Row(_Kind.pain, 0, 0)
        else
          for (var i = 0; i < pains.length; i++)
            _Row(_Kind.pain, i, pains[i].intensity, notes: pains[i].note, pain: pains[i]),
    ];
    _validate(rows);

    final kinds = {for (final row in rows) row.kind};
    for (final kind in kinds) {
      await _measurements.addLocalDriftCategory(
        MeasurementCategory(
          id: _categoryId(kind),
          name: kind.name,
          unit: kind.unit,
          metricType: MetricType.custom,
        ),
      );
    }

    final date = _localDate(at);
    String rowId(_Kind kind, int index) => ps.uuid.v5(
      _namespace,
      '$_userId:${kind.key}:$moment:$routineId:$dayId:$date:$index',
    );

    for (final kind in kinds) {
      final stored = {
        for (final entry
            in await _measurements.watchEntries(_categoryId(kind), limit: _lookback).first)
          entry.id,
      };
      final wanted = <String>{};

      for (final row in rows.where((row) => row.kind == kind)) {
        final id = rowId(kind, row.index);
        wanted.add(id);
        final entry = MeasurementEntry(
          id: id,
          categoryId: _categoryId(kind),
          date: at,
          value: row.value,
          notes: row.notes,
          extraData: {
            'personal': 1,
            'moment': moment,
            'routine': routineId,
            'day': dayId,
            if (row.pain != null) 'region': row.pain!.region.wire,
            if (row.pain != null) 'side': row.pain!.side.wire,
          },
        );
        if (stored.contains(id)) {
          await _measurements.updateLocalDrift(entry);
        } else {
          await _measurements.addLocalDrift(entry);
        }
      }

      // Rows of this check-in that the answer no longer has. Indexes are
      // contiguous from 0, so there are at most as many as stored rows.
      for (var i = 0; i < stored.length; i++) {
        final id = rowId(kind, i);
        if (stored.contains(id) && !wanted.contains(id)) {
          await _measurements.deleteLocalDrift(id);
        }
      }
    }
  }

  String _categoryId(_Kind kind) => ps.uuid.v5(_namespace, '$_userId:personal:${kind.key}');

  /// The day the device has at [at], as the contract writes it.
  String _localDate(DateTime at) {
    final local = at.toLocal();
    String two(int n) => n.toString().padLeft(2, '0');
    return '${local.year.toString().padLeft(4, '0')}-${two(local.month)}-${two(local.day)}';
  }

  void _validate(List<_Row> rows) {
    for (final row in rows) {
      final pain = row.pain;
      if (pain != null) {
        if (pain.intensity < 1 || pain.intensity > 10) {
          throw ArgumentError.value(pain.intensity, 'intensity', 'must be from 1 to 10');
        }
        if (pain.note.length > _longestNote) {
          throw ArgumentError.value(pain.note.length, 'note', 'at most $_longestNote characters');
        }
      } else if (row.value < row.kind.min || row.value > row.kind.max) {
        throw ArgumentError.value(
          row.value,
          row.kind.key,
          'must be from ${row.kind.min} to ${row.kind.max}',
        );
      }
    }
  }
}
