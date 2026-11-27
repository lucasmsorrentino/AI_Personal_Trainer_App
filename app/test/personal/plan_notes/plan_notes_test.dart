/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter_test/flutter_test.dart';
import 'package:wger/personal/plan_notes/implement.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';

void main() {
  // The oracle is the acceptance table of T-101, copied by hand: every
  // comment below is a literal the Coach writes, and every expected field
  // was written down from the table, never from the parser output.
  group('parseEntryComment', () {
    test('a bare version yields an empty note', () {
      const input = '[curta]';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('text after the version becomes the coach note', () {
      const input = '[curta] Ativação de glúteo, sem carga.';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, 'Ativação de glúteo, sem carga.');
      expect(note.raw, input);
    });

    test('reads one alternative without id', () {
      const input = '[curta] Alt.: Agachamento taça com halter';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Agachamento taça com halter');
      expect(note.alternatives.single.exerciseId, isNull);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('reads two alternatives without ids', () {
      const input = '[média] Alt.: Remada sentada na polia ou Remada unilateral com halteres';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.medium);
      expect(note.alternatives, hasLength(2));
      expect(note.alternatives[0].name, 'Remada sentada na polia');
      expect(note.alternatives[0].exerciseId, isNull);
      expect(note.alternatives[1].name, 'Remada unilateral com halteres');
      expect(note.alternatives[1].exerciseId, isNull);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('the note starts after the first middle dot past Alt.:', () {
      const input =
          '[completa] Alt.: Rotação externa deitado · Carga leve; também serve de ativação de escápulas.';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.full);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Rotação externa deitado');
      expect(note.alternatives.single.exerciseId, isNull);
      expect(note.coachNote, 'Carga leve; também serve de ativação de escápulas.');
      expect(note.raw, input);
    });

    test('reads an alternative with its wger id', () {
      const input = '[curta] Alt.: Agachamento taça com halter (412)';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Agachamento taça com halter');
      expect(note.alternatives.single.exerciseId, 412);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('reads the side prefix', () {
      const input = 'Esquerda · [completa] Alt.: Agachamento em passada com halteres (305)';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.left);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.full);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Agachamento em passada com halteres');
      expect(note.alternatives.single.exerciseId, 305);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('reads the cada lado side', () {
      const input = 'Cada lado · [curta] Ativação de glúteo, sem carga.';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.each);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, 'Ativação de glúteo, sem carga.');
      expect(note.raw, input);
    });

    test('a shortened name keeps its id', () {
      const input =
          'Direita · [completa] Alt.: Agachamento búlgaro com ap… (988) ou Agachamento em passada com ha… (305)';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.right);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.full);
      expect(note.alternatives, hasLength(2));
      expect(note.alternatives[0].name, 'Agachamento búlgaro com ap…');
      expect(note.alternatives[0].exerciseId, 988);
      expect(note.alternatives[1].name, 'Agachamento em passada com ha…');
      expect(note.alternatives[1].exerciseId, 305);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('an alternative without a name is discarded', () {
      const input = '[curta] Alt.: A ou  · n';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'A');
      expect(note.alternatives.single.exerciseId, isNull);
      expect(note.coachNote, 'n');
      expect(note.raw, input);
    });

    test('reads the note after an alternative with id', () {
      const input =
          '[média] Alt.: Desenvolvimento em pé com barra (77) · Ombro com cuidado: amplitude confortável, carg…';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.medium);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Desenvolvimento em pé com barra');
      expect(note.alternatives.single.exerciseId, 77);
      expect(note.coachNote, 'Ombro com cuidado: amplitude confortável, carg…');
      expect(note.raw, input);
    });

    test('free text becomes the coach note', () {
      const input = 'Minha anotação qualquer';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, isNull);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, 'Minha anotação qualquer');
      expect(note.raw, input);
    });

    test('an empty comment yields no version and an empty note', () {
      const input = '';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, isNull);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('reads the cada lado side and who starts', () {
      const input = 'Cada lado, esquerda antes · [curta] Ativação de glúteo, sem carga.';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.each);
      expect(note.first, PlanSide.left);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, 'Ativação de glúteo, sem carga.');
      expect(note.raw, input);
    });

    test('reads the alternating side and who starts', () {
      const input =
          'Alternado, direita antes · [completa] Alt.: Agachamento búlgaro com apoio no banco (988)';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.alternating);
      expect(note.first, PlanSide.right);
      expect(note.version, PlanVersion.full);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Agachamento búlgaro com apoio no banco');
      expect(note.alternatives.single.exerciseId, 988);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('alternating without a start leaves first null', () {
      const input = 'Alternado · [completa]';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.alternating);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.full);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('a version marker glued to text is not a marker', () {
      // As in the Coach (notes.py, lookahead «(?= |\Z)»): the marker counts
      // only with a space or the end of the text after it; glued to text the
      // whole comment stays the note, with no side and no version.
      const inputs = ['[completa]XYZ', 'Esquerda · [completa]XYZ'];

      for (final input in inputs) {
        final note = parseEntryComment(input);
        expect(note.side, PlanSide.none, reason: '"$input"');
        expect(note.first, isNull, reason: '"$input"');
        expect(note.version, isNull, reason: '"$input"');
        expect(note.alternatives, isEmpty, reason: '"$input"');
        expect(note.coachNote, input, reason: 'the whole text is the note: "$input"');
        expect(note.raw, input, reason: '"$input"');
      }
    });

    test('a bare marker with a side yields an empty note', () {
      const input = 'Direita · [média]';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.right);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.medium);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });

    test('the note keeps every middle dot past the first one after Alt.:', () {
      const input =
          '[curta] Alt.: Agachamento taça com halter ou Elevação pélvica · Na máquina do andar de cima · se ocupada, use o halter.';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.short);
      expect(note.alternatives, hasLength(2));
      expect(note.alternatives[0].name, 'Agachamento taça com halter');
      expect(note.alternatives[1].name, 'Elevação pélvica');
      expect(note.coachNote, 'Na máquina do andar de cima · se ocupada, use o halter.');
      expect(note.raw, input);
    });
  });

  // The oracle is the table of examples of SPEC-004 version 3 (lines 16 to 19
  // and the variations the grammar allows), copied by hand.
  group('parseEntryComment, implement of version three', () {
    test('the reader reads the implement of version three notes', () {
      const cases = {
        '[completa] · 2 halteres': Implement.twoDumbbells,
        'Esquerda · [completa] · 1 halter Alt.: Remada unilateral com um halter (305)':
            Implement.oneDumbbell,
        '[média] · barra · Ombro com cuidado: amplitude confortável.': Implement.barbell,
        '[curta] · kettlebell': Implement.kettlebell,
      };

      for (final entry in cases.entries) {
        expect(parseEntryComment(entry.key).implement, entry.value, reason: entry.key);
      }
    });

    test('the implement does not take the version, the side, the alternatives or the note', () {
      final note = parseEntryComment(
        'Esquerda · [completa] · 1 halter Alt.: Remada unilateral com um halter (305)',
      );

      expect(note.side, PlanSide.left);
      expect(note.version, PlanVersion.full);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Remada unilateral com um halter');
      expect(note.alternatives.single.exerciseId, 305);
      expect(note.coachNote, '');

      final withNote = parseEntryComment(
        '[média] · barra · Ombro com cuidado: amplitude confortável.',
      );
      expect(withNote.version, PlanVersion.medium);
      expect(withNote.alternatives, isEmpty);
      expect(withNote.coachNote, 'Ombro com cuidado: amplitude confortável.');
    });

    test('a note without implement is read as before', () {
      // Table line 19 (version two): implement none, the whole text is the note
      final note = parseEntryComment('[completa] Rotação externa devagar, sem carga.');

      expect(note.implement, isNull);
      expect(note.version, PlanVersion.full);
      expect(note.coachNote, 'Rotação externa devagar, sem carga.');
    });

    test('an implement after the alternatives is part of the note', () {
      final note = parseEntryComment('[média] Alt.: Remada sentada na polia (12) · barra');

      expect(note.implement, isNull);
      expect(note.alternatives.single.exerciseId, 12);
      expect(note.coachNote, 'barra');
    });

    test('a word that only starts like an implement is not one', () {
      final note = parseEntryComment('[curta] · barrinha de cereal');

      expect(note.implement, isNull);
      expect(note.version, PlanVersion.short);
    });
  });

  group('parseSlotComment', () {
    test('reads each block name', () {
      expect(parseSlotComment('Preparo').block, PlanBlock.prep);
      expect(parseSlotComment('Força').block, PlanBlock.strength);
      expect(parseSlotComment('Unilateral e estabilidade').block, PlanBlock.unilateralStability);
      expect(parseSlotComment('Prevenção').block, PlanBlock.prevention);
    });

    test('reads the superset letter', () {
      const input = 'Força · superset A';
      final note = parseSlotComment(input);

      expect(note.block, PlanBlock.strength);
      expect(note.supersetGroup, 'A');
      expect(note.raw, input);
    });

    test('a superset letter outside A-D is unknown', () {
      const input = 'Força · superset E';
      final note = parseSlotComment(input);

      expect(note.block, PlanBlock.unknown);
      expect(note.supersetGroup, isNull);
      expect(note.raw, input);
    });

    test('unknown slot text is the unknown block', () {
      final unknown = parseSlotComment('Aquecimento leve antes de começar');
      expect(unknown.block, PlanBlock.unknown);
      expect(unknown.supersetGroup, isNull);

      final empty = parseSlotComment('');
      expect(empty.block, PlanBlock.unknown);
      expect(empty.supersetGroup, isNull);
    });
  });

  group('PlanVersion.includes', () {
    test('includes follows short ⊂ medium ⊂ full', () {
      // A short workout only keeps exercises marked [curta].
      expect(PlanVersion.short.includes(PlanVersion.short), isTrue);
      expect(PlanVersion.short.includes(PlanVersion.medium), isFalse);
      expect(PlanVersion.short.includes(PlanVersion.full), isFalse);

      // A medium workout keeps [curta] and [média].
      expect(PlanVersion.medium.includes(PlanVersion.short), isTrue);
      expect(PlanVersion.medium.includes(PlanVersion.medium), isTrue);
      expect(PlanVersion.medium.includes(PlanVersion.full), isFalse);

      // A full workout keeps everything.
      expect(PlanVersion.full.includes(PlanVersion.short), isTrue);
      expect(PlanVersion.full.includes(PlanVersion.medium), isTrue);
      expect(PlanVersion.full.includes(PlanVersion.full), isTrue);
    });
  });

  group('parseEntryComment on odd input', () {
    test('never throws on odd input', () {
      const oddInputs = <String>[
        'Alt.:',
        '[curta] Alt.: ', // "Alt.:" with nothing after it
        'Esquerda · ',
        '[média] Alt.: A (x1)',
        '· · ·',
        'Cada lado, · [curta]',
        'Alternado, de cima antes · [curta]',
      ];

      for (final input in oddInputs) {
        final note = parseEntryComment(input);
        expect(note.raw, input, reason: 'raw must keep the text received: "$input"');
      }

      // When the side is not recognized, the whole text is the note.
      final commaWithoutStart = parseEntryComment('Cada lado, · [curta]');
      expect(commaWithoutStart.side, PlanSide.none);
      expect(commaWithoutStart.version, isNull);
      expect(commaWithoutStart.coachNote, 'Cada lado, · [curta]');

      final unknownStart = parseEntryComment('Alternado, de cima antes · [curta]');
      expect(unknownStart.side, PlanSide.none);
      expect(unknownStart.version, isNull);
      expect(unknownStart.coachNote, 'Alternado, de cima antes · [curta]');
    });

    test('a start marker after a single side is off format', () {
      // The start marker belongs to «Cada lado» and «Alternado» only; after
      // «Esquerda»/«Direita» the side is not recognized and the whole text
      // becomes the coach note.
      const inputs = ['Esquerda, direita antes · [curta]', 'Direita, esquerda antes · [curta]'];

      for (final input in inputs) {
        final note = parseEntryComment(input);
        expect(note.side, PlanSide.none, reason: 'the side is not recognized: "$input"');
        expect(note.first, isNull, reason: '"$input"');
        expect(note.version, isNull, reason: '"$input"');
        expect(note.alternatives, isEmpty, reason: '"$input"');
        expect(note.coachNote, input, reason: 'the whole text is the note: "$input"');
        expect(note.raw, input, reason: '"$input"');
      }
    });

    test('a side without a version is the whole note', () {
      const input = 'Esquerda · Minha anotação qualquer';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, isNull);
      expect(note.alternatives, isEmpty);
      expect(note.coachNote, input);
      expect(note.raw, input);
    });

    test('an alternative id too large for an int keeps the text as the name', () {
      const input = '[média] Alt.: Supino na máquina (99999999999999999999)';
      final note = parseEntryComment(input);

      expect(note.side, PlanSide.none);
      expect(note.first, isNull);
      expect(note.version, PlanVersion.medium);
      expect(note.alternatives, hasLength(1));
      expect(note.alternatives.single.name, 'Supino na máquina (99999999999999999999)');
      expect(note.alternatives.single.exerciseId, isNull);
      expect(note.coachNote, '');
      expect(note.raw, input);
    });
  });
}
