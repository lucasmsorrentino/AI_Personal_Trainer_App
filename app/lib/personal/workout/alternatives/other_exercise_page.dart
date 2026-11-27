/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:material_ui/material_ui.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/exercises/widgets/autocompleter.dart';
import 'package:wger/personal/workout/alternatives/alternatives_strings.dart';

/// What the search of «Fiz outro exercício» closes with: the exercise chosen
/// and whether it is done the same way as the exercise of the plan.
class OtherExerciseChoice {
  const OtherExerciseChoice(this.exercise, {required this.sameWay});

  final Exercise exercise;

  /// The answer to the question of the page (T-142)
  final bool sameWay;
}

/// The full screen search of «Fiz outro exercício». After the choice the
/// page asks whether the exercise chosen is done the same way as
/// [planExercise], with [planInstruction] below the question, and closes
/// with the [OtherExerciseChoice]; it closes with nothing when the user
/// leaves by the «X», before or after the choice.
class OtherExercisePage extends StatefulWidget {
  const OtherExercisePage({
    super.key,
    required this.current,
    required this.planExercise,
    this.planInstruction = '',
  });

  /// The exercise of the screen the user came from
  final Exercise current;

  /// The exercise the plan wrote for the rows: [current] itself, or the one
  /// [current] took the place of
  final Exercise planExercise;

  /// The instruction of the plan written out in full; empty without targets
  final String planInstruction;

  @override
  State<OtherExercisePage> createState() => _OtherExercisePageState();
}

class _OtherExercisePageState extends State<OtherExercisePage> {
  /// The exercise chosen in the search, waiting for the answer
  Exercise? _chosen;

  void _choose(Exercise exercise) {
    // The exercise of the screen or of the plan: there is nothing to ask
    if (exercise.id == widget.current.id || exercise.id == widget.planExercise.id) {
      Navigator.of(context).pop(OtherExerciseChoice(exercise, sameWay: true));
      return;
    }
    setState(() => _chosen = exercise);
  }

  @override
  Widget build(BuildContext context) {
    final strings = AlternativesStrings.of(context);
    final theme = Theme.of(context);
    final language = Localizations.localeOf(context).languageCode;
    String nameOf(Exercise exercise) => exercise.getTranslation(language).name;
    final chosen = _chosen;

    return Scaffold(
      appBar: AppBar(title: Text(strings.pageTitle)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: chosen == null
            ? [
                Text(strings.insteadOf(nameOf(widget.current)), style: theme.textTheme.titleMedium),
                const SizedBox(height: 16),
                ExerciseAutocompleter(onExerciseSelected: _choose),
                const SizedBox(height: 16),
                Text(
                  strings.scopeNote,
                  style: theme.textTheme.bodySmall?.copyWith(color: theme.hintColor),
                ),
              ]
            : [
                Text(
                  strings.sameWayQuestion(nameOf(chosen), nameOf(widget.planExercise)),
                  style: theme.textTheme.titleMedium,
                ),
                if (widget.planInstruction.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(widget.planInstruction, style: theme.textTheme.bodyLarge),
                ],
                const SizedBox(height: 24),
                FilledButton(
                  onPressed: () =>
                      Navigator.of(context).pop(OtherExerciseChoice(chosen, sameWay: true)),
                  child: Text(strings.sameWay),
                ),
                const SizedBox(height: 8),
                OutlinedButton(
                  onPressed: () =>
                      Navigator.of(context).pop(OtherExerciseChoice(chosen, sameWay: false)),
                  child: Text(strings.differentWay),
                ),
              ],
      ),
    );
  }
}
