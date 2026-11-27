/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:collection/collection.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/exercises/widgets/exercises.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/intro/alternative_action.dart';
import 'package:wger/personal/workout/intro/intro_strings.dart';

/// What the user picked on the sheet, handed back to the screen that opened
/// it when the sheet closes.
sealed class _SheetPick {
  const _SheetPick(this.row);

  /// The first row of the exercise on the screen
  final SetRowInfo row;
}

class _AlternativePicked extends _SheetPick {
  const _AlternativePicked(super.row, this.alternative);

  final AlternativeRef alternative;
}

class _OtherExercisePicked extends _SheetPick {
  const _OtherExercisePicked(super.row);
}

/// The explanations of the exercises of the screen: the coach note, the
/// alternatives for a busy machine, the «I did another exercise» button,
/// the version the exercise enters from and the wger description. One
/// block per exercise, with the name on top when there are two.
///
/// The two actions are optional: without [onAlternative] the alternative
/// tags do not answer the touch; without [onOtherExercise] the button is
/// not there. A touch closes the sheet first and only then runs the
/// action, with the context of the screen that opened the sheet — see
/// [showExerciseDetailsSheet].
///
/// After a swap ([swaps], by the key of the row) the description is the
/// one of the exercise on the screen, and the note and the alternatives,
/// written for the exercise of the plan, come under «Do plano, para NOME»
/// (T-142).
class ExerciseDetailsSheet extends StatelessWidget {
  const ExerciseDetailsSheet({
    super.key,
    required this.rows,
    this.onAlternative,
    this.onOtherExercise,
    this.swaps = const {},
  });

  final List<SetRowInfo> rows;

  final AlternativePick? onAlternative;

  final OtherExercisePick? onOtherExercise;

  /// How the rows stand after a swap, by the key of the row
  final Map<String, RowSwap> swaps;

  @override
  Widget build(BuildContext context) {
    final strings = IntroStrings.of(context);
    final language = Localizations.localeOf(context).languageCode;
    // One block per exercise, in the order of the screen
    final groups = groupBy<SetRowInfo, int>(rows, (row) => row.config.exerciseId).values.toList();
    final multiple = groups.length > 1;

    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (index, group) in groups.indexed)
            ..._block(
              context,
              strings,
              group,
              language,
              named: multiple,
              last: index == groups.length - 1,
            ),
        ],
      ),
    );
  }

  List<Widget> _block(
    BuildContext context,
    IntroStrings strings,
    List<SetRowInfo> rows,
    String language, {
    required bool named,
    required bool last,
  }) {
    final theme = Theme.of(context);
    final exercise = rows.first.config.exercise;
    final note = parseEntryComment(rows.first.config.comment);
    final planExercise = swaps[rows.first.key]?.planExercise;

    return [
      if (named)
        Padding(
          padding: const EdgeInsets.only(bottom: 4),
          child: Text(
            exercise.getTranslation(language).name,
            textAlign: TextAlign.center,
            style: theme.textTheme.titleMedium,
          ),
        ),
      if (planExercise != null && (note.coachNote.isNotEmpty || note.alternatives.isNotEmpty))
        Padding(
          padding: const EdgeInsets.only(bottom: 4),
          child: Text(
            strings.fromPlanFor(planExercise.getTranslation(language).name),
            textAlign: TextAlign.center,
            style: theme.textTheme.titleSmall,
          ),
        ),
      if (note.coachNote.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text(note.coachNote, textAlign: TextAlign.center),
        ),
      if (note.alternatives.isNotEmpty) ...[
        Padding(
          padding: const EdgeInsets.only(bottom: 4),
          child: Text(strings.busyMachineLabel, style: theme.textTheme.labelLarge),
        ),
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              for (final alternative in note.alternatives)
                _alternativeTag(context, rows.first, alternative),
            ],
          ),
        ),
      ],
      if (onOtherExercise != null)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Align(
            alignment: AlignmentDirectional.center,
            child: OutlinedButton(
              key: ValueKey('other-exercise-${exercise.id}'),
              onPressed: () => Navigator.of(context).pop(_OtherExercisePicked(rows.first)),
              child: Text(strings.otherExercise),
            ),
          ),
        ),
      if (note.version != null)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text(
            strings.versionFrom(note.version!),
            style: theme.textTheme.bodySmall?.copyWith(color: theme.hintColor),
          ),
        ),
      ExerciseDetail(exercise),
      if (!last) const Padding(padding: EdgeInsets.only(top: 8), child: Divider()),
    ];
  }

  Widget _alternativeTag(BuildContext context, SetRowInfo row, AlternativeRef alternative) {
    final tappable = onAlternative != null && alternative.exerciseId != null;
    if (!tappable) {
      return Chip(label: Text(alternative.name));
    }
    return ActionChip(
      label: Text(alternative.name),
      onPressed: () => Navigator.of(context).pop(_AlternativePicked(row, alternative)),
    );
  }
}

/// Waits for the sheet to leave the tree, so that what picked runs with
/// the sheet already closed (its dispose is the moment it is gone).
class _SheetGoneTracker extends StatefulWidget {
  const _SheetGoneTracker({required this.onGone, required this.child});

  final VoidCallback onGone;
  final Widget child;

  @override
  State<_SheetGoneTracker> createState() => _SheetGoneTrackerState();
}

class _SheetGoneTrackerState extends State<_SheetGoneTracker> {
  @override
  void dispose() {
    widget.onGone();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

/// Opens [ExerciseDetailsSheet] over the exercise screen.
///
/// The actions [onAlternative] and [onOtherExercise] run **after** the
/// sheet closed and with [context], the context of the screen that opened
/// the sheet: the actions open another screen, and the sheet's context
/// stops being valid the moment the sheet closes.
Future<void> showExerciseDetailsSheet({
  required BuildContext context,
  required List<SetRowInfo> rows,
  AlternativePick? onAlternative,
  OtherExercisePick? onOtherExercise,
  Map<String, RowSwap> swaps = const {},
}) async {
  final gone = Completer<void>();
  final pick = await showModalBottomSheet<_SheetPick>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.85),
    builder: (_) => _SheetGoneTracker(
      onGone: gone.complete,
      child: ExerciseDetailsSheet(
        rows: rows,
        onAlternative: onAlternative,
        onOtherExercise: onOtherExercise,
        swaps: swaps,
      ),
    ),
  );
  if (pick == null) {
    return;
  }
  await gone.future;

  // The screen that opened the sheet may be gone by the time it closed
  if (!context.mounted) {
    return;
  }
  switch (pick) {
    case _AlternativePicked(:final row, :final alternative):
      onAlternative?.call(context, row, alternative);
    case _OtherExercisePicked(:final row):
      onOtherExercise?.call(context, row);
  }
}
