/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:collection/collection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:logging/logging.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/consts.dart';
import 'package:wger/core/misc.dart';
import 'package:wger/core/snackbar.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/features/routines/providers/workout_logs_notifier.dart';
import 'package:wger/features/routines/widgets/gym_mode/navigation.dart';
import 'package:wger/personal/plan_notes/exercise_implement.dart';
import 'package:wger/personal/plan_notes/implement.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_strings.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/number_field.dart';
import 'package:wger/personal/workout/exercise_page/parts/exercise_intro.dart';
import 'package:wger/personal/workout/exercise_page/parts/load_cell.dart';
import 'package:wger/personal/workout/exercise_page/parts/reps_cell.dart';
import 'package:wger/personal/workout/exercise_page/parts/rest_bar.dart';
import 'package:wger/personal/workout/exercise_page/parts/rest_events.dart' as rest_events;
import 'package:wger/personal/workout/exercise_page/parts/row_seed.dart';
import 'package:wger/personal/workout/exercise_page/parts/row_validation.dart';
import 'package:wger/personal/workout/exercise_page/row_drafts.dart';
import 'package:wger/personal/workout/exercise_page/set_check.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_provider.dart';
import 'package:wger/personal/workout/intro/intro_strings.dart';

/// What the screen calls once a new set was stored, see
/// [rest_events.onSetChecked].
typedef SetCheckedCallback =
    void Function(WidgetRef ref, {required PageEntry page, required SetRowInfo row});

/// Widths of the columns of a row, shared with the column titles
const _setColumnWidth = 56.0;
const _checkColumnWidth = 48.0;
const _repsFlex = 3;
const _loadFlex = 5;
const _rirFlex = 2;
const _gap = 6.0;

/// One exercise per screen: one row per set of [page], each with its check.
///
/// Which sets are done, and what was stored for them, is read from the gym
/// state of wger ([GymModeState.progressOf]); only the values typed and not
/// stored yet live here ([rowDraftsProvider]).
class ExercisePage extends ConsumerWidget {
  const ExercisePage({
    super.key,
    required this.controller,
    required this.page,
    this.onSetChecked = rest_events.onSetChecked,
  });

  /// The pager of the gym mode
  final PageController controller;

  /// The exercise page of the gym state, its log slot pages share one index
  final PageEntry page;

  /// Called once a new set was stored, not for a correction
  final SetCheckedCallback onSetChecked;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(gymStateProvider);
    final strings = ExercisePageStrings.of(context);
    final language = Localizations.localeOf(context).languageCode;
    final rows = rowsOf(page, state);
    final swaps = ref.watch(rowSwapsProvider);
    final exercises = page.exercises;
    String nameOf(Exercise exercise) => exercise.getTranslation(language).name;

    // What each exercise of the screen is done with, to write its loads (RF-03)
    Implement? implementOf(Exercise exercise) {
      final row = rows.firstWhereOrNull((row) => row.config.exerciseId == exercise.id);
      return row == null
          ? null
          : implementFor(
              comment: row.config.comment,
              exercise: row.config.exercise,
              swapped: swaps.containsKey(row.key),
            );
    }

    return Column(
      children: [
        NavigationHeader(exercises.map(nameOf).join(' + '), controller),
        Expanded(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                ExerciseIntro(page: page),
                for (final exercise in exercises)
                  _LastTimeLine(
                    exercise: exercise,
                    implement: implementOf(exercise),
                    name: exercises.length > 1 ? nameOf(exercise) : null,
                  ),
                if (state.stickySetValues)
                  for (final exercise in exercises)
                    _StickyFailedNotice(
                      exercise: exercise,
                      name: exercises.length > 1 ? nameOf(exercise) : null,
                    ),
                const SizedBox(height: 12),
                const _ColumnTitles(),
                for (final row in rows)
                  _SetRow(
                    key: ValueKey('row-${row.key}'),
                    page: page,
                    row: row,
                    lastCheckedOfEntry: _lastCheckedOfEntry(rows, row),
                    exerciseName: nameOf(row.config.exercise),
                    onSetChecked: onSetChecked,
                  ),
                if (rows.isNotEmpty && state.allLogsDone(page))
                  Padding(
                    padding: const EdgeInsets.only(top: 16),
                    child: FilledButton(
                      key: const ValueKey('next-exercise'),
                      onPressed: () => controller.nextPage(
                        duration: DEFAULT_ANIMATION_DURATION,
                        curve: DEFAULT_ANIMATION_CURVE,
                      ),
                      child: Text(strings.nextExercise),
                    ),
                  ),
              ],
            ),
          ),
        ),
        NavigationFooter(controller),
      ],
    );
  }
}

/// The set of the same entry as [row] checked last, if any
Log? _lastCheckedOfEntry(List<SetRowInfo> rows, SetRowInfo row) {
  Log? last;
  for (final other in rows) {
    final logged = other.logged;
    if (!other.done || logged == null || other.config.slotEntryId != row.config.slotEntryId) {
      continue;
    }
    if (last == null || !logged.date.isBefore(last.date)) {
      last = logged;
    }
  }
  return last;
}

/// «Última vez (dd/mm): …»: the sets of the previous workout of [exercise],
/// nothing without one. The loads are written with the [implement] of the
/// exercise («2 halteres de 16 kg»). [name] only on a screen with more than
/// one exercise.
class _LastTimeLine extends ConsumerWidget {
  const _LastTimeLine({required this.exercise, required this.implement, this.name});

  final Exercise exercise;
  final Implement? implement;
  final String? name;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(gymStateProvider);
    final strings = ExercisePageStrings.of(context);
    final theme = Theme.of(context);
    final past = ref.watch(
      pastExerciseLogsProvider(
        routineId: state.routine.id!,
        exerciseId: exercise.id,
        weeksBack: state.logScopeWeeks,
        distinct: false,
      ),
    );

    Widget line(String text, {Color? color}) => Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Text(
        text,
        textAlign: TextAlign.center,
        style: theme.textTheme.bodyMedium?.copyWith(color: color),
      ),
    );

    // The sets read before stay when a later read fails
    if (!past.hasValue) {
      return past.hasError
          ? line(strings.lastTimeFailed(exercise: name), color: theme.colorScheme.error)
          : line(strings.lastTimeLoading(exercise: name), color: theme.hintColor);
    }

    // Newest first; the sets of this workout are not the last time
    final logs = past.value ?? const <Log>[];
    final earlier = logs.where((log) => log.date.isBefore(state.workoutStart)).toList();
    if (earlier.isEmpty) {
      return const SizedBox.shrink();
    }
    final lastDay = earlier.first.date;
    final sets = earlier.where((log) => DateUtils.isSameDay(log.date, lastDay)).toList().reversed;

    return line(
      strings.lastTime(
        DateFormat('dd/MM').format(lastDay),
        sets.map((log) => _setText(context, log, implement)).join(' · '),
        exercise: name,
      ),
    );
  }
}

/// [log] as «10 × 20 kg», with its load written with the [implement] when
/// there is a numeric one: «10 × 2 halteres de 16 kg», «8 × barra com 32 kg»
String _setText(BuildContext context, Log log, Implement? implement) {
  final text = log.repTextNoNl(context);
  final weight = log.weight;
  final unit = log.weightUnitObj;
  final hasTextLoad = log.weightText?.isNotEmpty ?? false;
  if (implement == null || hasTextLoad || weight == null || weight == 0 || unit == null) {
    return text;
  }

  final load = '${formatNum(weight)} ${unit.name}';
  final loadAt = text.lastIndexOf(' × $load');
  if (loadAt == -1) {
    return text;
  }
  final written = IntroStrings.of(context).loadWithImplement(implement, load);
  return text.replaceRange(loadAt, loadAt + ' × $load'.length, ' × $written');
}

/// With «valores da última série» on, says when the last set of [exercise]
/// could not be read: its rows start with the plan. With the option off it
/// says nothing (that read would only have brought a text load), and nothing
/// when the read works. [name] only on a screen with more than one exercise.
class _StickyFailedNotice extends ConsumerWidget {
  const _StickyFailedNotice({required this.exercise, this.name});

  final Exercise exercise;
  final String? name;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final workoutStart = ref.watch(gymStateProvider.select((state) => state.workoutStart));
    final last = ref.watch(
      lastExerciseLogBeforeProvider((exerciseId: exercise.id, before: workoutStart)),
    );
    if (last.hasValue || !last.hasError) {
      return const SizedBox.shrink();
    }

    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Text(
        ExercisePageStrings.of(context).stickyFailed(exercise: name),
        textAlign: TextAlign.center,
        style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error),
      ),
    );
  }
}

class _ColumnTitles extends StatelessWidget {
  const _ColumnTitles();

  @override
  Widget build(BuildContext context) {
    final strings = ExercisePageStrings.of(context);
    final style = Theme.of(context).textTheme.labelMedium;
    Widget title(String text) => Text(text, style: style, textAlign: TextAlign.center);

    return Row(
      children: [
        SizedBox(width: _setColumnWidth, child: title(strings.setColumn)),
        Expanded(flex: _repsFlex, child: title(strings.repsColumn)),
        const SizedBox(width: _gap),
        Expanded(flex: _loadFlex, child: title(strings.loadColumn)),
        const SizedBox(width: _gap),
        Expanded(flex: _rirFlex, child: title(strings.rirColumn)),
        const SizedBox(width: _checkColumnWidth),
      ],
    );
  }
}

/// One set: its number, its fields and its check.
class _SetRow extends ConsumerStatefulWidget {
  const _SetRow({
    super.key,
    required this.page,
    required this.row,
    required this.lastCheckedOfEntry,
    required this.exerciseName,
    required this.onSetChecked,
  });

  final PageEntry page;
  final SetRowInfo row;
  final Log? lastCheckedOfEntry;
  final String exerciseName;
  final SetCheckedCallback onSetChecked;

  @override
  ConsumerState<_SetRow> createState() => _SetRowState();
}

class _SetRowState extends ConsumerState<_SetRow> {
  static final _logger = Logger('ExercisePage');

  /// A write of this row is running: the check waits for it
  bool _saving = false;

  SetRowInfo get _row => widget.row;

  /// What the row shows: the values changed by the user, otherwise the set
  /// stored in this workout, otherwise the seed. A change typed for another
  /// exercise (the exercise was replaced from the workout menu) is dropped.
  ///
  /// Null while the seed waits for the last set of the exercise, read with
  /// «valores da última série» on or off (off, only its text load seeds the
  /// row); if that read fails the seed is the plan, and with the option on the
  /// screen says so ([_StickyFailedNotice]).
  Log? _draft(GymModeState state) {
    final changed = ref.watch(rowDraftsProvider)[_row.key];
    if (changed != null &&
        changed.exerciseId == _row.config.exerciseId &&
        changed.slotEntryId == _row.config.slotEntryId) {
      return changed;
    }
    final logged = _row.logged;
    if (_row.done && logged != null) {
      return logged.copyWith();
    }

    // Also with the option off: the text load of the last set seeds the row
    // (RF-20); seedDraft keeps the numeric values for the option on
    Log? lastOfExercise;
    final last = ref.watch(
      lastExerciseLogBeforeProvider((
        exerciseId: _row.config.exerciseId,
        before: state.workoutStart,
      )),
    );
    if (last.hasValue) {
      lastOfExercise = last.value;
    } else if (!last.hasError) {
      return null;
    }
    return seedDraft(
      planned: Log.fromSetConfigData(
        _row.config,
        routineId: state.routine.id,
        iteration: state.iteration,
      ),
      lastCheckedOfEntry: widget.lastCheckedOfEntry,
      lastOfExercise: lastOfExercise,
      sticky: state.stickySetValues,
    );
  }

  void _change(Log draft) => ref.read(rowDraftsProvider.notifier).set(_row.key, draft);

  /// A load the person set — the field, the text load or the unit: marked
  /// as typed, so the load of a set checked later does not replace it (T-199)
  void _changeLoad(Log draft) => ref.read(rowDraftsProvider.notifier).setLoad(_row.key, draft);

  Future<void> _check(Log draft, {required bool changed}) async {
    if (_saving || (_row.done && !changed)) {
      return;
    }
    final error = rowError(context, draft);
    if (error != null) {
      showSnackbar(context, error);
      return;
    }

    // Read before the write: the row may be gone when it ends
    final strings = ExercisePageStrings.of(context);
    // Checked by hand: a count of the set that is running ends here, and its
    // end does not store the set again
    ref.read(exerciseTimerProvider.notifier).remove(_row.key);
    setState(() => _saving = true);
    final Log? stored;
    try {
      stored = await storeSet(ref.read, page: widget.page, row: _row, draft: draft);
    } catch (e, stack) {
      _logger.warning('Could not store the set ${_row.key}', e, stack);
      if (mounted) {
        setState(() => _saving = false);
        showSnackbar(context, strings.saveFailed);
      }
      return;
    }

    if (!mounted) {
      return;
    }
    setState(() => _saving = false);
    if (stored != null && draft.id == null) {
      final checked = rowsOf(widget.page, ref.read(gymStateProvider)).firstWhere(
        (row) => row.key == _row.key,
      );
      widget.onSetChecked(ref, page: widget.page, row: checked);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(gymStateProvider);
    final strings = ExercisePageStrings.of(context);
    final theme = Theme.of(context);
    final draft = _draft(state);
    final logged = _row.logged;
    final changed = draft != null && _row.done && logged != null && draft != logged;

    final label = switch (_row.side) {
      PlanSide.left => '${strings.left} ${_row.number}',
      PlanSide.right => '${strings.right} ${_row.number}',
      _ => '${_row.number}',
    };

    final (IconData icon, String tooltip) = !_row.done
        ? (Icons.check_box_outline_blank, strings.checkSet)
        : changed
        ? (Icons.save, strings.saveChange)
        : (Icons.check_box, strings.setDone);

    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (_row.showExerciseName)
            Padding(
              padding: const EdgeInsets.only(left: _setColumnWidth, bottom: 2),
              child: Text(widget.exerciseName, style: theme.textTheme.labelLarge),
            ),
          Row(
            children: [
              SizedBox(
                width: _setColumnWidth,
                child: Text(
                  label,
                  textAlign: TextAlign.center,
                  style: theme.textTheme.titleMedium,
                ),
              ),
              if (draft == null)
                // Waiting for the last set of the exercise: the plan is not
                // what the row starts with, so nothing to type or check yet
                Expanded(
                  flex: _repsFlex + _loadFlex + _rirFlex,
                  child: Text(
                    strings.rowLoading,
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodyMedium?.copyWith(color: theme.hintColor),
                  ),
                )
              else ...[
                Expanded(
                  flex: _repsFlex,
                  child: RepsCell(
                    row: _row,
                    draft: draft,
                    onChanged: (reps) => _change(draft.copyWith()..repetitions = reps),
                    onCheck: () => _check(draft, changed: changed),
                  ),
                ),
                const SizedBox(width: _gap),
                Expanded(
                  flex: _loadFlex,
                  child: LoadCell(row: _row, draft: draft, onChanged: _changeLoad),
                ),
                const SizedBox(width: _gap),
                Expanded(
                  flex: _rirFlex,
                  child: NumberField(
                    key: ValueKey('rir-${_row.key}'),
                    value: draft.rir,
                    onChanged: (rir) => _change(draft.copyWith()..rir = rir),
                  ),
                ),
              ],
              IconButton(
                key: ValueKey('check-${_row.key}'),
                tooltip: tooltip,
                icon: Icon(icon),
                color: _row.done ? theme.colorScheme.primary : null,
                constraints: const BoxConstraints(
                  minWidth: _checkColumnWidth,
                  minHeight: _checkColumnWidth,
                ),
                onPressed: _saving || draft == null ? null : () => _check(draft, changed: changed),
              ),
            ],
          ),
          RestBar(row: _row),
        ],
      ),
    );
  }
}
