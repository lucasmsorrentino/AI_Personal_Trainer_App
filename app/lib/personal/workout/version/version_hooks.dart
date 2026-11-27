/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'dart:async';
import 'dart:convert';

import 'package:clock/clock.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:wger/core/shared_preferences.dart';
import 'package:wger/features/routines/models/slot_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/features/routines/providers/gym_state_notifier.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/hooks/page_arrangement.dart';
import 'package:wger/personal/workout/hooks/workout_hooks.dart';

import 'package:wger/personal/workout/version/version_selector.dart';

/// The workout version chosen for the current workout (RF-17), full by
/// default.
final selectedVersionProvider = NotifierProvider<SelectedVersionNotifier, PlanVersion>(
  SelectedVersionNotifier.new,
);

/// Owns [selectedVersionProvider]: the choice of the day is kept for the
/// workout it was made for — routine, day and date, in `SharedPreferences` —
/// and every page recalculation of the gym mode filters by it.
class SelectedVersionNotifier extends Notifier<PlanVersion> {
  @override
  PlanVersion build() => PlanVersion.full;

  /// Makes [version] the version of the day: the pages are recalculated
  /// right away and the choice stored for the workout being open.
  Future<void> pick(PlanVersion version) async {
    final gym = ref.read(gymStateProvider);
    state = version;
    ref.read(gymStateProvider.notifier).calculatePages();
    await PreferenceHelper.asyncPref.setString(
      _prefsKey,
      jsonEncode({
        'routineId': gym.routine.id,
        'dayId': gym.dayId,
        'date': _dayKey(clock.now()),
        'version': version.name,
      }),
    );
  }

  /// Applies the stored choice to the workout that is open, when it is the
  /// one the choice was made for — same routine, same day, same date. Any
  /// other stored choice (the workout ended, or another day began) comes
  /// back as full, so no version leaks from one workout into the next.
  Future<void> restoreCurrentWorkout() async {
    final stored = await _readStored();
    final gym = ref.read(gymStateProvider);
    final applies =
        stored != null &&
        stored.routineId == gym.routine.id &&
        stored.dayId == gym.dayId &&
        stored.date == _dayKey(clock.now());
    final target = applies ? stored.version : PlanVersion.full;
    if (target == state) {
      return;
    }

    // Recalculating renumbers the pages: keep the screen the user is on
    final currentPageKey = gym.keyOfPage(gym.currentPage);
    state = target;
    ref.read(gymStateProvider.notifier).calculatePages();
    final newIndex = currentPageKey == null
        ? null
        : ref.read(gymStateProvider).pageIndexOf(currentPageKey);
    if (newIndex != null && newIndex != gym.currentPage) {
      ref.read(gymStateProvider.notifier).setCurrentPage(newIndex);
    }
  }

  /// Back to full: the workout is over and the choice does not outlive it.
  void resetToFull() {
    state = PlanVersion.full;
    unawaited(PreferenceHelper.asyncPref.remove(_prefsKey));
  }
}

/// Where the choice of the day is stored, one slot for the current workout.
const _prefsKey = 'personalWorkoutVersionChoicePrefs';

/// A stored choice of the day, as written by [SelectedVersionNotifier.pick].
class _StoredChoice {
  const _StoredChoice({
    required this.routineId,
    required this.dayId,
    required this.date,
    required this.version,
  });

  final int routineId;
  final int dayId;

  /// The local calendar day of the workout, as `yyyy-mm-dd`
  final String date;
  final PlanVersion version;
}

Future<_StoredChoice?> _readStored() async {
  final stored = await PreferenceHelper.asyncPref.getString(_prefsKey);
  if (stored == null) {
    return null;
  }

  try {
    final json = Map<String, dynamic>.from(jsonDecode(stored) as Map<String, dynamic>);
    final version = PlanVersion.values.asNameMap()[json['version']];
    if (version == null) {
      return null;
    }
    return _StoredChoice(
      routineId: json['routineId'] as int,
      dayId: json['dayId'] as int,
      date: json['date'] as String,
      version: version,
    );
  } catch (_) {
    // Unreadable is as good as never chosen
    return null;
  }
}

/// The local calendar day of [date]: the choice is a daytime decision, so
/// only the day it was made on counts.
String _dayKey(DateTime date) => DateTime(date.year, date.month, date.day).toIso8601String();

/// How many distinct exercises the day shows for each workout version: the
/// exercises marked with the version or a contained one, plus the ones with
/// no version marker, which every version shows (RF-17: short ⊂ medium ⊂
/// full).
Map<PlanVersion, int> exerciseCountByVersion(List<SlotData> slots) {
  final shownIn = <int, Set<PlanVersion>>{};
  for (final config in slots.expand((slot) => slot.setConfigs)) {
    final entryVersion = parseEntryComment(config.comment).version;
    for (final version in PlanVersion.values) {
      if (entryVersion == null || version.includes(entryVersion)) {
        shownIn.putIfAbsent(config.exerciseId, () => {}).add(version);
      }
    }
  }
  return {
    for (final version in PlanVersion.values)
      version: shownIn.values.where((versions) => versions.contains(version)).length,
  };
}

/// Whether the day leaves a version to choose: at least two distinct known
/// versions among its entries.
bool versionChoiceOffered(List<SlotData> slots) => {
  for (final config in slots.expand((slot) => slot.setConfigs))
    parseEntryComment(config.comment).version,
}.nonNulls.length > 1;

/// The version of the day (RF-17) in the gym mode: keeps only the pages of
/// the exercises the chosen version shows, offers the choice on the start
/// page and resets it when the workout is over.
///
/// Takes the version from [selectedVersionProvider]; nothing else is
/// installed here — the wiring into `installed_hooks.dart` is another
/// ticket.
class VersionHooks extends WorkoutHooks {
  VersionHooks(this._ref);

  final Ref _ref;

  @override
  List<PageEntry> arrangePages(List<PageEntry> pages) {
    final selected = _ref.read(selectedVersionProvider);
    if (selected == PlanVersion.full) {
      return pages;
    }
    return keepSlotPages(pages, (slotPage) {
      final entryVersion = parseEntryComment(slotPage.setConfigData?.comment ?? '').version;
      return entryVersion == null || selected.includes(entryVersion);
    });
  }

  @override
  List<Widget> startPageSections(BuildContext context) => const [VersionSelector()];

  @override
  void onWorkoutCleared() => _ref.read(selectedVersionProvider.notifier).resetToFull();
}
