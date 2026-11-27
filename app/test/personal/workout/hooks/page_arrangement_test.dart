/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/workout/hooks/page_arrangement.dart';

/// The pages of the wger gym mode for a day with two exercises of three sets,
/// with the exercise overview and the rest pages on: 17 screens.
List<PageEntry> upstreamDay() {
  var index = 1;
  PageEntry exercise(int slotEntryId) {
    final config = SetConfigData(exerciseId: slotEntryId, slotEntryId: slotEntryId);
    final first = index;
    return PageEntry(
      type: PageType.set,
      pageIndex: first,
      key: 'slot:$slotEntryId:1',
      slotPages: [
        SlotPageEntry(
          type: SlotPageType.exerciseOverview,
          pageIndex: index++,
          setIndex: 0,
          key: 'overview:$slotEntryId:1',
          setConfigData: config,
        ),
        for (var set = 1; set <= 3; set++) ...[
          SlotPageEntry(
            type: SlotPageType.log,
            pageIndex: index++,
            setIndex: set - 1,
            key: 'log:$slotEntryId:$set',
            setConfigData: config,
          ),
          SlotPageEntry(
            type: SlotPageType.timer,
            pageIndex: index++,
            setIndex: set,
            key: 'timer:$slotEntryId:$set',
            setConfigData: config,
          ),
        ],
      ],
    );
  }

  return [
    PageEntry(type: PageType.start, pageIndex: 0, key: 'start'),
    exercise(10),
    exercise(20),
    PageEntry(type: PageType.session, pageIndex: 15, key: 'session'),
    PageEntry(type: PageType.workoutSummary, pageIndex: 16, key: 'summary'),
  ];
}

/// The index of every screen, in order: the page itself for the start, session
/// and summary pages, every slot page for the exercises
List<int> indexes(List<PageEntry> pages) => [
  for (final page in pages)
    if (page.type == PageType.set) ...page.slotPages.map((s) => s.pageIndex) else page.pageIndex,
];

List<String> slotKeys(List<PageEntry> pages) => [
  for (final page in pages) ...page.slotPages.map((s) => s.key),
];

void main() {
  group('onePagePerExercise', () {
    test('onePagePerExercise keeps only the log entries and gives them one index', () {
      final arranged = onePagePerExercise(upstreamDay());

      expect(indexes(arranged), [0, 1, 1, 1, 2, 2, 2, 3, 4]);
      expect(
        arranged.expand((p) => p.slotPages).map((s) => s.type).toSet(),
        {SlotPageType.log},
      );
      expect(arranged.map((p) => p.pageIndex), [0, 1, 2, 3, 4]);
    });

    test('onePagePerExercise keeps the keys', () {
      final arranged = onePagePerExercise(upstreamDay());

      expect(arranged.map((p) => p.key), ['start', 'slot:10:1', 'slot:20:1', 'session', 'summary']);
      expect(slotKeys(arranged), [
        'log:10:1',
        'log:10:2',
        'log:10:3',
        'log:20:1',
        'log:20:2',
        'log:20:3',
      ]);
    });

    test('onePagePerExercise does not mutate its input', () {
      final pages = upstreamDay();

      onePagePerExercise(pages);

      expect(indexes(pages), List.generate(17, (i) => i));
      expect(pages[1].slotPages, hasLength(7));
      expect(pages.map((p) => p.pageIndex), [0, 1, 8, 15, 16]);
    });
  });

  group('keepSlotPages', () {
    test('keepSlotPages drops the refused entries and the page left without logs', () {
      final kept = keepSlotPages(
        upstreamDay(),
        (s) => s.type == SlotPageType.log && !s.key.startsWith('log:20:'),
      );

      expect(kept.map((p) => p.key), ['start', 'slot:10:1', 'session', 'summary']);
      expect(slotKeys(kept), ['log:10:1', 'log:10:2', 'log:10:3']);
      expect(indexes(kept), [0, 1, 2, 3, 4, 5]);
      expect(kept.map((p) => p.pageIndex), [0, 1, 4, 5]);
    });

    test('keepSlotPages keeps shared indexes shared', () {
      final kept = keepSlotPages(onePagePerExercise(upstreamDay()), (s) => s.key != 'log:10:2');

      expect(slotKeys(kept), ['log:10:1', 'log:10:3', 'log:20:1', 'log:20:2', 'log:20:3']);
      expect(indexes(kept), [0, 1, 1, 2, 2, 2, 3, 4]);
    });

    test('keepSlotPages does not mutate its input', () {
      final pages = upstreamDay();

      keepSlotPages(pages, (s) => s.type == SlotPageType.log);

      expect(indexes(pages), List.generate(17, (i) => i));
      expect(pages[2].slotPages, hasLength(7));
    });
  });
}
