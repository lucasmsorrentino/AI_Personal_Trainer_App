/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/features/routines/providers/gym_state.dart';

/// One screen per exercise: every page of type [PageType.set] keeps only its
/// log entries, all on the same page index. The keys stay as they were.
///
/// Returns copies, with the indexes of the whole list renumbered.
List<PageEntry> onePagePerExercise(List<PageEntry> pages) => _renumber([
  for (final page in pages)
    if (page.type == PageType.set)
      page.copyWith(slotPages: _sharingOneIndex(page.slotPages.where(_isLog).toList()))
    else
      page,
]);

/// Drops the slot pages [keep] refuses, and the set pages left without a log
/// entry. Slot pages of a page that shared an index keep sharing one.
///
/// Returns copies, with the indexes of the whole list renumbered.
List<PageEntry> keepSlotPages(List<PageEntry> pages, bool Function(SlotPageEntry) keep) {
  final kept = <PageEntry>[];
  for (final page in pages) {
    if (page.type != PageType.set) {
      kept.add(page);
      continue;
    }
    final slotPages = page.slotPages.where(keep).toList();
    if (slotPages.any(_isLog)) {
      kept.add(page.copyWith(slotPages: slotPages));
    }
  }
  return _renumber(kept);
}

bool _isLog(SlotPageEntry slotPage) => slotPage.type == SlotPageType.log;

List<SlotPageEntry> _sharingOneIndex(List<SlotPageEntry> slotPages) => [
  for (final slotPage in slotPages) slotPage.copyWith(pageIndex: slotPages.first.pageIndex),
];

/// Numbers the screens from 0, in the order of the list. Slot pages of one
/// page that shared an index keep sharing one. A set page without slot pages
/// takes no index, like in `GymStateNotifier.calculatePages`.
List<PageEntry> _renumber(List<PageEntry> pages) {
  var next = 0;
  final out = <PageEntry>[];
  for (final page in pages) {
    if (page.type != PageType.set) {
      out.add(page.copyWith(pageIndex: next++));
      continue;
    }

    final first = next;
    final newIndexes = <int, int>{};
    final slotPages = [
      for (final slotPage in page.slotPages)
        slotPage.copyWith(pageIndex: newIndexes.putIfAbsent(slotPage.pageIndex, () => next++)),
    ];
    out.add(page.copyWith(pageIndex: first, slotPages: slotPages));
  }
  return out;
}

/// The number of screens of [pages]: one per distinct page index. A page of
/// type [PageType.set] counts by its slot pages, every other page by itself.
int countScreens(List<PageEntry> pages) => {
  for (final page in pages)
    if (page.type == PageType.set) ...page.slotPages.map((s) => s.pageIndex) else page.pageIndex,
}.length;
