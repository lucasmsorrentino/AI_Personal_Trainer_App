/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/features/routines/models/page_progress.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/features/routines/providers/gym_state.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';

import '../../../../test_data/exercises.dart';

SetConfigData _config(Exercise exercise, int entry, {String comment = ''}) => SetConfigData(
  exerciseId: exercise.id,
  exercise: exercise,
  slotEntryId: entry,
  repetitions: 10,
  weight: 20,
  comment: comment,
);

SlotPageEntry _log(String key, SetConfigData config) => SlotPageEntry(
  type: SlotPageType.log,
  pageIndex: 1,
  setIndex: 0,
  key: key,
  setConfigData: config,
);

PageEntry _page(List<SlotPageEntry> slotPages) =>
    PageEntry(type: PageType.set, pageIndex: 1, key: 'slot:1:1', slotPages: slotPages);

void main() {
  test('one row per log slot page, in the order of the page, numbered within its entry', () {
    final left = _config(testSideRaises, 201, comment: 'Esquerda · [média]');
    final right = _config(testSideRaises, 202, comment: 'Direita · [média]');
    final page = _page([
      _log('log:201:1', left),
      _log('log:202:1', right),
      _log('log:201:2', left),
      _log('log:202:2', right),
    ]);

    final rows = rowsOf(page, GymModeState());

    expect(rows.map((r) => r.key), ['log:201:1', 'log:202:1', 'log:201:2', 'log:202:2']);
    expect(rows.map((r) => r.number), [1, 1, 2, 2]);
    expect(rows.map((r) => r.side), [PlanSide.left, PlanSide.right, PlanSide.left, PlanSide.right]);
    expect(rows.map((r) => r.config.slotEntryId), [201, 202, 201, 202]);
    expect(rows.every((r) => !r.showExerciseName), isTrue, reason: 'one exercise, two sides');
  });

  test('a routine written by hand has rows without a side', () {
    final config = _config(testSquats, 101, comment: 'Joelhos para fora');
    final page = _page([_log('log:101:1', config), _log('log:101:2', config)]);

    final rows = rowsOf(page, GymModeState());

    expect(rows.map((r) => r.side), [PlanSide.none, PlanSide.none]);
    expect(rows.map((r) => r.number), [1, 2]);
  });

  test('a screen with two exercises shows the exercise name on each row', () {
    final page = _page([
      _log('log:301:1', _config(testCurls, 301)),
      _log('log:302:1', _config(testDeadLift, 302)),
    ]);

    final rows = rowsOf(page, GymModeState());

    expect(rows.map((r) => r.showExerciseName), [true, true]);
    expect(rows.map((r) => r.number), [1, 1]);
  });

  test('done and the logged set come from the progress of the gym state', () {
    final config = _config(testSquats, 101);
    final page = _page([_log('log:101:1', config), _log('log:101:2', config)]);
    final logged = Log(id: 'abc', exerciseId: testSquats.id, repetitions: 9, weight: 22);

    final rows = rowsOf(
      page,
      GymModeState(progress: {'log:101:1': PageProgress(done: true, loggedEntry: logged)}),
    );

    expect(rows.map((r) => r.done), [true, false]);
    expect(rows.first.logged?.id, 'abc');
    expect(rows.first.logged?.repetitions, 9);
    expect(rows.last.logged, isNull);
  });

  test('slot pages that are not logs make no row', () {
    final config = _config(testSquats, 101);
    final page = _page([
      SlotPageEntry(
        type: SlotPageType.exerciseOverview,
        pageIndex: 1,
        setIndex: 0,
        key: 'overview:101:1',
        setConfigData: config,
      ),
      _log('log:101:1', config),
      SlotPageEntry(
        type: SlotPageType.timer,
        pageIndex: 1,
        setIndex: 1,
        key: 'timer:101:1',
        setConfigData: config,
      ),
    ]);

    expect(rowsOf(page, GymModeState()).map((r) => r.key), ['log:101:1']);
  });
}
