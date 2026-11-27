/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:clock/clock.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:logging/logging.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/personal/wellness/checkin/checkin_providers.dart';
import 'package:wger/personal/wellness/closing/closing_providers.dart';
import 'package:wger/personal/wellness/closing/closing_section.dart';
import 'package:wger/personal/wellness/closing/closing_strings.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';

final _logger = Logger('Closing');

/// Puts the closing of the workout (RF-08) on the session page: overall
/// effort and pains. The impression, the feedback and the times stay the
/// wger form's. Nothing here holds the session back.
class ClosingHooks extends WorkoutHooks {
  /// The container of the screen that showed the section: `onWorkoutCleared`
  /// has no `ref`, and the draft lives in a provider
  ProviderContainer? _container;

  /// The messenger and the texts of that screen: the save-failed notice is
  /// shown from `onSessionSaved` and from the retry, which have no context
  ScaffoldMessengerState? _messenger;
  ClosingStrings? _strings;

  /// The workout whose session page already dropped the answers of another
  /// workout's pending closing: they are dropped once per workout, so that
  /// answers given to this one are never dropped with them
  WorkoutOccurrence? _droppedForeignDraftFor;

  ClosingHooks();

  @override
  List<Widget> sessionPageSections(BuildContext context) {
    _container = ProviderScope.containerOf(context, listen: false);
    _messenger = ScaffoldMessenger.of(context);
    _strings = ClosingStrings.of(context);
    // Not here: this runs inside the build, and a provider cannot change
    // while the tree is building. Right after the frame is the earliest
    // moment the answers of another workout can leave the screen
    WidgetsBinding.instance.addPostFrameCallback((_) => _dropForeignDraft());
    return const [ClosingSection()];
  }

  /// The answers that a failed closing of another workout left on the screen
  /// do not belong to this one: once this workout's session page has shown,
  /// they are dropped and stay only with their pending save, waiting for its
  /// retry. Nothing is dropped when the pending closing is this workout's
  /// own, and nothing is dropped twice for the same workout, so answers
  /// given to this one are never dropped with them.
  void _dropForeignDraft() {
    final container = _container;
    if (container == null) {
      return;
    }
    final pending = container.read(pendingClosingSaveProvider);
    if (pending == null) {
      _droppedForeignDraftFor = null;
      return;
    }
    final workout = container.read(currentWorkoutProvider);
    if (identical(pending.workout, workout) || identical(_droppedForeignDraftFor, workout)) {
      return;
    }
    _droppedForeignDraftFor = workout;
    container.read(closingDraftProvider.notifier).clear();
  }

  @override
  Future<void> onSessionSaved(WidgetRef ref) async {
    final draft = ref.read(closingDraftProvider);
    if (draft.isEmpty) {
      return;
    }
    // Taken now, because the retry happens after the workout ended: the gym
    // state is already empty and the clock has moved on
    final pending = PendingClosingSave(
      draft: draft,
      at: clock.now(),
      workout: ref.read(currentWorkoutProvider),
    );
    // A pending closing of another workout keeps waiting for its own retry:
    // this save, should it work, solves only the closing of this workout
    final otherWorkout = ref.read(pendingClosingSaveProvider);
    try {
      final repository = await ref.read(wellnessRepositoryProvider.future);
      await repository.saveClosing(
        pending.draft.toClosing(),
        at: pending.at,
        routineId: pending.routineId,
        dayId: pending.dayId,
      );
      if (otherWorkout == null || identical(otherWorkout.workout, pending.workout)) {
        ref.read(pendingClosingSaveProvider.notifier).forget();
      }
    } catch (error, stackTrace) {
      _logger.warning('Could not save the closing', error, stackTrace);
      ref.invalidate(wellnessRepositoryProvider);
      // The answers stay on the screen, so that the person can try them again
      ref.read(pendingClosingSaveProvider.notifier).remember(pending);
      _noticeSaveFailed();
    }
  }

  @override
  void onWorkoutCleared() {
    final container = _container;
    if (container == null) {
      return;
    }
    // A closing that was not stored stays for the retry; a stored one (or one
    // never answered) is forgotten, as always
    if (container.read(pendingClosingSaveProvider) != null) {
      return;
    }
    container.read(closingDraftProvider.notifier).clear();
  }

  /// Shows the save-failed notice, when this hook has already shown the
  /// section and so has a screen to talk to.
  void _noticeSaveFailed() {
    final container = _container;
    final messenger = _messenger;
    final strings = _strings;
    if (container == null || messenger == null || strings == null) {
      return;
    }
    _showSaveFailedNotice(container: container, messenger: messenger, strings: strings);
  }
}

/// Tells, in a short notice with a retry, that the closing was not stored.
/// The notice has an action, so it stays until the person acts on it.
void _showSaveFailedNotice({
  required ProviderContainer container,
  required ScaffoldMessengerState messenger,
  required ClosingStrings strings,
}) {
  messenger
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(strings.saveFailed),
        action: SnackBarAction(
          label: strings.tryAgain,
          onPressed: () =>
              _retryClosingSave(container: container, messenger: messenger, strings: strings),
        ),
      ),
    );
}

/// Stores the closing that had failed: recorded once, the notice goes away
/// and the answers it left on the screen are cleared — when they are still
/// the failed ones, and not answers given to another workout in the
/// meantime. A failure brings the notice back.
Future<void> _retryClosingSave({
  required ProviderContainer container,
  required ScaffoldMessengerState messenger,
  required ClosingStrings strings,
}) async {
  final pending = container.read(pendingClosingSaveProvider);
  if (pending == null) {
    return;
  }
  try {
    final repository = await container.read(wellnessRepositoryProvider.future);
    await repository.saveClosing(
      pending.draft.toClosing(),
      at: pending.at,
      routineId: pending.routineId,
      dayId: pending.dayId,
    );
    container.read(pendingClosingSaveProvider.notifier).forget();
    if (identical(container.read(closingDraftProvider), pending.draft)) {
      container.read(closingDraftProvider.notifier).clear();
    }
    messenger.hideCurrentSnackBar();
  } catch (error, stackTrace) {
    _logger.warning('Could not save the closing on the retry', error, stackTrace);
    container.invalidate(wellnessRepositoryProvider);
    _showSaveFailedNotice(container: container, messenger: messenger, strings: strings);
  }
}
