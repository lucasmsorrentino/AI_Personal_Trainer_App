/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/models/routine.dart';
import 'package:wger/l10n/generated/app_localizations.dart';
import 'package:wger/personal/plan_cache/plan_cache.dart';

/// Whether the routine list (Workout tab) and the dashboard card have to
/// warn that this week's plan is missing.
///
/// Only the current routine counts: it is the one the gym mode starts from.
bool shouldWarnPlanNotDownloaded({required bool isOnline, required Routine? currentRoutine}) {
  return !isOnline && currentRoutine != null && !currentRoutine.isHydrated;
}

/// Non-blocking banner above the routine list and the dashboard card;
/// everything else stays usable. The copy comes from the l10n
/// (`planNotDownloadedWarning`).
class PlanNotDownloadedWarning extends StatelessWidget {
  const PlanNotDownloadedWarning({super.key});

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;

    return Card(
      color: colors.errorContainer,
      margin: const EdgeInsets.fromLTRB(10, 10, 10, 0),
      child: ListTile(
        leading: Icon(Icons.cloud_off, color: colors.onErrorContainer),
        title: Text(
          AppLocalizations.of(context).planNotDownloadedWarning,
          style: TextStyle(color: colors.onErrorContainer),
        ),
      ),
    );
  }
}

/// Restores routines from the [PlanCache] after a cold start.
///
/// The routine list arrives from PowerSync without its structure; each routine
/// that isn't hydrated yet is looked up once in the cache, in the background,
/// and handed to `onRestored` when a valid copy exists. `onRestored` returns
/// false when it couldn't apply the copy (e.g. the routine isn't in the state
/// yet), and the next emission looks it up again. Lookups never block the
/// stream: an absent or slow cache only means the routine stays as it was.
class PlanCacheRestorer {
  final _lookedUp = <int>{};

  void restore(
    PlanCache cache,
    Iterable<Routine> routines,
    bool Function(int routineId, Routine cached) onRestored,
  ) {
    for (final routine in routines) {
      final id = routine.id;
      if (id == null || routine.isHydrated || !_lookedUp.add(id)) {
        continue;
      }
      unawaited(
        cache.load(id).then((cached) {
          if (cached != null && !onRestored(id, cached)) {
            _lookedUp.remove(id);
          }
        }),
      );
    }
  }
}
