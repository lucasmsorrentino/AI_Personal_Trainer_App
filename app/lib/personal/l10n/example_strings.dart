/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';

import 'package:wger/personal/l10n/personal_locale.dart';

/// Textos de exemplo da convenção de textos do código próprio — ver o
/// `README.md` desta pasta.
abstract class ExampleStrings {
  factory ExampleStrings.of(BuildContext context) => localized(
    context,
    pt: const _ExampleStringsPt(),
    en: const _ExampleStringsEn(),
  );

  const ExampleStrings._();

  /// Texto simples.
  String get welcome;

  /// Texto com parâmetro.
  String minutes(int n);
}

class _ExampleStringsPt extends ExampleStrings {
  const _ExampleStringsPt() : super._();

  @override
  String get welcome => 'Bem-vindo';

  @override
  String minutes(int n) => n == 1 ? '1 minuto' : '$n minutos';
}

class _ExampleStringsEn extends ExampleStrings {
  const _ExampleStringsEn() : super._();

  @override
  String get welcome => 'Welcome';

  @override
  String minutes(int n) => n == 1 ? '1 minute' : '$n minutes';
}
