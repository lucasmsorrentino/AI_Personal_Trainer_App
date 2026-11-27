/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/intro/exercise_details_sheet.dart';

import '../../../../test_data/exercises.dart';
import 'intro_harness.dart';

/// Rows of one entry with an alternative with an id and one without
List<SetRowInfo> _rowsWithAlternatives() => introRows(
  introConfig(
    testSquats,
    101,
    comment:
        'Esquerda · [completa] Alt.: Agachamento taça com halter (412) ou '
        'Flexão livre · Quadril para trás.',
    reps: 8,
    maxReps: 10,
    rest: 90,
  ),
  3,
  side: PlanSide.left,
);

void main() {
  testWidgets('alternatives are not tappable without the action or without an id', (tester) async {
    final rows = _rowsWithAlternatives();

    await pumpSheetHost(tester, rows: rows);
    expect(find.text('Agachamento taça com halter'), findsOneWidget);
    expect(find.byType(ActionChip), findsNothing, reason: 'no action handed to the sheet');

    // With the action, only the alternative with an id answers the touch;
    // «Flexão livre», without one, stays a plain tag. The sheet of the
    // first part closes before the app of the second part comes up.
    await tester.tapAt(const Offset(400, 10));
    await tester.pumpAndSettle();
    expect(find.byType(ExerciseDetailsSheet), findsNothing);
    await pumpSheetHost(
      tester,
      rows: rows,
      onAlternative: (_, _, _) {},
    );
    expect(find.byType(ActionChip), findsOneWidget);
    expect(find.text('Flexão livre'), findsOneWidget);
  });

  testWidgets(
    'a tappable alternative calls the given action with the alternative and closes the sheet',
    (tester) async {
      var calledName = '';
      var calledExerciseId = 0;
      var calledRowKey = '';
      var sheetStillUpWhenCalled = true;
      BuildContext? hostContext;
      late BuildContext receivedContext;

      await pumpSheetHost(
        tester,
        rows: _rowsWithAlternatives(),
        onHostContext: (context) => hostContext = context,
        onAlternative: (context, row, alternative) {
          receivedContext = context;
          calledName = alternative.name;
          calledExerciseId = alternative.exerciseId ?? 0;
          calledRowKey = row.key;
          sheetStillUpWhenCalled = find.byType(ExerciseDetailsSheet).evaluate().isNotEmpty;
          // The action navigates with the context it receives: it only works
          // with the context of the screen that opened the sheet, mounted
          expect(context.mounted, isTrue);
          Navigator.of(context);
        },
      );

      await tester.tap(find.text('Agachamento taça com halter'));
      await tester.pumpAndSettle();

      expect(calledName, 'Agachamento taça com halter');
      expect(calledExerciseId, 412);
      expect(calledRowKey, 'log:101:1', reason: 'the first row of the exercise on the screen');
      expect(sheetStillUpWhenCalled, isFalse, reason: 'the sheet closes before the action runs');
      expect(
        identical(receivedContext, hostContext),
        isTrue,
        reason: 'the context of the screen that opened the sheet, not of the sheet',
      );
      expect(find.byType(ExerciseDetailsSheet), findsNothing);
    },
  );

  testWidgets('the other-exercise button is absent without the action', (tester) async {
    await pumpSheetHost(tester, rows: _rowsWithAlternatives());

    expect(find.text('Fiz outro exercício'), findsNothing);
  });

  testWidgets(
    'the other-exercise button closes the sheet and then calls the action with the first row of the exercise',
    (tester) async {
      var calledRowKey = '';
      var sheetStillUpWhenCalled = false;
      BuildContext? hostContext;
      late BuildContext receivedContext;

      await pumpSheetHost(
        tester,
        rows: _rowsWithAlternatives(),
        onHostContext: (context) => hostContext = context,
        onOtherExercise: (context, row) {
          receivedContext = context;
          calledRowKey = row.key;
          sheetStillUpWhenCalled = find.byType(ExerciseDetailsSheet).evaluate().isNotEmpty;
          // The action navigates with the context it receives: it only works
          // with the context of the screen that opened the sheet, mounted
          expect(context.mounted, isTrue);
          Navigator.of(context);
        },
      );

      await tester.tap(find.text('Fiz outro exercício'));
      await tester.pumpAndSettle();

      expect(calledRowKey, 'log:101:1', reason: 'the first row of the exercise on the screen');
      expect(sheetStillUpWhenCalled, isFalse, reason: 'the sheet closes before the action runs');
      expect(
        identical(receivedContext, hostContext),
        isTrue,
        reason: 'the context of the screen that opened the sheet, not of the sheet',
      );
      expect(find.byType(ExerciseDetailsSheet), findsNothing);
    },
  );

  testWidgets('a superset sheet has one other-exercise button per exercise', (tester) async {
    final curls = introRows(introConfig(testCurls, 301, reps: 8), 2);
    final deadLift = introRows(introConfig(testDeadLift, 302, reps: 5), 2);
    var calledRowKey = '';

    await pumpSheetHost(
      tester,
      rows: [...curls, ...deadLift],
      onOtherExercise: (context, row) => calledRowKey = row.key,
    );

    expect(find.text('Fiz outro exercício'), findsNWidgets(2));
    expect(find.text('Curls'), findsOneWidget, reason: 'the name on top of the block');
    expect(find.text('Dead Lift'), findsOneWidget);

    // The button of the second exercise is below the fold of the sheet
    final second = find.byKey(ValueKey('other-exercise-${testDeadLift.id}'));
    await tester.ensureVisible(second);
    await tester.pumpAndSettle();
    await tester.tap(second);
    await tester.pumpAndSettle();

    expect(calledRowKey, 'log:302:1', reason: 'the first row of the second exercise');
    expect(find.byType(ExerciseDetailsSheet), findsNothing);
  });
}
