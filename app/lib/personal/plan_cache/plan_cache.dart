/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:logging/logging.dart';
import 'package:path_provider/path_provider.dart';
import 'package:timezone/timezone.dart' as tz;
import 'package:wger/features/routines/models/day_data.dart';
import 'package:wger/features/routines/models/routine.dart';

/// Zone that defines "this week" for the cached plan.
const planCacheZone = 'America/Sao_Paulo';

/// Raw storage of the cached plans, one opaque string per routine.
abstract class PlanCacheStore {
  Future<String?> read(int routineId);

  Future<void> write(int routineId, String data);
}

/// Stores each routine's plan as a JSON file in [directory].
///
/// The directory is resolved lazily, so building the store needs no platform
/// channel; see [FilePlanCacheStore.appSupport].
class FilePlanCacheStore implements PlanCacheStore {
  FilePlanCacheStore(this.directory);

  /// `<application support>/personal_plan_cache/`, next to the PowerSync DB.
  factory FilePlanCacheStore.appSupport() => FilePlanCacheStore(() async {
    final base = await getApplicationSupportDirectory();
    return Directory('${base.path}${Platform.pathSeparator}personal_plan_cache');
  });

  final Future<Directory> Function() directory;

  Future<File> _file(int routineId) async {
    final dir = await directory();
    return File('${dir.path}${Platform.pathSeparator}routine_$routineId.json');
  }

  @override
  Future<String?> read(int routineId) async {
    final file = await _file(routineId);
    try {
      return await file.readAsString();
    } on PathNotFoundException {
      return null;
    }
  }

  @override
  Future<void> write(int routineId, String data) async {
    final file = await _file(routineId);
    await file.parent.create(recursive: true);

    // Write aside and rename, so a process killed mid-write never leaves a
    // truncated plan behind
    final temp = File('${file.path}.tmp');
    await temp.writeAsString(data, flush: true);
    await temp.rename(file.path);
  }
}

/// On-device copy of a routine's structure and computed date sequences.
///
/// The wger app fetches both via REST and keeps them only in memory, so after
/// the process dies the routine can't be opened without network. This keeps
/// the three raw responses on the device, with an explicit expiry: the copy is
/// valid for the current and the next week (Monday to Sunday, in
/// [planCacheZone]).
///
/// Never throws: a broken cache must not break hydration with network, and a
/// missing, corrupt or expired copy just reads as "not downloaded".
class PlanCache {
  PlanCache(this._store, {DateTime Function()? clock}) : _clock = clock ?? DateTime.now;

  static const formatVersion = 1;

  final _logger = Logger('PlanCache');
  final PlanCacheStore _store;
  final DateTime Function() _clock;

  /// Stores the raw `structure`, `date-sequence-display` and
  /// `date-sequence-gym` responses of [routineId].
  Future<void> store(
    int routineId, {
    required Object? structure,
    required Object? dayData,
    required Object? dayDataGym,
  }) async {
    try {
      final now = _clock();
      final data = {
        'format': formatVersion,
        'routine': routineId,
        'fetched_at': planCacheZoned(now).toIso8601String(),
        'valid_until': planCacheValidUntil(now).toIso8601String(),
        'structure': structure,
        'date_sequence_display': dayData,
        'date_sequence_gym': dayDataGym,
      };
      await _store.write(routineId, jsonEncode(data));
      _logger.fine('Stored plan of routine $routineId, valid until ${data['valid_until']}');
    } catch (e, s) {
      _logger.warning('Could not store the plan of routine $routineId', e, s);
    }
  }

  /// The hydrated routine from the cache, or null when there is no valid copy.
  Future<Routine?> load(int routineId) async {
    try {
      final raw = await _store.read(routineId);
      if (raw == null) {
        return null;
      }

      final data = jsonDecode(raw) as Map<String, dynamic>;
      if (data['format'] != formatVersion || data['routine'] != routineId) {
        _logger.info('Ignoring cached plan of routine $routineId: unknown format or routine');
        return null;
      }

      final validUntil = DateTime.parse(data['valid_until'] as String);
      if (!_clock().isBefore(validUntil)) {
        _logger.info('Cached plan of routine $routineId expired at ${data['valid_until']}');
        return null;
      }

      final routine = Routine.fromJson(data['structure'] as Map<String, dynamic>);
      routine.dayData = [
        for (final entry in data['date_sequence_display'] as List<dynamic>)
          DayData.fromJson(entry as Map<String, dynamic>),
      ];
      routine.dayDataGym = [
        for (final entry in data['date_sequence_gym'] as List<dynamic>)
          DayData.fromJson(entry as Map<String, dynamic>),
      ];
      routine.isHydrated = true;
      return routine;
    } catch (e, s) {
      _logger.warning('Could not read the cached plan of routine $routineId', e, s);
      return null;
    }
  }
}

/// [instant] in [planCacheZone].
///
/// Falls back to the zone's fixed offset (-03:00, no daylight saving since
/// 2019) when the time zone database hasn't been initialised.
tz.TZDateTime planCacheZoned(DateTime instant) {
  tz.Location location;
  try {
    location = tz.getLocation(planCacheZone);
  } on tz.LocationNotFoundException {
    location = tz.Location(
      planCacheZone,
      const [],
      const [],
      const [tz.TimeZone(Duration(hours: -3), isDst: false, abbreviation: '-03')],
    );
  }
  return tz.TZDateTime.from(instant, location);
}

/// End (exclusive) of the week after the one containing [now]: the Monday,
/// 00:00 in [planCacheZone], two weeks after this week's Monday.
tz.TZDateTime planCacheValidUntil(DateTime now) {
  final local = planCacheZoned(now);
  final daysSinceMonday = local.weekday - DateTime.monday;
  return tz.TZDateTime(local.location, local.year, local.month, local.day - daysSinceMonday + 14);
}

final planCacheProvider = Provider<PlanCache>(
  (ref) => PlanCache(FilePlanCacheStore.appSupport()),
);
