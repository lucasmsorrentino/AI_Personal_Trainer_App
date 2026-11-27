/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/core/misc.dart';
import 'package:wger/personal/l10n/personal_locale.dart';
import 'package:wger/personal/plan_notes/implement.dart';
import 'package:wger/personal/plan_notes/plan_notes.dart';

/// Os textos da instrução do exercício por extenso e das explicações dele,
/// em português e inglês (convenção de `lib/personal/l10n/README.md`).
abstract class IntroStrings {
  factory IntroStrings.of(BuildContext context) => localized(
    context,
    pt: const _IntroStringsPt(),
    en: const _IntroStringsEn(),
  );

  /// The instruction is a pure function without a context: it picks the
  /// language itself.
  factory IntroStrings.byLanguage({required bool portuguese}) =>
      portuguese ? const _IntroStringsPt() : const _IntroStringsEn();

  const IntroStrings._();

  /// «série»/«séries» with the count, e.g. `3 séries`
  String sets(int n);

  /// `3 séries de 8 a 10 repetições.`
  String plainSets(int n, String target);

  /// `3 séries de 8 a 10 repetições, só com o lado esquerdo.`
  String plainSetsSingleSide(int n, String target, String side);

  /// `3 séries. O alvo de cada série está na linha dela.`
  String setsWithTargetPerRow(int n);

  /// `3 séries com cada lado.`
  String setsOnEachSide(int n);

  /// `2 séries.`
  String setsOnly(int n);

  /// `Em cada série, faça 8 a 10 repetições com o lado esquerdo e, logo em
  /// seguida, 8 a 10 com o lado direito.`
  String oneSideAfterOther(
    String firstTarget,
    String firstSide,
    String secondTarget,
    String secondSide,
  );

  /// `Em cada série, faça 10 a 12 repetições com o lado esquerdo e, logo em
  /// seguida, 10 a 12 com o lado direito: 20 a 24 repetições por série.`
  String bothSidesSameRow(
    String firstTarget,
    String firstSide,
    String secondTarget,
    String secondSide,
    String total,
  );

  /// `Em cada série, faça 8 a 10 repetições com cada lado, trocando de lado a
  /// cada repetição: esquerda, direita, esquerda, direita.`
  String alternating(String target, String order);

  /// `São 16 a 20 repetições por série, somando os dois lados.`
  String alternatingTotal(String total);

  /// `8 a 10`, or `10` when there is no range
  String range(num min, num? max);

  /// `8 a 10 repetições`, `20 a 30 segundos`…
  String target(num min, num? max, {required bool seconds});

  /// `o lado esquerdo`
  String get leftSide;

  /// `o lado direito`
  String get rightSide;

  /// `um lado`, when nobody starts
  String get oneSide;

  /// `o outro lado`
  String get otherSide;

  /// `esquerda, direita, esquerda, direita`
  String get leftFirstOrder;

  /// `direita, esquerda, direita, esquerda`
  String get rightFirstOrder;

  /// `uma de um lado, uma do outro`, when nobody starts
  String get noFirstOrder;

  /// `Entre um lado e o outro não há descanso.`
  String get noRestBetweenSides;

  /// `Entre as séries, descanse 90 segundos.`
  String restBetweenSets(num seconds);

  /// `Entre as séries não há descanso.`
  String get noRestBetweenSets;

  /// `O descanso de cada série aparece na barra, depois de marcar a série.`
  String get restPerSetOnBar;

  /// What the number of the load means with [implement], under the field of
  /// the load: `kg em cada halter`, `kg na barra, contando a barra`. [unit]
  /// is the load unit the row shows.
  String loadConvention(Implement implement, String unit);

  /// A [load] (`16 kg`) written with its [implement]: `2 halteres de 16 kg`,
  /// `1 halter de 16 kg`, `barra com 32 kg`. A dumbbell without a count says
  /// only the [load].
  String loadWithImplement(Implement implement, String load);

  /// The instruction says what the exercise is done with: `Faça com dois
  /// halteres.`, `Faça com a barra.`
  String implementSentence(Implement implement);

  /// The block of the session
  String blockLabel(PlanBlock block);

  /// «Explicações»
  String get explanations;

  /// «Superset A»
  String supersetLabel(String letter);

  /// «Superset: …», the fixed sentence of a screen with two exercises.
  /// [restAfterSecond] adds «O descanso vem depois do segundo.»; it is left
  /// out when there is no rest between the sets, which it would contradict
  String supersetSentence({required bool restAfterSecond});

  /// «Máquina ocupada? Troque por:»
  String get busyMachineLabel;

  /// «Fiz outro exercício»
  String get otherExercise;

  /// «Entra a partir da versão curta»
  String versionFrom(PlanVersion version);

  /// In place of the instruction, after a swap for [name] done another way
  /// than the exercise of the plan
  String noPlanTarget(String name);

  /// «Do plano, para Agachamento»: the title of what the explanations bring
  /// from the plan after a swap, [name] the exercise of the plan
  String fromPlanFor(String name);
}

String _num(num value) => formatNum(value).toString();

class _IntroStringsPt extends IntroStrings {
  const _IntroStringsPt() : super._();

  @override
  String sets(int n) => n == 1 ? '1 série' : '$n séries';

  @override
  String plainSets(int n, String target) => '${sets(n)} de $target.';

  @override
  String plainSetsSingleSide(int n, String target, String side) =>
      '${sets(n)} de $target, só com $side.';

  @override
  String setsWithTargetPerRow(int n) => '${sets(n)}. O alvo de cada série está na linha dela.';

  @override
  String setsOnEachSide(int n) => '${sets(n)} com cada lado.';

  @override
  String setsOnly(int n) => '${sets(n)}.';

  @override
  String oneSideAfterOther(
    String firstTarget,
    String firstSide,
    String secondTarget,
    String secondSide,
  ) =>
      'Em cada série, faça $firstTarget com $firstSide e, logo em seguida, '
      '$secondTarget com $secondSide.';

  @override
  String bothSidesSameRow(
    String firstTarget,
    String firstSide,
    String secondTarget,
    String secondSide,
    String total,
  ) =>
      'Em cada série, faça $firstTarget com $firstSide e, logo em seguida, '
      '$secondTarget com $secondSide: $total por série.';

  @override
  String alternating(String target, String order) =>
      'Em cada série, faça $target com cada lado, trocando de lado a cada '
      'repetição: $order.';

  @override
  String alternatingTotal(String total) => 'São $total por série, somando os dois lados.';

  @override
  String range(num min, num? max) =>
      max == null || max == min ? _num(min) : '${_num(min)} a ${_num(max)}';

  @override
  String target(num min, num? max, {required bool seconds}) =>
      '${range(min, max)} ${seconds ? 'segundos' : 'repetições'}';

  @override
  String get leftSide => 'o lado esquerdo';

  @override
  String get rightSide => 'o lado direito';

  @override
  String get oneSide => 'um lado';

  @override
  String get otherSide => 'o outro lado';

  @override
  String get leftFirstOrder => 'esquerda, direita, esquerda, direita';

  @override
  String get rightFirstOrder => 'direita, esquerda, direita, esquerda';

  @override
  String get noFirstOrder => 'uma de um lado, uma do outro';

  @override
  String get noRestBetweenSides => 'Entre um lado e o outro não há descanso.';

  @override
  String restBetweenSets(num seconds) => 'Entre as séries, descanse ${_num(seconds)} segundos.';

  @override
  String get noRestBetweenSets => 'Entre as séries não há descanso.';

  @override
  String get restPerSetOnBar =>
      'O descanso de cada série aparece na barra, depois de marcar a série.';

  @override
  String loadConvention(Implement implement, String unit) => switch (implement) {
    Implement.barbell => '$unit na barra, contando a barra',
    Implement.oneDumbbell || Implement.twoDumbbells || Implement.dumbbell => '$unit em cada halter',
    Implement.kettlebell => '$unit em cada kettlebell',
  };

  @override
  String loadWithImplement(Implement implement, String load) => switch (implement) {
    Implement.barbell => 'barra com $load',
    Implement.oneDumbbell => '1 halter de $load',
    Implement.twoDumbbells => '2 halteres de $load',
    Implement.kettlebell => 'kettlebell de $load',
    Implement.dumbbell => load,
  };

  @override
  String implementSentence(Implement implement) => switch (implement) {
    Implement.barbell => 'Faça com a barra.',
    Implement.oneDumbbell => 'Faça com um halter.',
    Implement.twoDumbbells => 'Faça com dois halteres.',
    Implement.kettlebell => 'Faça com kettlebell.',
    Implement.dumbbell => 'Faça com halteres.',
  };

  @override
  String blockLabel(PlanBlock block) => switch (block) {
    PlanBlock.prep => 'Preparo',
    PlanBlock.strength => 'Força',
    PlanBlock.unilateralStability => 'Unilateral e estabilidade',
    PlanBlock.prevention => 'Prevenção',
    PlanBlock.unknown => '',
  };

  @override
  String get explanations => 'Explicações';

  @override
  String supersetLabel(String letter) => 'Superset $letter';

  @override
  String supersetSentence({required bool restAfterSecond}) =>
      'Superset: em cada série, faça os dois exercícios em seguida, sem descanso entre '
      'eles.${restAfterSecond ? ' O descanso vem depois do segundo.' : ''}';

  @override
  String get busyMachineLabel => 'Máquina ocupada? Troque por:';

  @override
  String get otherExercise => 'Fiz outro exercício';

  @override
  String versionFrom(PlanVersion version) => switch (version) {
    PlanVersion.short => 'Entra a partir da versão curta',
    PlanVersion.medium => 'Entra a partir da versão média',
    PlanVersion.full => 'Entra a partir da versão completa',
  };

  @override
  String noPlanTarget(String name) =>
      'O plano não tem alvo para $name. Faça do jeito dele e, em cada série, escreva o que '
      'você fez antes de marcar.';

  @override
  String fromPlanFor(String name) => 'Do plano, para $name';
}

class _IntroStringsEn extends IntroStrings {
  const _IntroStringsEn() : super._();

  @override
  String sets(int n) => n == 1 ? '1 set' : '$n sets';

  @override
  String plainSets(int n, String target) => '${sets(n)} of $target.';

  @override
  String plainSetsSingleSide(int n, String target, String side) =>
      '${sets(n)} of $target, on the $side only.';

  @override
  String setsWithTargetPerRow(int n) => '${sets(n)}. The target of each set is on its row.';

  @override
  String setsOnEachSide(int n) => '${sets(n)} on each side.';

  @override
  String setsOnly(int n) => '${sets(n)}.';

  @override
  String oneSideAfterOther(
    String firstTarget,
    String firstSide,
    String secondTarget,
    String secondSide,
  ) =>
      'In each set, do $firstTarget with $firstSide and, right after, '
      '$secondTarget with $secondSide.';

  @override
  String bothSidesSameRow(
    String firstTarget,
    String firstSide,
    String secondTarget,
    String secondSide,
    String total,
  ) =>
      'In each set, do $firstTarget with $firstSide and, right after, '
      '$secondTarget with $secondSide: $total per set.';

  @override
  String alternating(String target, String order) =>
      'In each set, do $target with each side, switching sides on every rep: $order.';

  @override
  String alternatingTotal(String total) => 'That is $total per set, adding both sides.';

  @override
  String range(num min, num? max) =>
      max == null || max == min ? _num(min) : '${_num(min)} to ${_num(max)}';

  @override
  String target(num min, num? max, {required bool seconds}) =>
      '${range(min, max)} ${seconds ? 'seconds' : 'reps'}';

  @override
  String get leftSide => 'the left side';

  @override
  String get rightSide => 'the right side';

  @override
  String get oneSide => 'one side';

  @override
  String get otherSide => 'the other side';

  @override
  String get leftFirstOrder => 'left, right, left, right';

  @override
  String get rightFirstOrder => 'right, left, right, left';

  @override
  String get noFirstOrder => 'one of one side, one of the other';

  @override
  String get noRestBetweenSides => 'There is no rest between one side and the other.';

  @override
  String restBetweenSets(num seconds) => 'Between sets, rest ${_num(seconds)} seconds.';

  @override
  String get noRestBetweenSets => 'There is no rest between sets.';

  @override
  String get restPerSetOnBar =>
      'The rest of each set is shown on the bar, after you check the set.';

  @override
  String loadConvention(Implement implement, String unit) => switch (implement) {
    Implement.barbell => '$unit on the bar, counting the bar',
    Implement.oneDumbbell ||
    Implement.twoDumbbells ||
    Implement.dumbbell => '$unit in each dumbbell',
    Implement.kettlebell => '$unit in each kettlebell',
  };

  @override
  String loadWithImplement(Implement implement, String load) => switch (implement) {
    Implement.barbell => 'bar with $load',
    Implement.oneDumbbell => '1 dumbbell of $load',
    Implement.twoDumbbells => '2 dumbbells of $load',
    Implement.kettlebell => 'kettlebell of $load',
    Implement.dumbbell => load,
  };

  @override
  String implementSentence(Implement implement) => switch (implement) {
    Implement.barbell => 'Use the barbell.',
    Implement.oneDumbbell => 'Use one dumbbell.',
    Implement.twoDumbbells => 'Use two dumbbells.',
    Implement.kettlebell => 'Use a kettlebell.',
    Implement.dumbbell => 'Use dumbbells.',
  };

  @override
  String blockLabel(PlanBlock block) => switch (block) {
    PlanBlock.prep => 'Prep',
    PlanBlock.strength => 'Strength',
    PlanBlock.unilateralStability => 'Unilateral and stability',
    PlanBlock.prevention => 'Prevention',
    PlanBlock.unknown => '',
  };

  @override
  String get explanations => 'Explanations';

  @override
  String supersetLabel(String letter) => 'Superset $letter';

  @override
  String supersetSentence({required bool restAfterSecond}) =>
      'Superset: in each set, do both exercises in a row, with no rest between them.'
      '${restAfterSecond ? ' The rest comes after the second one.' : ''}';

  @override
  String get busyMachineLabel => 'Machine busy? Swap for:';

  @override
  String get otherExercise => 'I did another exercise';

  @override
  String versionFrom(PlanVersion version) => switch (version) {
    PlanVersion.short => 'Included from the short version on',
    PlanVersion.medium => 'Included from the medium version on',
    PlanVersion.full => 'Included from the full version on',
  };

  @override
  String noPlanTarget(String name) =>
      'The plan has no target for $name. Do it its own way and, in each set, write what you '
      'did before you check it.';

  @override
  String fromPlanFor(String name) => 'From the plan, for $name';
}
