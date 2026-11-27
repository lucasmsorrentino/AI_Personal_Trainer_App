/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:material_ui/material_ui.dart';
import 'package:wger/personal/workout/sequence/sequence_strings.dart';

/// The «Próximo treino» mark, where the wger screens showed the «today» icon.
class NextWorkoutBadge extends StatelessWidget {
  const NextWorkoutBadge({super.key});

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: scheme.primaryContainer,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Text(
        SequenceStrings.of(context).nextWorkout,
        style: Theme.of(
          context,
        ).textTheme.labelMedium?.copyWith(color: scheme.onPrimaryContainer),
      ),
    );
  }
}

/// The notice after the last workout of the last turn: the mesocycle is over
/// and the next plan comes from the Coach.
class MesocycleOverNotice extends StatelessWidget {
  const MesocycleOverNotice({super.key});

  @override
  Widget build(BuildContext context) {
    return ListTile(
      leading: const Icon(Icons.flag_outlined),
      title: Text(SequenceStrings.of(context).mesocycleOver),
    );
  }
}
