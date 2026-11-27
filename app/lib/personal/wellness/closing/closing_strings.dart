/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

/// Texts of the closing of the workout, in Portuguese and English. See
/// `lib/personal/l10n/README.md`.
abstract class ClosingStrings {
  factory ClosingStrings.of(BuildContext context) =>
      localized(context, pt: const _ClosingStringsPt(), en: const _ClosingStringsEn());

  const ClosingStrings._();

  String get effort;
  String get effortLow;
  String get effortHigh;
  String get pains;
  String get saveFailed;
  String get tryAgain;
}

class _ClosingStringsPt extends ClosingStrings {
  const _ClosingStringsPt() : super._();

  @override
  String get effort => 'Esforço geral';

  @override
  String get effortLow => 'muito leve';

  @override
  String get effortHigh => 'máximo';

  @override
  String get pains => 'Dores depois do treino';

  @override
  String get saveFailed => 'Não deu para salvar o esforço e as dores. Tente de novo.';

  @override
  String get tryAgain => 'Tentar de novo';
}

class _ClosingStringsEn extends ClosingStrings {
  const _ClosingStringsEn() : super._();

  @override
  String get effort => 'Overall effort';

  @override
  String get effortLow => 'very light';

  @override
  String get effortHigh => 'maximum';

  @override
  String get pains => 'Pains after the workout';

  @override
  String get saveFailed => 'Could not save the effort and pains. Try again.';

  @override
  String get tryAgain => 'Try again';
}
