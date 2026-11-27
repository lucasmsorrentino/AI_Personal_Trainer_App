/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';

import 'package:wger/personal/l10n/personal_locale.dart';

/// Textos da sequência de treinos no painel e na tela da rotina.
abstract class SequenceStrings {
  factory SequenceStrings.of(BuildContext context) => localized(
    context,
    pt: const _SequenceStringsPt(),
    en: const _SequenceStringsEn(),
  );

  const SequenceStrings._();

  /// Marca do treino seguinte ao último feito.
  String get nextWorkout;

  /// Aviso depois do último treino da última volta.
  String get mesocycleOver;
}

class _SequenceStringsPt extends SequenceStrings {
  const _SequenceStringsPt() : super._();

  @override
  String get nextWorkout => 'Próximo treino';

  @override
  String get mesocycleOver =>
      'Mesociclo concluído: você fez todas as voltas. O próximo plano vem do Coach.';
}

class _SequenceStringsEn extends SequenceStrings {
  const _SequenceStringsEn() : super._();

  @override
  String get nextWorkout => 'Next workout';

  @override
  String get mesocycleOver =>
      'Mesocycle complete: you finished every turn. The next plan comes from the Coach.';
}
