/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/features/exercises/models/equipment.dart';
import 'package:wger/features/exercises/models/exercise.dart';
import 'package:wger/features/routines/models/repetition_unit.dart';
import 'package:wger/features/routines/models/set_config_data.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/intro/instruction.dart';

import '../../../../test_data/exercises.dart';

const _repetitions = RepetitionUnit(id: 1, name: 'Repetitions');

/// The unit «Seconds» of the server, with the id the plan really carries:
/// 3, written out so a wrong id in the code under test is not copied to
/// the fixture
const _seconds = RepetitionUnit(id: 3, name: 'Seconds');

SetConfigData _config(
  Exercise exercise,
  int entry, {
  String comment = '',
  num? reps,
  num? maxReps,
  num? rest,
  RepetitionUnit unit = _repetitions,
}) => SetConfigData(
  exerciseId: exercise.id,
  exercise: exercise,
  slotEntryId: entry,
  repetitions: reps,
  maxRepetitions: maxReps,
  restTime: rest,
  repetitionsUnitId: unit.id,
  repetitionsUnit: unit,
  comment: comment,
);

SetRowInfo _row(
  String key,
  int number,
  SetConfigData config,
  PlanSide side,
) => SetRowInfo(
  key: key,
  config: config,
  number: number,
  side: side,
  showExerciseName: false,
  done: false,
);

/// Three sets of one bilateral entry, 8 to 10 repetitions, rest [rest]
List<SetRowInfo> _plain({num? rest, num? reps = 8, num? maxReps = 10}) => [
  for (var n = 1; n <= 3; n++)
    _row(
      'log:101:$n',
      n,
      _config(
        testSquats,
        101,
        comment: '[completa] Quadril para trás.',
        reps: reps,
        maxReps: maxReps,
        rest: rest,
      ),
      PlanSide.none,
    ),
];

/// [perSide] sets of each side, one side at a time, interleaved as the
/// screen shows them; [firstOnScreen] is the side of the first row
List<SetRowInfo> _oneSideEach(
  PlanSide firstOnScreen,
  int perSide, {
  num? reps = 8,
  num? maxReps = 10,
  num? rest,
}) {
  final first = firstOnScreen == PlanSide.left ? (101, 'Esquerda') : (202, 'Direita');
  final second = firstOnScreen == PlanSide.left ? (202, 'Direita') : (101, 'Esquerda');
  SetConfigData configOf((int, String) side) => _config(
    testSideRaises,
    side.$1,
    comment: '${side.$2} · [completa] Devagar na descida.',
    reps: reps,
    maxReps: maxReps,
    rest: rest,
  );

  return [
    for (var n = 1; n <= perSide; n++) ...[
      _row('log:${first.$1}:$n', n, configOf(first), firstOnScreen),
      _row(
        'log:${second.$1}:$n',
        n,
        configOf(second),
        firstOnScreen == PlanSide.left ? PlanSide.right : PlanSide.left,
      ),
    ],
  ];
}

/// [perSide] sets of each side, one side at a time, interleaved as the
/// screen shows them, with a rest of its own for each side entry: the first
/// side on the screen rests [restOfFirst], the other [restOfSecond]
List<SetRowInfo> _oneSideEachRests(
  PlanSide firstOnScreen,
  int perSide, {
  required num restOfFirst,
  required num restOfSecond,
}) {
  final first = firstOnScreen == PlanSide.left ? (101, 'Esquerda') : (202, 'Direita');
  final second = firstOnScreen == PlanSide.left ? (202, 'Direita') : (101, 'Esquerda');
  SetConfigData configOf((int, String) side, num rest) => _config(
    testSideRaises,
    side.$1,
    comment: '${side.$2} · [completa] Devagar na descida.',
    reps: 8,
    maxReps: 10,
    rest: rest,
  );

  return [
    for (var n = 1; n <= perSide; n++) ...[
      _row('log:${first.$1}:$n', n, configOf(first, restOfFirst), firstOnScreen),
      _row(
        'log:${second.$1}:$n',
        n,
        configOf(second, restOfSecond),
        firstOnScreen == PlanSide.left ? PlanSide.right : PlanSide.left,
      ),
    ],
  ];
}

/// Rows of one entry without a side, one per rest of [rests]
List<SetRowInfo> _plainRests(List<num?> rests) => [
  for (var n = 1; n <= rests.length; n++)
    _row(
      'log:101:$n',
      n,
      _config(
        testSquats,
        101,
        comment: '[completa] Quadril para trás.',
        reps: 8,
        maxReps: 10,
        rest: rests[n - 1],
      ),
      PlanSide.none,
    ),
];

/// [sets] rows of one entry with the side read from [comment]
List<SetRowInfo> _singleEntry(
  String comment,
  PlanSide side,
  int sets, {
  num? reps = 10,
  num? maxReps = 12,
  num? rest,
  RepetitionUnit unit = _repetitions,
}) => [
  for (var n = 1; n <= sets; n++)
    _row(
      'log:301:$n',
      n,
      _config(
        testSideRaises,
        301,
        comment: comment,
        reps: reps,
        maxReps: maxReps,
        rest: rest,
        unit: unit,
      ),
      side,
    ),
];

void main() {
  group('the count', () {
    test('without a side', () {
      expect(
        instructionFor(_plain(), portuguese: true, withRest: false),
        '3 séries de 8 a 10 repetições.',
      );
    });

    test('one side at a time, the left one first on the screen', () {
      expect(
        instructionFor(_oneSideEach(PlanSide.left, 3), portuguese: true, withRest: false),
        '3 séries com cada lado. Em cada série, faça 8 a 10 repetições com o lado esquerdo e, '
        'logo em seguida, 8 a 10 com o lado direito.',
      );
    });

    test('one side at a time, the right one first on the screen', () {
      expect(
        instructionFor(_oneSideEach(PlanSide.right, 3), portuguese: true, withRest: false),
        '3 séries com cada lado. Em cada série, faça 8 a 10 repetições com o lado direito e, '
        'logo em seguida, 8 a 10 com o lado esquerdo.',
      );
    });

    test('both sides in the same row, starting on the left', () {
      expect(
        instructionFor(
          _singleEntry(
            'Cada lado, esquerda antes · [completa]',
            PlanSide.each,
            2,
            reps: 10,
            maxReps: 12,
          ),
          portuguese: true,
          withRest: false,
        ),
        '2 séries. Em cada série, faça 10 a 12 repetições com o lado esquerdo e, logo em seguida, '
        '10 a 12 com o lado direito: 20 a 24 repetições por série.',
      );
    });

    test('both sides in the same row, without a starting side', () {
      expect(
        instructionFor(
          _singleEntry('Cada lado · [completa]', PlanSide.each, 2, reps: 10, maxReps: 12),
          portuguese: true,
          withRest: false,
        ),
        '2 séries. Em cada série, faça 10 a 12 repetições com um lado e, logo em seguida, '
        '10 a 12 com o outro lado: 20 a 24 repetições por série.',
      );
    });

    test('both sides in the same row, in seconds, starting on the right', () {
      expect(
        instructionFor(
          _singleEntry(
            'Cada lado, direita antes · [completa]',
            PlanSide.each,
            2,
            reps: 20,
            maxReps: 30,
            unit: _seconds,
          ),
          portuguese: true,
          withRest: false,
        ),
        '2 séries. Em cada série, faça 20 a 30 segundos com o lado direito e, logo em seguida, '
        '20 a 30 com o lado esquerdo: 40 a 60 segundos por série.',
      );
    });

    test('in seconds without the unit object loaded, by the id alone', () {
      // The server's «Seconds» carries the id 3; its object was not
      // loaded, only the id came with the plan
      final config = SetConfigData(
        exerciseId: testSquats.id,
        exercise: testSquats,
        slotEntryId: 101,
        repetitions: 20,
        maxRepetitions: 30,
        restTime: 60,
        repetitionsUnitId: 3,
        comment: '[completa]',
      );
      final rows = [for (var n = 1; n <= 3; n++) _row('log:101:$n', n, config, PlanSide.none)];

      expect(
        instructionFor(rows, portuguese: true),
        '3 séries de 20 a 30 segundos. Entre as séries, descanse 60 segundos.',
      );
    });

    test('alternating, starting on the left', () {
      expect(
        instructionFor(
          _singleEntry(
            'Alternado, esquerda antes · [completa]',
            PlanSide.alternating,
            3,
            reps: 8,
            maxReps: 10,
          ),
          portuguese: true,
          withRest: false,
        ),
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: esquerda, direita, esquerda, direita. São 16 a 20 repetições por série, '
        'somando os dois lados.',
      );
    });

    test('alternating, starting on the right', () {
      expect(
        instructionFor(
          _singleEntry(
            'Alternado, direita antes · [completa]',
            PlanSide.alternating,
            3,
            reps: 8,
            maxReps: 10,
          ),
          portuguese: true,
          withRest: false,
        ),
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: direita, esquerda, direita, esquerda. São 16 a 20 repetições por série, '
        'somando os dois lados.',
      );
    });

    test('alternating, without a starting side', () {
      expect(
        instructionFor(
          _singleEntry('Alternado · [completa]', PlanSide.alternating, 3, reps: 8, maxReps: 10),
          portuguese: true,
          withRest: false,
        ),
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: uma de um lado, uma do outro. São 16 a 20 repetições por série, somando '
        'os dois lados.',
      );
    });

    test('only one side in the routine', () {
      expect(
        instructionFor(
          _singleEntry('Esquerda · [completa]', PlanSide.left, 3, reps: 8, maxReps: 10),
          portuguese: true,
          withRest: false,
        ),
        '3 séries de 8 a 10 repetições, só com o lado esquerdo.',
      );
    });

    test('a target without a range', () {
      expect(
        instructionFor(_plain(reps: 10, maxReps: null), portuguese: true, withRest: false),
        '3 séries de 10 repetições.',
      );
    });

    test('a single set', () {
      expect(
        instructionFor(_plain().take(1).toList(), portuguese: true, withRest: false),
        '1 série de 8 a 10 repetições.',
      );
    });

    test('sets with different targets among them', () {
      final rows = [
        _row(
          'log:101:1',
          1,
          _config(testSquats, 101, comment: '[completa]', reps: 8, maxReps: 10),
          PlanSide.none,
        ),
        _row(
          'log:101:2',
          2,
          _config(testSquats, 101, comment: '[completa]', reps: 9, maxReps: 11),
          PlanSide.none,
        ),
        _row(
          'log:101:3',
          3,
          _config(testSquats, 101, comment: '[completa]', reps: 10, maxReps: 12),
          PlanSide.none,
        ),
      ];

      expect(
        instructionFor(rows, portuguese: true, withRest: false),
        '3 séries. O alvo de cada série está na linha dela.',
      );
    });
  });

  group('the rest', () {
    test('one side at a time reads the rest of the rows that close each set', () {
      // Only the second side's rows carry the rest: they close each set
      final rows = [
        for (var n = 1; n <= 2; n++) ...[
          _row(
            'log:101:$n',
            n,
            _config(testSideRaises, 101, comment: 'Esquerda · [completa]', reps: 8, maxReps: 10),
            PlanSide.left,
          ),
          _row(
            'log:202:$n',
            n,
            _config(
              testSideRaises,
              202,
              comment: 'Direita · [completa]',
              reps: 8,
              maxReps: 10,
              rest: 60,
            ),
            PlanSide.right,
          ),
        ],
      ];

      expect(
        instructionFor(rows, portuguese: true),
        '2 séries com cada lado. Em cada série, faça 8 a 10 repetições com o lado esquerdo e, '
        'logo em seguida, 8 a 10 com o lado direito. Entre um lado e o outro não há descanso. '
        'Entre as séries, descanse 60 segundos.',
      );
    });

    test('alternating adds no rest between the sides, starting on the left', () {
      expect(
        instructionFor(
          _singleEntry(
            'Alternado, esquerda antes · [completa]',
            PlanSide.alternating,
            3,
            reps: 8,
            maxReps: 10,
            rest: 60,
          ),
          portuguese: true,
        ),
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: esquerda, direita, esquerda, direita. São 16 a 20 repetições por série, '
        'somando os dois lados. Entre um lado e o outro não há descanso. Entre as séries, '
        'descanse 60 segundos.',
      );
    });

    test('alternating adds no rest between the sides, starting on the right', () {
      expect(
        instructionFor(
          _singleEntry(
            'Alternado, direita antes · [completa]',
            PlanSide.alternating,
            3,
            reps: 8,
            maxReps: 10,
            rest: 60,
          ),
          portuguese: true,
        ),
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: direita, esquerda, direita, esquerda. São 16 a 20 repetições por série, '
        'somando os dois lados. Entre um lado e o outro não há descanso. Entre as séries, '
        'descanse 60 segundos.',
      );
    });

    test('alternating adds no rest between the sides, without a starting side', () {
      expect(
        instructionFor(
          _singleEntry(
            'Alternado · [completa]',
            PlanSide.alternating,
            3,
            reps: 8,
            maxReps: 10,
            rest: 60,
          ),
          portuguese: true,
        ),
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: uma de um lado, uma do outro. São 16 a 20 repetições por série, somando '
        'os dois lados. Entre um lado e o outro não há descanso. Entre as séries, '
        'descanse 60 segundos.',
      );
    });

    test('a single set adds nothing more', () {
      expect(
        instructionFor(_plain(rest: 90).take(1).toList(), portuguese: true),
        '1 série de 8 a 10 repetições.',
      );
    });

    test('the same rest everywhere', () {
      expect(
        instructionFor(_plain(rest: 90), portuguese: true),
        '3 séries de 8 a 10 repetições. Entre as séries, descanse 90 segundos.',
      );
    });

    test('no rest, or none informed, everywhere', () {
      expect(
        instructionFor(_plain(rest: 0).take(2).toList(), portuguese: true),
        '2 séries de 8 a 10 repetições. Entre as séries não há descanso.',
      );
      expect(
        instructionFor(_plain().take(2).toList(), portuguese: true),
        '2 séries de 8 a 10 repetições. Entre as séries não há descanso.',
      );
    });

    test('different rests among the sets', () {
      final rows = [
        _row(
          'log:101:1',
          1,
          _config(testSquats, 101, comment: '[completa]', reps: 8, maxReps: 10, rest: 60),
          PlanSide.none,
        ),
        _row(
          'log:101:2',
          2,
          _config(testSquats, 101, comment: '[completa]', reps: 8, maxReps: 10, rest: 90),
          PlanSide.none,
        ),
        _row(
          'log:101:3',
          3,
          _config(testSquats, 101, comment: '[completa]', reps: 8, maxReps: 10, rest: 120),
          PlanSide.none,
        ),
      ];

      expect(
        instructionFor(rows, portuguese: true),
        '3 séries de 8 a 10 repetições. O descanso de cada série aparece na barra, depois de '
        'marcar a série.',
      );
    });

    test('a zero rest among positive rests is a mixed rest', () {
      // The first set carries no rest at all, the other two rest 60: the
      // rests differ, so each set shows its own on the bar
      expect(
        instructionFor(_plainRests([0, 60, 60]), portuguese: true),
        '3 séries de 8 a 10 repetições. O descanso de cada série aparece na barra, depois de '
        'marcar a série.',
      );
    });

    test('an absent rest among positive rests is a mixed rest', () {
      expect(
        instructionFor(_plainRests([null, 60, 60]), portuguese: true),
        '3 séries de 8 a 10 repetições. O descanso de cada série aparece na barra, depois de '
        'marcar a série.',
      );
    });

    test('zero and absent together are no rest at all', () {
      expect(
        instructionFor(_plainRests([0, null, 0]), portuguese: true),
        '3 séries de 8 a 10 repetições. Entre as séries não há descanso.',
      );
    });

    test('one side at a time reads the rest of the side that closes the set, left first', () {
      // The left side comes first on the screen and rests 120; the right one
      // closes each set and rests 60 — the sentence carries the 60
      expect(
        instructionFor(
          _oneSideEachRests(PlanSide.left, 2, restOfFirst: 120, restOfSecond: 60),
          portuguese: true,
        ),
        '2 séries com cada lado. Em cada série, faça 8 a 10 repetições com o lado esquerdo e, '
        'logo em seguida, 8 a 10 com o lado direito. Entre um lado e o outro não há descanso. '
        'Entre as séries, descanse 60 segundos.',
      );
    });

    test('one side at a time reads the rest of the side that closes the set, right first', () {
      // Now the right side comes first and rests 120; the left one closes
      // each set and rests 60
      expect(
        instructionFor(
          _oneSideEachRests(PlanSide.right, 2, restOfFirst: 120, restOfSecond: 60),
          portuguese: true,
        ),
        '2 séries com cada lado. Em cada série, faça 8 a 10 repetições com o lado direito e, '
        'logo em seguida, 8 a 10 com o lado esquerdo. Entre um lado e o outro não há descanso. '
        'Entre as séries, descanse 60 segundos.',
      );
    });
  });

  group('the six proof sentences', () {
    test('first', () {
      expect(
        instructionFor(_plain(rest: 90), portuguese: true),
        '3 séries de 8 a 10 repetições. Entre as séries, descanse 90 segundos.',
      );
    });

    test('second', () {
      expect(
        instructionFor(_oneSideEach(PlanSide.left, 3, rest: 60), portuguese: true),
        '3 séries com cada lado. Em cada série, faça 8 a 10 repetições com o lado esquerdo e, '
        'logo em seguida, 8 a 10 com o lado direito. Entre um lado e o outro não há descanso. '
        'Entre as séries, descanse 60 segundos.',
      );
    });

    test('third', () {
      expect(
        instructionFor(
          _singleEntry(
            'Cada lado, esquerda antes · [completa]',
            PlanSide.each,
            2,
            reps: 10,
            maxReps: 12,
            rest: 30,
          ),
          portuguese: true,
        ),
        '2 séries. Em cada série, faça 10 a 12 repetições com o lado esquerdo e, logo em seguida, '
        '10 a 12 com o lado direito: 20 a 24 repetições por série. Entre um lado e o outro não '
        'há descanso. Entre as séries, descanse 30 segundos.',
      );
    });

    test('fourth', () {
      expect(
        instructionFor(
          _singleEntry(
            'Alternado, esquerda antes · [completa]',
            PlanSide.alternating,
            3,
            reps: 8,
            maxReps: 10,
            rest: 60,
          ),
          portuguese: true,
        ),
        '3 séries. Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a cada '
        'repetição: esquerda, direita, esquerda, direita. São 16 a 20 repetições por série, '
        'somando os dois lados. Entre um lado e o outro não há descanso. Entre as séries, '
        'descanse 60 segundos.',
      );
    });

    test('fifth', () {
      expect(
        instructionFor(
          _singleEntry(
            'Cada lado, direita antes · [completa]',
            PlanSide.each,
            2,
            reps: 20,
            maxReps: 30,
            rest: 15,
            unit: _seconds,
          ),
          portuguese: true,
        ),
        '2 séries. Em cada série, faça 20 a 30 segundos com o lado direito e, logo em seguida, '
        '20 a 30 com o lado esquerdo: 40 a 60 segundos por série. Entre um lado e o outro não '
        'há descanso. Entre as séries, descanse 15 segundos.',
      );
    });

    test('sixth', () {
      expect(
        instructionFor(_plain(rest: 0).take(2).toList(), portuguese: true),
        '2 séries de 8 a 10 repetições. Entre as séries não há descanso.',
      );
    });
  });

  group('the instruction in English', () {
    test('one side at a time', () {
      expect(
        instructionFor(_oneSideEach(PlanSide.left, 3, rest: 60), portuguese: false),
        '3 sets on each side. In each set, do 8 to 10 reps with the left side and, right after, '
        '8 to 10 with the right side. There is no rest between one side and the other. '
        'Between sets, rest 60 seconds.',
      );
    });

    test('alternating', () {
      expect(
        instructionFor(
          _singleEntry(
            'Alternado, esquerda antes · [completa]',
            PlanSide.alternating,
            3,
            reps: 8,
            maxReps: 10,
            rest: 60,
          ),
          portuguese: false,
        ),
        '3 sets. In each set, do 8 to 10 reps with each side, switching sides on every rep: '
        'left, right, left, right. That is 16 to 20 reps per set, adding both sides. '
        'There is no rest between one side and the other. Between sets, rest 60 seconds.',
      );
    });
  });

  group('the exercise of a superset screen', () {
    test('an exercise without sides of its own is the count alone', () {
      expect(
        supersetInstructionFor(_plain(rest: 90), portuguese: true),
        '3 séries de 8 a 10 repetições.',
      );
    });

    test('one side at a time keeps the sentence between the sides', () {
      expect(
        supersetInstructionFor(_oneSideEach(PlanSide.left, 3, rest: 60), portuguese: true),
        '3 séries com cada lado. Em cada série, faça 8 a 10 repetições com o lado esquerdo e, '
        'logo em seguida, 8 a 10 com o lado direito. Entre um lado e o outro não há descanso.',
      );
    });

    test('both sides in the same row keep the sentence between the sides', () {
      expect(
        supersetInstructionFor(
          _singleEntry(
            'Cada lado, direita antes · [completa]',
            PlanSide.each,
            2,
            reps: 20,
            maxReps: 30,
            rest: 15,
            unit: _seconds,
          ),
          portuguese: true,
        ),
        '2 séries. Em cada série, faça 20 a 30 segundos com o lado direito e, logo em seguida, '
        '20 a 30 com o lado esquerdo: 40 a 60 segundos por série. Entre um lado e o outro não '
        'há descanso.',
      );
    });

    test('an exercise without a planned target has nothing to say', () {
      final rows = [
        for (var n = 1; n <= 2; n++)
          _row('log:101:$n', n, _config(testSquats, 101, comment: '[completa]'), PlanSide.none),
      ];

      expect(supersetInstructionFor(rows, portuguese: true), '');
      expect(restBetweenSetsFor(rows, portuguese: true), '');
    });

    test('in English', () {
      expect(
        supersetInstructionFor(_oneSideEach(PlanSide.left, 3, rest: 60), portuguese: false),
        '3 sets on each side. In each set, do 8 to 10 reps with the left side and, right '
        'after, 8 to 10 with the right side. There is no rest between one side and the other.',
      );
    });
  });

  group('the rest between the sets alone', () {
    test('the same rest everywhere', () {
      expect(
        restBetweenSetsFor(_plain(rest: 90), portuguese: true),
        'Entre as séries, descanse 90 segundos.',
      );
    });

    test('no rest, or none informed, everywhere', () {
      expect(
        restBetweenSetsFor(_plain(rest: 0).take(2).toList(), portuguese: true),
        'Entre as séries não há descanso.',
      );
      expect(
        restBetweenSetsFor(_plain().take(2).toList(), portuguese: true),
        'Entre as séries não há descanso.',
      );
    });

    test('different rests among the sets read on the bar', () {
      expect(
        restBetweenSetsFor(_plainRests([60, 90, 120]), portuguese: true),
        'O descanso de cada série aparece na barra, depois de marcar a série.',
      );
    });

    test('a single set says nothing', () {
      expect(restBetweenSetsFor(_plain(rest: 90).take(1).toList(), portuguese: true), '');
    });

    test('in English', () {
      expect(
        restBetweenSetsFor(_plain(rest: 90), portuguese: false),
        'Between sets, rest 90 seconds.',
      );
    });
  });

  // The oracle is the sentence written by hand from RF-03: the instruction
  // says the implement in words, after the count and before the rest
  group('the implement', () {
    const barbell = Equipment(id: 1, name: 'Barbell');
    const dumbbell = Equipment(id: 3, name: 'Dumbbell');

    /// Three sets, 8 to 10 repetitions, rest 90 s, the entry comment [comment]
    List<SetRowInfo> rowsWith(String comment, {Exercise? exercise}) => [
      for (var n = 1; n <= 3; n++)
        _row(
          'log:101:$n',
          n,
          _config(
            exercise ?? testSquats,
            101,
            comment: comment,
            reps: 8,
            maxReps: 10,
            rest: 90,
          ),
          PlanSide.none,
        ),
    ];

    const rest = 'Entre as séries, descanse 90 segundos.';

    test('the instruction says two dumbbells in words', () {
      expect(
        instructionFor(rowsWith('[completa] · 2 halteres'), portuguese: true),
        '3 séries de 8 a 10 repetições. Faça com dois halteres. $rest',
      );
    });

    test('the instruction says one dumbbell, the bar and the kettlebell in words', () {
      expect(
        instructionFor(rowsWith('[completa] · 1 halter'), portuguese: true),
        '3 séries de 8 a 10 repetições. Faça com um halter. $rest',
      );
      expect(
        instructionFor(rowsWith('[completa] · barra'), portuguese: true),
        '3 séries de 8 a 10 repetições. Faça com a barra. $rest',
      );
      expect(
        instructionFor(rowsWith('[completa] · kettlebell'), portuguese: true),
        '3 séries de 8 a 10 repetições. Faça com kettlebell. $rest',
      );
    });

    test('the instruction says the implement in English', () {
      expect(
        instructionFor(rowsWith('[completa] · 2 halteres'), portuguese: false),
        '3 sets of 8 to 10 reps. Use two dumbbells. Between sets, rest 90 seconds.',
      );
    });

    test('a note without implement leaves the instruction as it was', () {
      expect(
        instructionFor(rowsWith('[completa] Quadril para trás.'), portuguese: true),
        '3 séries de 8 a 10 repetições. $rest',
      );
    });

    test('without an implement in the note the wger equipment says it', () {
      expect(
        instructionFor(
          rowsWith('[completa]', exercise: testSquats.copyWith(equipment: const [barbell])),
          portuguese: true,
        ),
        '3 séries de 8 a 10 repetições. Faça com a barra. $rest',
      );
      expect(
        instructionFor(
          rowsWith('[completa]', exercise: testSquats.copyWith(equipment: const [dumbbell])),
          portuguese: true,
        ),
        '3 séries de 8 a 10 repetições. Faça com halteres. $rest',
      );
    });

    test('a swapped exercise says the implement of its own equipment, not the one of the note', () {
      final rows = rowsWith(
        '[completa] · 2 halteres',
        exercise: testSquats.copyWith(equipment: const [barbell]),
      );

      expect(
        instructionFor(rows, portuguese: true, swapped: true),
        '3 séries de 8 a 10 repetições. Faça com a barra. $rest',
      );
    });

    test('a swapped exercise without equipment says no implement', () {
      expect(
        instructionFor(rowsWith('[completa] · 2 halteres'), portuguese: true, swapped: true),
        '3 séries de 8 a 10 repetições. $rest',
      );
    });

    test('the exercise of a superset says its implement too', () {
      expect(
        supersetInstructionFor(rowsWith('[completa] · barra'), portuguese: true),
        '3 séries de 8 a 10 repetições. Faça com a barra.',
      );
    });
  });
}
