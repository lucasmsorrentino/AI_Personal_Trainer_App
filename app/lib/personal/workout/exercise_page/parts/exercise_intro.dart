/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:collection/collection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/l10n/personal_locale.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/intro/alternative_action.dart';
import 'package:wger/personal/workout/intro/exercise_details_sheet.dart';
import 'package:wger/personal/workout/intro/instruction.dart';
import 'package:wger/personal/workout/intro/intro_strings.dart';

/// What the exercise screen [page] shows above the rows about the exercise
/// (RF-03, RF-06): the block of the session, the instruction written out
/// in full and the «Explicações» button, which opens the coach note, the
/// alternatives for a busy machine and the description of the exercise.
class ExerciseIntro extends ConsumerWidget {
  const ExerciseIntro({super.key, required this.page});

  final PageEntry page;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final config = page.slotPages
        .firstWhereOrNull((s) => s.type == SlotPageType.log)
        ?.setConfigData;
    if (config == null) {
      return const SizedBox.shrink();
    }

    final state = ref.watch(gymStateProvider);
    final rows = rowsOf(page, state);
    final strings = IntroStrings.of(context);
    final portuguese = isPortuguese(context);
    final language = Localizations.localeOf(context).languageCode;
    String nameOf(Exercise exercise) => exercise.getTranslation(language).name;

    // The instruction of each exercise, in the order of the screen; on a
    // superset each one keeps the sentence between the sides of its own
    // and leaves the rest between the sets to the superset sentence,
    // which reads the last exercise of the superset (RF-03)
    final byExercise = groupBy<SetRowInfo, int>(rows, (row) => row.config.exerciseId);
    final multiple = byExercise.length > 1;

    // After a swap for an exercise done another way, the targets of the plan
    // are not the new exercise's: the sentence says so in their place
    // (RF-18, T-142)
    final swaps = ref.watch(rowSwapsProvider);
    String? noTarget(List<SetRowInfo> group) => swaps[group.first.key]?.sameWay == false
        ? strings.noPlanTarget(nameOf(group.first.config.exercise))
        : null;

    final instructions = [
      for (final group in byExercise.values)
        (
          name: nameOf(group.first.config.exercise),
          text:
              noTarget(group) ??
              supersetInstructionFor(
                group,
                portuguese: portuguese,
                swapped: swaps.containsKey(group.first.key),
              ),
        ),
    ];
    final instruction = multiple
        ? null
        : noTarget(rows) ??
              instructionFor(
                rows,
                portuguese: portuguese,
                swapped: swaps.containsKey(rows.first.key),
              );
    final supersetSentence = multiple
        ? supersetSentenceFor(byExercise.values.last, portuguese: portuguese)
        : '';

    final theme = Theme.of(context);
    final style = theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.primary);
    final slotNote = _slotNoteOf(state, page);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (slotNote != null && slotNote.block != PlanBlock.unknown)
          Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Wrap(
              alignment: WrapAlignment.center,
              spacing: 8,
              runSpacing: 2,
              children: [
                Text(strings.blockLabel(slotNote.block), style: style),
                if (slotNote.supersetGroup != null)
                  Text(strings.supersetLabel(slotNote.supersetGroup!), style: style),
              ],
            ),
          ),
        if (multiple) ...[
          Text(supersetSentence, textAlign: TextAlign.center, style: style),
          for (final entry in instructions.where((entry) => entry.text.isNotEmpty))
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text.rich(
                TextSpan(
                  children: [
                    TextSpan(
                      text: entry.name,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    TextSpan(text: ' — ${entry.text}'),
                  ],
                ),
                textAlign: TextAlign.center,
                style: style,
              ),
            ),
        ] else if (instruction != null && instruction.isNotEmpty)
          Text(instruction, textAlign: TextAlign.center, style: style),
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Align(
            alignment: AlignmentDirectional.center,
            child: TextButton(
              onPressed: () => showExerciseDetailsSheet(
                context: context,
                rows: rows,
                onAlternative: alternativeAction,
                onOtherExercise: otherExerciseAction,
                swaps: swaps,
              ),
              child: Text(strings.explanations),
            ),
          ),
        ),
      ],
    );
  }
}

/// The note of the slot of [page], read from the comment of the slot of the
/// day; null for the pages that have no slot (exercises added during the
/// workout) and when the state carries no day.
SlotNote? _slotNoteOf(GymModeState state, PageEntry page) {
  if (!page.key.startsWith('slot:')) {
    return null;
  }
  final entryIds = {
    for (final slotPage in page.slotPages)
      if (slotPage.setConfigData != null) slotPage.setConfigData!.slotEntryId,
  };
  final SlotData? slot = state.dayDataGym.slots.firstWhereOrNull(
    (slot) => slot.setConfigs.any((config) => entryIds.contains(config.slotEntryId)),
  );
  return slot == null ? null : parseSlotComment(slot.comment);
}
