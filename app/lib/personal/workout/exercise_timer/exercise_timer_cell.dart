/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';

import 'package:clock/clock.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/core/i18n.dart';
import 'package:wger/core/snackbar.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/alternatives/alternative_swap.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/exercise_page/number_field.dart';
import 'package:wger/personal/workout/exercise_page/parts/row_validation.dart';
import 'package:wger/personal/workout/exercise_page/row_drafts.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_notice.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_provider.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_run.dart';
import 'package:wger/personal/workout/exercise_timer/exercise_timer_strings.dart';
import 'package:wger/personal/workout/rest/rest_provider.dart';

/// The repetitions of a set in seconds (RF-05): the field of the seconds and,
/// beside it, the button that starts the execution timer.
///
/// Tapping ▶ counts five seconds of get-ready and then down from the value of
/// the field, in place of the field; with `PlanSide.each` the count comes
/// twice, with five seconds to switch sides between them. The end of the
/// whole count is the workout's, not the cell's ([exerciseTimerProvider]):
/// the set is stored and its rest starts even with the screen of another
/// exercise in view. ■ stops the count, puts the seconds done in the field
/// and does not check anything.
class TimedRepsCell extends ConsumerStatefulWidget {
  const TimedRepsCell({
    super.key,
    required this.row,
    required this.draft,
    required this.onChanged,
  });

  final SetRowInfo row;

  /// The values the row shows
  final Log draft;

  /// The seconds typed, or put by the cell; null when the field is empty
  final ValueChanged<num?> onChanged;

  @override
  ConsumerState<TimedRepsCell> createState() => _TimedRepsCellState();
}

class _TimedRepsCellState extends ConsumerState<TimedRepsCell> {
  /// Rebuilds the countdown once a second, as the bar of the rest does
  Timer? _ticker;

  /// Wakes the cell at the next moment of the run
  Timer? _next;

  /// How many moments of the run were handled: the vibration of each one.
  /// The last moment, the end, is handled by the workout
  int _handled = 0;

  /// Whether the field is still to be given the number the count starts from
  bool _pendingStart = false;

  String get _key => widget.row.key;

  /// The number a row not yet checked opens with: the top of the range, or the
  /// target when there is no range
  num? get _opening {
    final target = widget.row.config.repetitions;
    final top = widget.row.config.maxRepetitions;
    return top != null && top > (target ?? 0) ? top : target;
  }

  @override
  void initState() {
    super.initState();
    final seeds = ref.read(exerciseTimerSeedsProvider);
    if (!widget.row.done && !seeds.contains(_key)) {
      // Whatever the draft was seeded with (the plan, or the last set with
      // «valores da última série»), the first value is the top or the target
      _pendingStart = _opening != null && widget.draft.repetitions != _opening;
      // The providers can't change while the tree builds
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) {
          return;
        }
        ref.read(exerciseTimerSeedsProvider.notifier).add(_key);
        if (_pendingStart) {
          _pendingStart = false;
          widget.onChanged(_opening);
        }
      });
    }

    ref.listenManual(exerciseTimerProvider.select((runs) => runs[_key]), (previous, run) {
      _adopt(previous, run);
    });
    _adopt(null, ref.read(exerciseTimerProvider)[_key], initial: true);
  }

  @override
  void dispose() {
    _ticker?.cancel();
    _next?.cancel();
    super.dispose();
  }

  /// The run of the row changed: from [previous] to [run]
  void _adopt(TimerRun? previous, TimerRun? run, {bool initial = false}) {
    if (run == null) {
      _ticker?.cancel();
      _ticker = null;
      _next?.cancel();
      _next = null;
      if (previous != null && !previous.endsAt.isAfter(clock.now())) {
        _warnIfRefused();
      }
      return;
    }
    if (run != previous) {
      // The moments that passed while the row was away are not vibrated
      final passed = run.moments.where((moment) => !moment.isAfter(clock.now())).length;
      _handled = passed.clamp(0, run.moments.length - 1);
    }
    _ticker ??= Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) {
        setState(() {});
      }
    });
    _sync(deferred: initial);
  }

  /// Handles the moments of the run that came, then waits for the next one.
  /// The end of the run is not one of them: the workout handles it.
  void _sync({bool deferred = false}) {
    final run = ref.read(exerciseTimerProvider)[_key];
    if (run == null) {
      return;
    }
    final now = clock.now();
    final moments = run.moments;
    final last = moments.length - 1;
    while (_handled < last && !moments[_handled].isAfter(now)) {
      final moment = moments[_handled];
      _handled++;
      // A moment that came long ago (a timer that woke late, the app back in
      // view) is not worth a vibration
      final onTime = now.difference(moment) < const Duration(seconds: 1);
      if (onTime && !appIsInBackground()) {
        HapticFeedback.vibrate();
      }
    }
    if (mounted && !deferred) {
      setState(() {});
    }
    _next?.cancel();
    _next = null;
    if (_handled < last) {
      final wait = moments[_handled].difference(now);
      _next = Timer(wait.isNegative ? Duration.zero : wait, _sync);
    }
  }

  /// The count of the row ended with the row in view: values the end does
  /// not store ([rowProblem]) show the warning of the check, as checking by
  /// hand does
  void _warnIfRefused() {
    if (!mounted) {
      return;
    }
    final error = rowError(context, ref.read(rowDraftsProvider)[_key] ?? widget.draft);
    if (error != null) {
      showSnackbar(context, error);
    }
  }

  void _start() {
    final seconds = widget.draft.repetitions?.round() ?? 0;
    final error = rowError(context, widget.draft);
    if (error != null) {
      showSnackbar(context, error);
      return;
    }
    if (seconds < 1) {
      return;
    }

    final run = TimerRun(
      startedAt: clock.now(),
      seconds: seconds,
      sides: widget.row.side == PlanSide.each ? 2 : 1,
      exercise: widget.row.config.exercise,
    );
    // The values of the row are what the end of the count stores, with the
    // screen in view or not; a change of the load meanwhile goes there too
    ref.read(rowDraftsProvider.notifier).set(_key, widget.draft);
    // Read first, so the scheduler is there to see the run begin
    ref.read(exerciseTimerNoticeProvider);
    ref.read(exerciseTimerProvider.notifier).start(_key, run);
  }

  void _stop() {
    final run = ref.read(exerciseTimerProvider)[_key];
    if (run == null) {
      return;
    }
    final done = run.doneSeconds(clock.now());
    ref.read(exerciseTimerProvider.notifier).remove(_key);
    widget.onChanged(done);
  }

  @override
  Widget build(BuildContext context) {
    final run = ref.watch(exerciseTimerProvider.select((runs) => runs[_key]));
    final strings = ExerciseTimerStrings.of(context);
    final theme = Theme.of(context);
    final reading = run?.readAt(clock.now());
    final running = reading != null && reading.phase != TimerPhase.finished;
    // After a swap for an exercise done another way the count of the plan
    // does not hold for the new exercise: no ▶, the set is checked by hand
    // (RF-18, T-142). The swap stops a count already running
    final planCount = ref.watch(
      rowSwapsProvider.select((swaps) => swaps[_key]?.sameWay ?? true),
    );

    final unit = widget.draft.repetitionsUnitObj;
    final caption = switch (reading?.phase) {
      TimerPhase.getReady => strings.getReady,
      TimerPhase.switchSide => strings.switchSide,
      TimerPhase.count when run!.sides > 1 => strings.sideOf(reading!.side, run.sides),
      _ => null,
    };

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Row(
          children: [
            Expanded(
              child: running
                  ? Container(
                      constraints: const BoxConstraints(minHeight: 40),
                      alignment: Alignment.center,
                      child: Text(
                        '${reading.secondsLeft}',
                        key: ValueKey('timer-count-$_key'),
                        style: theme.textTheme.titleLarge?.copyWith(
                          color: theme.colorScheme.primary,
                        ),
                      ),
                    )
                  : NumberField(
                      key: ValueKey('reps-$_key'),
                      value: _pendingStart ? _opening : widget.draft.repetitions,
                      suffixText: unit == null
                          ? null
                          : getServerStringTranslation(unit.name, context),
                      onChanged: widget.onChanged,
                    ),
            ),
            if (running || planCount)
              IconButton(
                key: ValueKey(running ? 'timer-stop-$_key' : 'timer-start-$_key'),
                tooltip: running ? strings.stop : strings.start,
                icon: Icon(running ? Icons.stop : Icons.play_arrow),
                iconSize: 24,
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints.tightFor(width: 32, height: 40),
                onPressed: running ? _stop : _start,
              ),
          ],
        ),
        if (caption != null)
          Text(caption, style: theme.textTheme.bodySmall?.copyWith(color: theme.hintColor)),
      ],
    );
  }
}
