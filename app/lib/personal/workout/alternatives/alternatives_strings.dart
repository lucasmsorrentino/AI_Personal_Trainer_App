/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

/// Os textos da troca de exercício (RF-18), em português e inglês
/// (convenção de `lib/personal/l10n/README.md`).
abstract class AlternativesStrings {
  factory AlternativesStrings.of(BuildContext context) => localized(
    context,
    pt: const _AlternativesStringsPt(),
    en: const _AlternativesStringsEn(),
  );

  const AlternativesStrings._();

  /// «Qual exercício você fez?»
  String get pageTitle;

  /// «No lugar de: Agachamento»
  String insteadOf(String name);

  /// «A troca vale só para este treino. O plano não muda.»
  String get scopeNote;

  /// «Trocado por Agachamento taça com halter.»
  String swappedFor(String name);

  /// «Desfazer»
  String get undo;

  /// The alternative is not in the local exercise database
  String get alternativeNotFound;

  /// Every set of the exercise is already logged
  String get allSetsLogged;

  /// «Agachamento taça é feito do mesmo jeito que Agachamento?»: the
  /// question of the search after the choice, [next] the exercise chosen and
  /// [original] the one of the plan
  String sameWayQuestion(String next, String original);

  /// «Sim, do mesmo jeito»
  String get sameWay;

  /// «Não, é diferente»
  String get differentWay;
}

class _AlternativesStringsPt extends AlternativesStrings {
  const _AlternativesStringsPt() : super._();

  @override
  String get pageTitle => 'Qual exercício você fez?';

  @override
  String insteadOf(String name) => 'No lugar de: $name';

  @override
  String get scopeNote => 'A troca vale só para este treino. O plano não muda.';

  @override
  String swappedFor(String name) => 'Trocado por $name.';

  @override
  String get undo => 'Desfazer';

  @override
  String get alternativeNotFound => 'Exercício alternativo não encontrado neste aparelho.';

  @override
  String get allSetsLogged => 'As séries deste exercício já foram registradas.';

  @override
  String sameWayQuestion(String next, String original) =>
      '$next é feito do mesmo jeito que $original?';

  @override
  String get sameWay => 'Sim, do mesmo jeito';

  @override
  String get differentWay => 'Não, é diferente';
}

class _AlternativesStringsEn extends AlternativesStrings {
  const _AlternativesStringsEn() : super._();

  @override
  String get pageTitle => 'Which exercise did you do?';

  @override
  String insteadOf(String name) => 'Instead of: $name';

  @override
  String get scopeNote => 'The swap only applies to this workout. The plan does not change.';

  @override
  String swappedFor(String name) => 'Swapped for $name.';

  @override
  String get undo => 'Undo';

  @override
  String get alternativeNotFound => 'Alternative exercise not found on this device.';

  @override
  String get allSetsLogged => 'The sets of this exercise are already logged.';

  @override
  String sameWayQuestion(String next, String original) =>
      'Is $next done the same way as $original?';

  @override
  String get sameWay => 'Yes, the same way';

  @override
  String get differentWay => 'No, it is different';
}
