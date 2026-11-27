/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project/>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/features/routines/models/log.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

/// Os textos da carga em texto (RF-20), em português e inglês
/// (convenção de `lib/personal/l10n/README.md`).
abstract class TextLoadStrings {
  factory TextLoadStrings.of(BuildContext context) => localized(
    context,
    pt: const _TextLoadStringsPt(),
    en: const _TextLoadStringsEn(),
  );

  const TextLoadStrings._();

  /// A dica do campo da carga em texto.
  String get hint;

  /// O aviso do check com a carga em texto vazia.
  String get emptyLoad;

  /// O aviso do check com a carga em texto acima do teto.
  String get tooLongLoad;
}

class _TextLoadStringsPt extends TextLoadStrings {
  const _TextLoadStringsPt() : super._();

  @override
  String get hint => 'texto';

  @override
  String get emptyLoad => 'Escreva a carga ou troque a unidade.';

  @override
  String get tooLongLoad => 'A carga em texto tem no máximo ${Log.maxWeightTextChars} caracteres.';
}

class _TextLoadStringsEn extends TextLoadStrings {
  const _TextLoadStringsEn() : super._();

  @override
  String get hint => 'text';

  @override
  String get emptyLoad => 'Enter the load or change the unit.';

  @override
  String get tooLongLoad => 'The text load takes at most ${Log.maxWeightTextChars} characters.';
}
