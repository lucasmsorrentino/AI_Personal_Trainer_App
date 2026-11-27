/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../../test_data/exercises.dart';
import 'intro_harness.dart';

void main() {
  testWidgets(
    'a superset shows the superset sentence with the rest of the last exercise and one instruction per exercise without it',
    (tester) async {
      final curls = introConfig(testCurls, 301, reps: 8, rest: 60);
      final deadLift = introConfig(testDeadLift, 302, reps: 5, rest: 60);
      final page = introPage(
        [
          for (var n = 1; n <= 2; n++) ...[
            introLog('log:301:$n', curls),
            introLog('log:302:$n', deadLift),
          ],
        ],
        key: 'slot:301:1',
      );

      await pumpIntro(
        tester,
        page: page,
        state: introState(
          slots: [
            introSlot('', [curls, curls, deadLift, deadLift]),
          ],
        ),
      );

      expect(
        find.text(
          'Superset: em cada série, faça os dois exercícios em seguida, sem descanso entre eles. '
          'O descanso vem depois do segundo. Entre as séries, descanse 60 segundos.',
        ),
        findsOneWidget,
        reason:
            'T-143: the rest between the sets moved from each exercise to the superset '
            'sentence, which reads the last exercise',
      );
      expect(find.text('Curls — 2 séries de 8 repetições.', findRichText: true), findsOneWidget);
      expect(
        find.text('Dead Lift — 2 séries de 5 repetições.', findRichText: true),
        findsOneWidget,
      );
    },
  );

  testWidgets('a superset says the rest between the sets of the last exercise', (tester) async {
    // The first exercise rests 60, the last one 90: the sentence carries
    // the 90, the rest after the second exercise closes each set
    final curls = introConfig(testCurls, 301, reps: 8, rest: 60);
    final deadLift = introConfig(testDeadLift, 302, reps: 5, rest: 90);
    final page = introPage(
      [
        for (var n = 1; n <= 2; n++) ...[
          introLog('log:301:$n', curls),
          introLog('log:302:$n', deadLift),
        ],
      ],
      key: 'slot:301:1',
    );

    await pumpIntro(
      tester,
      page: page,
      state: introState(
        slots: [
          introSlot('', [curls, curls, deadLift, deadLift]),
        ],
      ),
    );

    expect(
      find.text(
        'Superset: em cada série, faça os dois exercícios em seguida, sem descanso entre eles. '
        'O descanso vem depois do segundo. Entre as séries, descanse 90 segundos.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('a superset with no rest between the sets says so', (tester) async {
    // The first exercise rests 60, the last one nothing: no rest at all
    final curls = introConfig(testCurls, 301, reps: 8, rest: 60);
    final deadLift = introConfig(testDeadLift, 302, reps: 5, rest: 0);
    final page = introPage(
      [
        for (var n = 1; n <= 2; n++) ...[
          introLog('log:301:$n', curls),
          introLog('log:302:$n', deadLift),
        ],
      ],
      key: 'slot:301:1',
    );

    await pumpIntro(
      tester,
      page: page,
      state: introState(
        slots: [
          introSlot('', [curls, curls, deadLift, deadLift]),
        ],
      ),
    );

    expect(
      find.text(
        'Superset: em cada série, faça os dois exercícios em seguida, sem descanso entre eles. '
        'Entre as séries não há descanso.',
      ),
      findsOneWidget,
      reason:
          'review of T-143: the «O descanso vem depois do segundo.» half is left out — '
          'it would say the opposite of the zero',
    );
  });

  testWidgets('a superset in English shows the sentence with the rest of the last exercise', (
    tester) async {
    final curls = introConfig(testCurls, 301, reps: 8, rest: 60);
    final deadLift = introConfig(testDeadLift, 302, reps: 5, rest: 90);
    final page = introPage(
      [
        for (var n = 1; n <= 2; n++) ...[
          introLog('log:301:$n', curls),
          introLog('log:302:$n', deadLift),
        ],
      ],
      key: 'slot:301:1',
    );

    await pumpIntro(
      tester,
      page: page,
      state: introState(
        slots: [
          introSlot('', [curls, curls, deadLift, deadLift]),
        ],
      ),
      locale: const Locale('en'),
    );

    expect(
      find.text(
        'Superset: in each set, do both exercises in a row, with no rest between them. '
        'The rest comes after the second one. Between sets, rest 90 seconds.',
      ),
      findsOneWidget,
    );
    expect(find.text('Curls — 2 sets of 8 reps.', findRichText: true), findsOneWidget);
    expect(
      find.text('Dead Lift — 2 sets of 5 reps.', findRichText: true),
      findsOneWidget,
    );
  });

  testWidgets('a superset in English with no rest between the sets says so', (tester) async {
    // The first exercise rests 60, the last one nothing: no rest at all,
    // and the «rest comes after the second one» half stays out
    final curls = introConfig(testCurls, 301, reps: 8, rest: 60);
    final deadLift = introConfig(testDeadLift, 302, reps: 5, rest: 0);
    final page = introPage(
      [
        for (var n = 1; n <= 2; n++) ...[
          introLog('log:301:$n', curls),
          introLog('log:302:$n', deadLift),
        ],
      ],
      key: 'slot:301:1',
    );

    await pumpIntro(
      tester,
      page: page,
      state: introState(
        slots: [
          introSlot('', [curls, curls, deadLift, deadLift]),
        ],
      ),
      locale: const Locale('en'),
    );

    expect(
      find.text(
        'Superset: in each set, do both exercises in a row, with no rest between them. '
        'There is no rest between sets.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('a superset with a different rest per set points to the bar', (tester) async {
    // The sets of the last exercise rest 60 and 90: each one carries its
    // own, shown on the bar
    final curls = introConfig(testCurls, 301, reps: 8, rest: 60);
    final firstSet = introConfig(testDeadLift, 302, reps: 5, rest: 60);
    final secondSet = introConfig(testDeadLift, 302, reps: 5, rest: 90);
    final page = introPage(
      [
        introLog('log:301:1', curls),
        introLog('log:302:1', firstSet),
        introLog('log:301:2', curls),
        introLog('log:302:2', secondSet),
      ],
      key: 'slot:301:1',
    );

    await pumpIntro(
      tester,
      page: page,
      state: introState(
        slots: [
          introSlot('', [curls, curls, firstSet, secondSet]),
        ],
      ),
    );

    expect(
      find.text(
        'Superset: em cada série, faça os dois exercícios em seguida, sem descanso entre eles. '
        'O descanso vem depois do segundo. O descanso de cada série aparece na barra, depois '
        'de marcar a série.',
      ),
      findsOneWidget,
    );
  });

  testWidgets(
    'a superset exercise with both sides in the same row keeps the sentence between the sides',
    (tester) async {
      final curls = introConfig(testCurls, 301, reps: 8, rest: 90);
      final deadLift = introConfig(
        testDeadLift,
        302,
        comment: 'Cada lado, esquerda antes · [completa]',
        reps: 5,
        rest: 30,
      );
      final page = introPage(
        [
          for (var n = 1; n <= 2; n++) ...[
            introLog('log:301:$n', curls),
            introLog('log:302:$n', deadLift),
          ],
        ],
        key: 'slot:301:1',
      );

      await pumpIntro(
        tester,
        page: page,
        state: introState(
          slots: [
            introSlot('', [curls, curls, deadLift, deadLift]),
          ],
        ),
      );

      expect(
        find.text(
          'Dead Lift — 2 séries. Em cada série, faça 5 repetições com o lado esquerdo e, logo '
          'em seguida, 5 com o lado direito: 10 repetições por série. Entre um lado e o outro '
          'não há descanso.',
          findRichText: true,
        ),
        findsOneWidget,
        reason: 'the sentence between the sides is back; the rest between the sets stays out',
      );
      expect(
        find.text(
          'Superset: em cada série, faça os dois exercícios em seguida, sem descanso entre eles. '
          'O descanso vem depois do segundo. Entre as séries, descanse 30 segundos.',
        ),
        findsOneWidget,
      );
    },
  );

  testWidgets('the instruction is never cut', (tester) async {
    tester.view.physicalSize = const Size(320, 2400);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final config = introConfig(
      testSideRaises,
      301,
      comment: 'Alternado, esquerda antes · [completa]',
      reps: 8,
      maxReps: 10,
      rest: 60,
    );
    final page = introPage([for (var n = 1; n <= 3; n++) introLog('log:301:$n', config)]);

    await pumpIntro(tester, page: page);

    const instruction =
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: esquerda, direita, esquerda, direita. São 16 a 20 repetições por série, '
        'somando os dois lados. Entre um lado e o outro não há descanso. Entre as séries, '
        'descanse 60 segundos.';
    expect(find.text(instruction), findsOneWidget);

    final text = tester.widget<Text>(find.text(instruction));
    expect(text.maxLines, isNull);
    expect(text.overflow, isNot(TextOverflow.ellipsis));
  });

  testWidgets('shows the block and the superset letter', (tester) async {
    final curls = introConfig(testCurls, 301, reps: 8);
    final deadLift = introConfig(testDeadLift, 302, reps: 5);
    final page = introPage(
      [introLog('log:301:1', curls), introLog('log:302:1', deadLift)],
      key: 'slot:301:1',
    );

    await pumpIntro(
      tester,
      page: page,
      state: introState(
        slots: [
          introSlot('Força · superset A', [curls, deadLift]),
        ],
      ),
    );

    expect(find.text('Força'), findsOneWidget);
    expect(find.text('Superset A'), findsOneWidget);
  });

  testWidgets('the intro shows no raw tags', (tester) async {
    const comment =
        'Alternado, esquerda antes · [média] Alt.: Agachamento taça com halter (412) · '
        'Joelhos para fora.';
    final config = introConfig(
      testSideRaises,
      301,
      comment: comment,
      reps: 8,
      maxReps: 10,
      rest: 60,
    );
    final page = introPage([for (var n = 1; n <= 3; n++) introLog('log:301:$n', config)]);

    await pumpIntro(tester, page: page);

    for (final tag in ['[curta]', '[média]', '[completa]', 'Alt.:', 'Cada lado', 'Alternado']) {
      expect(find.textContaining(tag), findsNothing, reason: tag);
    }
    expect(find.text(comment), findsNothing, reason: 'the comment as it is');
  });

  testWidgets('the sheet shows the coach note, the alternatives by name and the version line', (
    tester,
  ) async {
    const comment =
        'Esquerda · [completa] Alt.: Agachamento taça com halter (412) ou '
        'Flexão de quadril na polia (91) · Quadril para trás.';
    final config = introConfig(testSquats, 101, comment: comment, reps: 8, maxReps: 10, rest: 90);
    final page = introPage([for (var n = 1; n <= 3; n++) introLog('log:101:$n', config)]);

    await pumpIntro(tester, page: page);
    await openExplanations(tester);

    expect(find.text('Quadril para trás.'), findsOneWidget);
    expect(find.text('Máquina ocupada? Troque por:'), findsOneWidget);
    expect(find.text('Agachamento taça com halter'), findsOneWidget);
    expect(find.text('Flexão de quadril na polia'), findsOneWidget);
    expect(find.text('Entra a partir da versão completa'), findsOneWidget);
    expect(find.textContaining('(412)'), findsNothing, reason: 'the wger id of the alternative');
    expect(find.textContaining('(91)'), findsNothing);
  });

  testWidgets('the sheet shows the exercise description', (tester) async {
    final config = introConfig(testSquats, 101, comment: '[completa]', reps: 10);
    final page = introPage([for (var n = 1; n <= 3; n++) introLog('log:101:$n', config)]);

    await pumpIntro(tester, page: page);
    await openExplanations(tester);

    expect(
      find.text(
        'It was a bright cold day in April, and the clocks were striking thirteen',
        findRichText: true,
      ),
      findsOneWidget,
    );
  });

  testWidgets('a comment outside the format is shown as written in the sheet', (tester) async {
    const comment = 'Minha anotação qualquer';
    final config = introConfig(testSquats, 101, comment: comment, reps: 8, maxReps: 10);
    final page = introPage([for (var n = 1; n <= 3; n++) introLog('log:101:$n', config)]);

    await pumpIntro(tester, page: page);
    expect(
      find.text('3 séries de 8 a 10 repetições. Entre as séries não há descanso.'),
      findsOneWidget,
      reason: 'the instruction reads like the no-side case',
    );

    await openExplanations(tester);
    expect(find.text(comment), findsOneWidget);
  });

  testWidgets('a routine without plan notes shows only the instruction and the button', (
    tester,
  ) async {
    final config = introConfig(testSquats, 101, reps: 10);
    final page = introPage([for (var n = 1; n <= 3; n++) introLog('log:101:$n', config)]);

    await pumpIntro(
      tester,
      page: page,
      state: introState(
        slots: [
          introSlot('', [config]),
        ],
      ),
    );

    expect(
      find.text('3 séries de 10 repetições. Entre as séries não há descanso.'),
      findsOneWidget,
    );
    expect(find.text('Explicações'), findsOneWidget);
    for (final block in ['Preparo', 'Força', 'Unilateral e estabilidade', 'Prevenção']) {
      expect(find.text(block), findsNothing, reason: block);
    }
    expect(find.textContaining('Superset:'), findsNothing);
    expect(find.byType(Text), findsNWidgets(2), reason: 'the instruction and the button');
  });
}
