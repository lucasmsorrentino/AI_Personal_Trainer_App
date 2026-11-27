/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:collection/collection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/i18n.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/weight_unit.dart';
import 'package:wger/features/routines/providers/routines_notifier.dart';
import 'package:wger/personal/plan_notes/exercise_implement.dart';
import 'package:wger/personal/text_load/form/text_load_field.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_strings.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/number_field.dart';
import 'package:wger/personal/workout/intro/intro_strings.dart';

/// The load of [row]: with a numeric unit, a numeric field; with the unit
/// `texto` (RF-20), a short-text field. The unit sits beside it, and tapping
/// it opens the menu of the units of the server. Under a numeric load, one line
/// says what the number means for the implement of the exercise: `kg em cada
/// halter`, `kg na barra, contando a barra` (RF-03).
class LoadCell extends ConsumerWidget {
  const LoadCell({
    super.key,
    required this.row,
    required this.draft,
    required this.onChanged,
  });

  final SetRowInfo row;

  /// The values the row shows
  final Log draft;

  /// [draft] with the load or its unit changed
  final ValueChanged<Log> onChanged;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = ExercisePageStrings.of(context);
    final read = ref.watch(routineWeightUnitProvider);
    // The units read before stay when a later read fails
    final units = read.hasValue ? read.value ?? const <WeightUnit>[] : const <WeightUnit>[];
    final unit = draft.weightUnitObj ?? units.firstWhereOrNull((u) => u.id == draft.weightUnitId);
    final unitName = unit == null ? '' : getServerStringTranslation(unit.name, context);
    const unitPadding = EdgeInsets.symmetric(horizontal: 4, vertical: 12);
    // What the text field opens with when the unit becomes `texto`: the text
    // the exercise was last done with (RF-20), null if there is none. While
    // the read is on its way the field opens empty.
    final lastTextRead = ref.watch(lastTextLoadProvider(row.config.exerciseId));
    final lastText = lastTextRead.hasValue ? lastTextRead.value : null;

    final implement = implementFor(
      comment: row.config.comment,
      exercise: row.config.exercise,
      swapped: ref.watch(rowSwapsProvider.select((swaps) => swaps.containsKey(row.key))),
    );
    final convention = implement == null || unitName.isEmpty || isTextWeightUnit(unit)
        ? null
        : IntroStrings.of(context).loadConvention(implement, unitName);

    final cell = Row(
      children: [
        Expanded(
          child: isTextWeightUnit(unit)
              ? TextLoadField(
                  key: ValueKey('load-${row.key}'),
                  value: draft.weightText,
                  onChanged: (text) => onChanged(draft.copyWith()..weightText = text),
                )
              : NumberField(
                  key: ValueKey('load-${row.key}'),
                  value: draft.weight,
                  onChanged: (weight) => onChanged(draft.copyWith()..weight = weight),
                ),
        ),
        if (read.hasValue)
          PopupMenuButton<WeightUnit>(
            key: ValueKey('load-unit-${row.key}'),
            tooltip: strings.loadUnit,
            enabled: units.isNotEmpty,
            onSelected: (unit) => onChanged(_withUnit(unit, lastText: lastText)),
            itemBuilder: (context) => [
              for (final unit in units)
                PopupMenuItem<WeightUnit>(
                  value: unit,
                  child: Text(getServerStringTranslation(unit.name, context)),
                ),
            ],
            child: Padding(padding: unitPadding, child: Text(unitName)),
          )
        else
          // Still reading the units, or the read failed: the unit of the row
          // stays, without the menu
          Tooltip(
            key: ValueKey('load-unit-${row.key}'),
            message: read.hasError ? strings.unitsFailed : strings.unitsLoading,
            child: Padding(
              padding: unitPadding,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(unitName),
                  if (read.hasError)
                    Icon(
                      Icons.error_outline,
                      size: 16,
                      color: Theme.of(context).colorScheme.error,
                    ),
                ],
              ),
            ),
          ),
      ],
    );
    if (convention == null) {
      return cell;
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        cell,
        Text(
          convention,
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.labelSmall,
        ),
      ],
    );
  }

  /// [draft] once the load unit becomes [unit]: choosing `texto` drops the
  /// weight and the field opens with [lastText], the text the exercise was
  /// last done with; a numeric unit drops the text.
  Log _withUnit(WeightUnit unit, {required String? lastText}) {
    if (isTextWeightUnit(unit)) {
      return (draft.copyWith(weightUnitObj: unit, weightText: lastText))..weight = null;
    }
    return draft.copyWith(weightUnitObj: unit, weightText: null);
  }
}
