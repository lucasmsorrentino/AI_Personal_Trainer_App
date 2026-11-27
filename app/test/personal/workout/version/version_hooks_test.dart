/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/installed_hooks.dart';
import 'package:wger/personal/workout/version/version_hooks.dart';

/// A selection fixed at construction, to drive `arrangePages` of the hook.
class _PresetVersion extends SelectedVersionNotifier {
  _PresetVersion(this.preset);

  final PlanVersion preset;

  @override
  PlanVersion build() => preset;
}

/// The pages as `VersionHooks.arrangePages` leaves them with [selected]
/// chosen, read from the hook itself.
List<PageEntry> arrangedWith(PlanVersion selected, List<PageEntry> pages) {
  final container = ProviderContainer.test(
    overrides: [
      selectedVersionProvider.overrideWith(() => _PresetVersion(selected)),
      workoutHooksProvider.overrideWith(VersionHooks.new),
    ],
  );
  addTearDown(container.dispose);
  return container.read(workoutHooksProvider).arrangePages(pages);
}

/// One exercise of the test day: [id] is the slot entry id and the exercise
/// id, [comment] the entry comment, [sets] how many sets it has.
class _Entry {
  const _Entry(this.id, this.comment, {this.sets = 1});

  final int id;
  final String comment;
  final int sets;
}

/// The pages of the wger gym mode for a day whose exercises are [entries],
/// with the exercise overview and the rest pages on: one overview per
/// exercise, then a log and a rest page per set.
List<PageEntry> dayPages(List<_Entry> entries) {
  var index = 1;
  PageEntry exercise(_Entry entry) {
    final config = SetConfigData(exerciseId: entry.id, slotEntryId: entry.id, comment: entry.comment);
    return PageEntry(
      type: PageType.set,
      pageIndex: index,
      key: 'slot:${entry.id}:1',
      slotPages: [
        SlotPageEntry(
          type: SlotPageType.exerciseOverview,
          pageIndex: index++,
          setIndex: 0,
          key: 'overview:${entry.id}:1',
          setConfigData: config,
        ),
        for (var set = 1; set <= entry.sets; set++) ...[
          SlotPageEntry(
            type: SlotPageType.log,
            pageIndex: index++,
            setIndex: set - 1,
            key: 'log:${entry.id}:$set',
            setConfigData: config,
          ),
          SlotPageEntry(
            type: SlotPageType.timer,
            pageIndex: index++,
            setIndex: set,
            key: 'timer:${entry.id}:$set',
            setConfigData: config,
          ),
        ],
      ],
    );
  }

  return [
    PageEntry(type: PageType.start, pageIndex: 0, key: 'start'),
    for (final entry in entries) exercise(entry),
    PageEntry(type: PageType.session, pageIndex: index, key: 'session'),
    PageEntry(type: PageType.workoutSummary, pageIndex: index + 1, key: 'summary'),
  ];
}

/// A day with an entry of each version and one without a marker: exercise 10
/// is short (two sets), 20 medium, 30 full, 40 without a version.
final mixedDay = dayPages([
  const _Entry(10, '[curta] Abre o treino', sets: 2),
  const _Entry(20, '[média]'),
  const _Entry(30, '[completa]'),
  const _Entry(40, 'sem marcador'),
]);

/// The index of every screen, in order, as in page_arrangement_test.dart
List<int> indexes(List<PageEntry> pages) => [
  for (final page in pages)
    if (page.type == PageType.set) ...page.slotPages.map((s) => s.pageIndex) else page.pageIndex,
];

List<String> slotKeys(List<PageEntry> pages) => [
  for (final page in pages) ...page.slotPages.map((s) => s.key),
];

void main() {
  test('the selected version is full before any choice is made', () {
    final container = ProviderContainer.test();

    expect(container.read(selectedVersionProvider), PlanVersion.full);
  });

  test('short keeps only the short entries', () {
    final arranged = arrangedWith(PlanVersion.short, mixedDay);

    expect(arranged.map((p) => p.key), ['start', 'slot:10:1', 'slot:40:1', 'session', 'summary']);
    expect(slotKeys(arranged), [
      'overview:10:1',
      'log:10:1',
      'timer:10:1',
      'log:10:2',
      'timer:10:2',
      'overview:40:1',
      'log:40:1',
      'timer:40:1',
    ]);
    expect(indexes(arranged), [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  });

  test('medium keeps short and medium', () {
    final arranged = arrangedWith(PlanVersion.medium, mixedDay);

    expect(arranged.map((p) => p.key), [
      'start',
      'slot:10:1',
      'slot:20:1',
      'slot:40:1',
      'session',
      'summary',
    ]);
    expect(slotKeys(arranged), [
      'overview:10:1',
      'log:10:1',
      'timer:10:1',
      'log:10:2',
      'timer:10:2',
      'overview:20:1',
      'log:20:1',
      'timer:20:1',
      'overview:40:1',
      'log:40:1',
      'timer:40:1',
    ]);
    expect(indexes(arranged), [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]);
  });

  test('full keeps everything', () {
    final arranged = arrangedWith(PlanVersion.full, mixedDay);

    expect(arranged.map((p) => p.key), mixedDay.map((p) => p.key));
    expect(slotKeys(arranged), slotKeys(mixedDay));
    expect(indexes(arranged), indexes(mixedDay));
  });

  test('an entry without a known version always stays', () {
    final pages = dayPages([
      const _Entry(40, 'sem marcador'),
      const _Entry(50, 'texto livre, sem versão'),
    ]);

    final arranged = arrangedWith(PlanVersion.short, pages);

    expect(slotKeys(arranged), slotKeys(pages));
    expect(indexes(arranged), indexes(pages));
  });

  test('an exercise left without sets is dropped', () {
    final arranged = arrangedWith(PlanVersion.short, mixedDay);

    expect(arranged.map((p) => p.key), isNot(contains('slot:20:1')));
    expect(arranged.map((p) => p.key), isNot(contains('slot:30:1')));
    expect(slotKeys(arranged), isNot(contains('log:20:1')));
  });

  test('the incoming pages are not mutated', () {
    final pages = mixedDay;

    arrangedWith(PlanVersion.short, pages);

    expect(indexes(pages), List.generate(17, (i) => i));
    expect(slotKeys(pages), hasLength(14));
    expect(pages.map((p) => p.pageIndex), [0, 1, 6, 9, 12, 15, 16]);
  });
}
