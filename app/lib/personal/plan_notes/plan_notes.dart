/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/personal/plan_notes/implement.dart';

/// Session block of a slot, read from the slot comment (`SlotData.comment`).
enum PlanBlock { prep, strength, unilateralStability, prevention, unknown }

/// Which side(s) an entry trains, read from the entry comment
/// (`SetConfigData.comment`).
enum PlanSide { none, left, right, each, alternating }

/// Workout version of the day: short ⊂ medium ⊂ full.
enum PlanVersion {
  short,
  medium,
  full;

  /// Whether an exercise marked [entry] is part of a workout of this
  /// version (short ⊂ medium ⊂ full).
  bool includes(PlanVersion entry) => entry.index <= index;
}

/// The parsed form of a slot comment written by the Coach.
class SlotNote {
  const SlotNote({required this.block, this.supersetGroup, required this.raw});

  final PlanBlock block;

  /// The superset letter («A»–«D»), when the comment carries one.
  final String? supersetGroup;

  /// The comment exactly as received.
  final String raw;
}

/// One alternative for a busy machine, read from the entry comment.
class AlternativeRef {
  const AlternativeRef({required this.name, this.exerciseId});

  final String name;

  /// The wger exercise id, when the comment carries it (`name (123)`).
  final int? exerciseId;
}

/// The parsed form of an entry comment written by the Coach.
class EntryNote {
  const EntryNote({
    required this.side,
    this.first,
    this.version,
    this.implement,
    this.alternatives = const [],
    required this.coachNote,
    required this.raw,
  });

  final PlanSide side;

  /// The side that starts (`left` or `right`); only filled when [side] is
  /// `each` or `alternating` and the comment says who starts.
  final PlanSide? first;

  final PlanVersion? version;

  /// What carries the weight (SPEC-004 version 3); null in a note of an older
  /// version and in an exercise without free weight.
  final Implement? implement;

  final List<AlternativeRef> alternatives;

  final String coachNote;

  /// The comment exactly as received.
  final String raw;
}

const _blockLabels = {
  'Preparo': PlanBlock.prep,
  'Força': PlanBlock.strength,
  'Unilateral e estabilidade': PlanBlock.unilateralStability,
  'Prevenção': PlanBlock.prevention,
};

const _supersetLetters = {'A', 'B', 'C', 'D'};

const _sideLabels = {
  'Esquerda': PlanSide.left,
  'Direita': PlanSide.right,
  'Cada lado': PlanSide.each,
  'Alternado': PlanSide.alternating,
};

const _versionLabels = {
  '[curta]': PlanVersion.short,
  '[média]': PlanVersion.medium,
  '[completa]': PlanVersion.full,
};

/// `Esquerda · `, `Cada lado, esquerda antes · `, … group(1) is a side that
/// never says who starts, group(2) one that may, group(3) the side that
/// starts, when the comment says it. A start marker after «Esquerda» or
/// «Direita» is off format and matches nothing.
final _sidePrefix = RegExp(
  r'^(?:(Esquerda|Direita)|(Cada lado|Alternado)(?:, (esquerda|direita) antes)?) · ',
);

/// `Agachamento taça com halter (412)`, the id being digits only.
final _alternativeWithId = RegExp(r'^(.*) \((\d+)\)$');

const _implementLabels = {
  'barra': Implement.barbell,
  '1 halter': Implement.oneDumbbell,
  '2 halteres': Implement.twoDumbbells,
  'kettlebell': Implement.kettlebell,
};

const _implementMarker = ' · ';
const _alternativesMarker = ' Alt.: ';
const _alternativeSeparator = ' ou ';
const _noteSeparator = ' · ';
const _supersetMarker = ' · superset ';

/// Reads the slot comment (`SlotData.comment`): block and superset letter.
///
/// Off-format or empty text is the [PlanBlock.unknown] block, without a
/// superset; this never throws.
SlotNote parseSlotComment(String comment) {
  final text = comment.trim();
  var blockText = text;
  String? supersetGroup;

  final markerIndex = text.indexOf(_supersetMarker);
  if (markerIndex != -1) {
    final letter = text.substring(markerIndex + _supersetMarker.length);
    if (!_supersetLetters.contains(letter)) {
      return SlotNote(block: PlanBlock.unknown, raw: comment);
    }
    blockText = text.substring(0, markerIndex);
    supersetGroup = letter;
  }

  return SlotNote(
    block: _blockLabels[blockText] ?? PlanBlock.unknown,
    supersetGroup: supersetGroup,
    raw: comment,
  );
}

/// Reads the entry comment (`SetConfigData.comment`): side, who starts,
/// version, implement, alternatives and coach note.
///
/// The version is the anchor: without it nothing is parsed and the whole
/// text becomes the coach note (a hand-written routine, where nothing is
/// lost). Off-format text falls into the empty defaults; this never throws.
EntryNote parseEntryComment(String comment) {
  var rest = comment;
  var side = PlanSide.none;
  PlanSide? first;

  final sideMatch = _sidePrefix.firstMatch(rest);
  if (sideMatch != null) {
    side = _sideLabels[sideMatch.group(1) ?? sideMatch.group(2)!]!;
    final startLabel = sideMatch.group(3);
    first = startLabel == null ? null : (startLabel == 'esquerda' ? PlanSide.left : PlanSide.right);
    rest = rest.substring(sideMatch.end);
  }

  PlanVersion? version;
  for (final label in _versionLabels.entries) {
    if (!rest.startsWith(label.key)) {
      continue;
    }

    // As in the Coach (notes.py, lookahead «(?= |\Z)»): a marker counts only
    // with a space or the end of the text after it; glued to text it is just
    // part of the note.
    final after = rest.substring(label.key.length);
    if (after.isNotEmpty && !after.startsWith(' ')) {
      continue;
    }

    version = label.value;
    rest = after;
    break;
  }
  if (version == null) {
    return EntryNote(side: PlanSide.none, coachNote: comment, raw: comment);
  }

  // Version three: ` · implemento` right after the version, followed by the
  // alternatives, the note or the end; anywhere else it is just note text
  Implement? implement;
  var hasImplementNote = false;
  for (final label in _implementLabels.entries) {
    final marked = '$_implementMarker${label.key}';
    if (!rest.startsWith(marked)) {
      continue;
    }

    final after = rest.substring(marked.length);
    if (after.isNotEmpty &&
        !after.startsWith(_alternativesMarker) &&
        !after.startsWith(_noteSeparator)) {
      continue;
    }

    implement = label.value;
    hasImplementNote = after.startsWith(_noteSeparator);
    rest = after;
    break;
  }

  var alternatives = const <AlternativeRef>[];
  var coachNote = '';
  if (rest.startsWith(_alternativesMarker)) {
    final afterMarker = rest.substring(_alternativesMarker.length);
    final noteIndex = afterMarker.indexOf(_noteSeparator);
    final alternativesText = noteIndex == -1 ? afterMarker : afterMarker.substring(0, noteIndex);
    coachNote = noteIndex == -1 ? '' : afterMarker.substring(noteIndex + _noteSeparator.length);
    if (alternativesText.isNotEmpty) {
      alternatives = [
        // A split piece without a name (never written by the Coach) is
        // dropped rather than handed to the alternative picker.
        for (final text in alternativesText.split(_alternativeSeparator))
          if (text.trim().isNotEmpty) _readAlternative(text),
      ];
    }
  } else if (hasImplementNote) {
    coachNote = rest.substring(_noteSeparator.length);
  } else if (rest.startsWith(' ')) {
    coachNote = rest.substring(1);
  } else {
    coachNote = rest;
  }

  return EntryNote(
    side: side,
    first: first,
    version: version,
    implement: implement,
    alternatives: alternatives,
    coachNote: coachNote,
    raw: comment,
  );
}

AlternativeRef _readAlternative(String text) {
  final idMatch = _alternativeWithId.firstMatch(text);
  if (idMatch == null) {
    return AlternativeRef(name: text);
  }

  // Digits only; an id too large for an int (never written by the Coach)
  // keeps the whole text as the name rather than throwing.
  final id = int.tryParse(idMatch.group(2)!);
  if (id == null) {
    return AlternativeRef(name: text);
  }

  return AlternativeRef(name: idMatch.group(1)!, exerciseId: id);
}
