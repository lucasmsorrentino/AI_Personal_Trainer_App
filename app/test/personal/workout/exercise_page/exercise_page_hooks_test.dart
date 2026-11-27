/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page.dart';
import 'package:wger/personal/workout/exercise_page/exercise_page_hooks.dart';

import '../../../../test_data/exercises.dart';

void main() {
  final config = SetConfigData(exerciseId: testSquats.id, exercise: testSquats, slotEntryId: 101);

  SlotPageEntry slotPage(SlotPageType type, String key, int index) => SlotPageEntry(
    type: type,
    pageIndex: index,
    setIndex: 0,
    key: key,
    setConfigData: config,
  );

  List<PageEntry> upstreamPages() => [
    PageEntry(type: PageType.start, pageIndex: 0, key: 'start'),
    PageEntry(
      type: PageType.set,
      pageIndex: 1,
      key: 'slot:101:1',
      slotPages: [
        slotPage(SlotPageType.exerciseOverview, 'overview:101:1', 1),
        slotPage(SlotPageType.log, 'log:101:1', 2),
        slotPage(SlotPageType.timer, 'timer:101:1', 3),
        slotPage(SlotPageType.log, 'log:101:2', 4),
        slotPage(SlotPageType.timer, 'timer:101:2', 5),
      ],
    ),
    PageEntry(type: PageType.session, pageIndex: 6, key: 'session'),
    PageEntry(type: PageType.workoutSummary, pageIndex: 7, key: 'summary'),
  ];

  test('one screen per exercise: the sets of an exercise share one index, without rests', () {
    final pages = const ExercisePageHooks().arrangePages(upstreamPages());

    expect(pages.map((p) => p.pageIndex), [0, 1, 2, 3]);
    final exercise = pages[1];
    expect(exercise.slotPages.map((s) => s.key), ['log:101:1', 'log:101:2']);
    expect(exercise.slotPages.map((s) => s.pageIndex), [1, 1]);
  });

  testWidgets('every exercise page is drawn by the exercise screen', (tester) async {
    late BuildContext context;
    await tester.pumpWidget(
      Builder(
        builder: (ctx) {
          context = ctx;
          return const SizedBox();
        },
      ),
    );
    final controller = PageController();
    addTearDown(controller.dispose);
    final pages = const ExercisePageHooks().arrangePages(upstreamPages());

    final drawn = const ExercisePageHooks().exercisePage(context, controller, pages[1]);

    expect(drawn, isA<ExercisePage>());
    expect((drawn! as ExercisePage).page.key, 'slot:101:1');
  });

  test('the exercise screen takes over the workout notification', () {
    expect(const ExercisePageHooks().replacesWorkoutNotification, isTrue);
  });
}
