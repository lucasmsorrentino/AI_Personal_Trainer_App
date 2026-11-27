/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:wger/personal/plan_notes/exercise_implement.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';
import 'package:wger/personal/workout/exercise_page/exercise_rows.dart';
import 'package:wger/personal/workout/intro/intro_strings.dart';
import 'package:wger/personal/workout/repetition_units.dart';

/// The instruction of one exercise, written out in full (RF-06): how many
/// sets, how many repetitions (or seconds) with each side in each set, the
/// total of a set when there are two sides, the order of the sides, what it is
/// done with (RF-03) and the rest. Two parts, in this order: the count, with
/// the implement, and the rest.
///
/// The [rows] are the rows of one exercise of the exercise screen, in the
/// order of the screen: in the one-side-at-a-time case the side of the
/// first row is the one that comes first. [portuguese] picks the language
/// of the sentence; [withRest] (the default) adds the rest after the count.
/// Rows without a planned target have nothing to say: the answer is empty.
///
/// [swapped] says the exercise on the rows took the place of the one of the
/// plan: the implement then comes from its wger equipment, not from the note
/// (RF-03).
String instructionFor(
  List<SetRowInfo> rows, {
  required bool portuguese,
  bool withRest = true,
  bool swapped = false,
}) {
  if (rows.isEmpty || rows.any((row) => row.config.repetitions == null)) {
    return '';
  }

  final strings = IntroStrings.byLanguage(portuguese: portuguese);
  final implement = implementFor(
    comment: rows.first.config.comment,
    exercise: rows.first.config.exercise,
    swapped: swapped,
  );
  final counted = _count(rows, strings);
  final count = implement == null ? counted : '$counted ${strings.implementSentence(implement)}';
  if (!withRest) {
    return count;
  }
  final rest = _rest(rows, strings);
  return rest.isEmpty ? count : '$count $rest';
}

/// The instruction of one exercise of a superset screen: the count and,
/// when the exercise has two sides of its own — one side at a time, both
/// in the same row or alternating —, the sentence that there is no rest
/// between them. The rest between the sets stays out of each exercise:
/// the superset sentence says it once, read from the last exercise of
/// the superset with [restBetweenSetsFor] (RF-03, T-143).
String supersetInstructionFor(
  List<SetRowInfo> rows, {
  required bool portuguese,
  bool swapped = false,
}) {
  final count = instructionFor(rows, portuguese: portuguese, withRest: false, swapped: swapped);
  if (count.isEmpty) {
    return '';
  }
  final betweenSides = _restBetweenSides(
    rows,
    IntroStrings.byLanguage(portuguese: portuguese),
  );
  return betweenSides.isEmpty ? count : '$count $betweenSides';
}

/// The sentence the superset screen says about itself (RF-03, T-143): the
/// fixed superset sentence, the rest between the sets after it, read from
/// the rows of the **last** exercise of the superset — they are the rows
/// that close each set of the superset. With no rest between the sets at
/// all, the half «o descanso vem depois do segundo» is left out: it would
/// say the opposite of the zero (review of T-143).
String supersetSentenceFor(List<SetRowInfo> rows, {required bool portuguese}) {
  final strings = IntroStrings.byLanguage(portuguese: portuguese);
  final rest = restBetweenSetsFor(rows, portuguese: portuguese);
  final rests = _closingRests(rows);
  final noRestAtAll = rests != null && rests.length == 1 && rests.first == 0;
  final sentence = strings.supersetSentence(restAfterSecond: !noRestAtAll);
  return rest.isEmpty ? sentence : '$sentence $rest';
}

/// The sentence about the rest between the sets of [rows], in the three
/// T-109 forms: the same rest everywhere, no rest at all, or one rest
/// per set read on the bar. Empty with a single set, when there is
/// nothing between.
///
/// The superset screen (RF-03, T-143) appends it to the superset
/// sentence, read from the rows of the **last** exercise of the
/// superset: they are the rows that close each set of the superset.
String restBetweenSetsFor(List<SetRowInfo> rows, {required bool portuguese}) {
  if (rows.isEmpty || rows.any((row) => row.config.repetitions == null)) {
    return '';
  }
  return _restBetweenSets(rows, IntroStrings.byLanguage(portuguese: portuguese));
}

String _count(List<SetRowInfo> rows, IntroStrings strings) {
  final sides = {for (final row in rows) row.side};
  final sets = rows.map((row) => row.number).reduce((a, b) => a > b ? a : b);
  final config = rows.first.config;
  final seconds = isSecondsRow(
    unitId: config.repetitionsUnitId,
    unit: config.repetitionsUnit,
  );
  final target = strings.target(config.repetitions!, config.maxRepetitions, seconds: seconds);
  final targetShort = strings.range(config.repetitions!, config.maxRepetitions);

  // Sets with different targets among them: the screen says so, each row
  // carries its own target
  final targets = {
    for (final row in rows)
      (
        row.config.repetitions!,
        row.config.maxRepetitions,
        isSecondsRow(unitId: row.config.repetitionsUnitId, unit: row.config.repetitionsUnit),
      ),
  };
  if (targets.length > 1) {
    return strings.setsWithTargetPerRow(sets);
  }

  String sameRow() {
    final (firstSide, secondSide) = _sidePair(strings, _firstOf(rows));
    return strings.bothSidesSameRow(
      target,
      firstSide,
      targetShort,
      secondSide,
      strings.target(
        config.repetitions! * 2,
        config.maxRepetitions == null ? null : config.maxRepetitions! * 2,
        seconds: seconds,
      ),
    );
  }

  String total() => strings.target(
    config.repetitions! * 2,
    config.maxRepetitions == null ? null : config.maxRepetitions! * 2,
    seconds: seconds,
  );

  final left = sides.contains(PlanSide.left);
  final right = sides.contains(PlanSide.right);
  if (left && right) {
    // One side at a time: two entries, the first row's side comes first
    final (firstSide, secondSide) = rows.first.side == PlanSide.left
        ? (strings.leftSide, strings.rightSide)
        : (strings.rightSide, strings.leftSide);
    return '${strings.setsOnEachSide(sets)} '
        '${strings.oneSideAfterOther(target, firstSide, targetShort, secondSide)}';
  }
  if (sides.length == 1) {
    // Only one side in the routine
    if (left) {
      return strings.plainSetsSingleSide(sets, target, strings.leftSide);
    }
    if (right) {
      return strings.plainSetsSingleSide(sets, target, strings.rightSide);
    }
    if (sides.contains(PlanSide.each)) {
      return '${strings.setsOnly(sets)} ${sameRow()}';
    }
    if (sides.contains(PlanSide.alternating)) {
      // Alternating in seconds reads like both sides in the same row
      return seconds
          ? '${strings.setsOnly(sets)} ${sameRow()}'
          : '${strings.setsOnly(sets)} '
                '${strings.alternating(target, _order(strings, _firstOf(rows)))} '
                '${strings.alternatingTotal(total())}';
    }
  }
  // Without a side, and anything the tables do not describe
  return strings.plainSets(sets, target);
}

String _rest(List<SetRowInfo> rows, IntroStrings strings) => [
  _restBetweenSides(rows, strings),
  _restBetweenSets(rows, strings),
].where((part) => part.isNotEmpty).join(' ');

/// «Entre um lado e o outro não há descanso», when the instruction
/// describes two sides of the same exercise
String _restBetweenSides(List<SetRowInfo> rows, IntroStrings strings) {
  final sides = {for (final row in rows) row.side};
  final betweenSides =
      sides.contains(PlanSide.each) ||
      sides.contains(PlanSide.alternating) ||
      (sides.contains(PlanSide.left) && sides.contains(PlanSide.right));
  return betweenSides ? strings.noRestBetweenSides : '';
}

/// The rest that closes each set of [rows]: with one side at a time it is
/// the side that comes after; in the other cases every row does. Null with
/// a single set, when there is nothing between. An absent rest counts as
/// zero, and zero takes part in the comparison: a set without rest among
/// sets with rest is a mixed rest, shown per set on the bar.
Set<num>? _closingRests(List<SetRowInfo> rows) {
  final sides = {for (final row in rows) row.side};
  final sets = rows.map((row) => row.number).reduce((a, b) => a > b ? a : b);
  if (sets <= 1) {
    return null;
  }
  final closing = sides.contains(PlanSide.left) && sides.contains(PlanSide.right)
      ? rows.where((row) => row.side != rows.first.side)
      : rows;
  return {for (final row in closing) row.config.restTime ?? 0};
}

String _restBetweenSets(List<SetRowInfo> rows, IntroStrings strings) {
  final rests = _closingRests(rows);
  if (rests == null) {
    return '';
  }
  return rests.length == 1
      ? rests.first == 0
            ? strings.noRestBetweenSets
            : strings.restBetweenSets(rests.first)
      : strings.restPerSetOnBar;
}

/// The side that starts, read from the comment of the first row
PlanSide? _firstOf(List<SetRowInfo> rows) => parseEntryComment(rows.first.config.comment).first;

/// `o lado esquerdo e … o lado direito`, in the order the sides happen
(String, String) _sidePair(IntroStrings strings, PlanSide? first) => switch (first) {
  PlanSide.left => (strings.leftSide, strings.rightSide),
  PlanSide.right => (strings.rightSide, strings.leftSide),
  _ => (strings.oneSide, strings.otherSide),
};

String _order(IntroStrings strings, PlanSide? first) => switch (first) {
  PlanSide.left => strings.leftFirstOrder,
  PlanSide.right => strings.rightFirstOrder,
  _ => strings.noFirstOrder,
};
