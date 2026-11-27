/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/version/version_hooks.dart';
import 'package:wger/personal/workout/version/version_strings.dart';

/// The version of the day on the start page of the gym mode (RF-17): one
/// option per version, with the exercises it shows and the chosen one
/// checked.
///
/// Mounting also brings back the choice stored for the workout being
/// opened, so closing and reopening the app on the same day keeps the
/// version. The restore runs even on a day without a choice: it is what
/// resets a version left over from an earlier workout.
class VersionSelector extends ConsumerStatefulWidget {
  const VersionSelector({super.key});

  @override
  ConsumerState<VersionSelector> createState() => _VersionSelectorState();
}

class _VersionSelectorState extends ConsumerState<VersionSelector> {
  @override
  void initState() {
    super.initState();
    // The store answers asynchronously, which already moves the restore out
    // of the build phase; the choice belongs to the workout, so it applies
    // whether this widget stays mounted or not.
    unawaited(ref.read(selectedVersionProvider.notifier).restoreCurrentWorkout());
  }

  @override
  Widget build(BuildContext context) {
    final slots = ref.watch(gymStateProvider).dayDataGym.slots;
    if (!versionChoiceOffered(slots)) {
      return const SizedBox.shrink();
    }

    final counts = exerciseCountByVersion(slots);
    final selected = ref.watch(selectedVersionProvider);
    final strings = VersionStrings.of(context);

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
          child: Align(
            alignment: AlignmentDirectional.centerStart,
            child: Text(strings.title, style: Theme.of(context).textTheme.titleSmall),
          ),
        ),
        for (final version in PlanVersion.values)
          ListTile(
            key: ValueKey('version-choice-${version.name}'),
            dense: true,
            title: Text(
              switch (version) {
                PlanVersion.short => strings.short(counts[version]!),
                PlanVersion.medium => strings.medium(counts[version]!),
                PlanVersion.full => strings.full(counts[version]!),
              },
            ),
            trailing: selected == version ? const Icon(Icons.check) : null,
            onTap: () => ref.read(selectedVersionProvider.notifier).pick(version),
          ),
      ],
    );
  }
}
