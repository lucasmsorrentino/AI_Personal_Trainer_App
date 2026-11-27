/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

/// Texts of the version of the day (RF-17), per `lib/personal/l10n/README.md`.
abstract class VersionStrings {
  factory VersionStrings.of(BuildContext context) => localized(
    context,
    pt: const _VersionStringsPt(),
    en: const _VersionStringsEn(),
  );

  const VersionStrings._();

  /// Section title on the start page of the gym mode.
  String get title;

  /// «Curta · 5 exercícios»
  String short(int exerciseCount);

  /// «Média · 5 exercícios»
  String medium(int exerciseCount);

  /// «Completa · 5 exercícios»
  String full(int exerciseCount);
}

class _VersionStringsPt extends VersionStrings {
  const _VersionStringsPt() : super._();

  @override
  String get title => 'Versão do treino';

  @override
  String short(int exerciseCount) => 'Curta · ${_exercises(exerciseCount)}';

  @override
  String medium(int exerciseCount) => 'Média · ${_exercises(exerciseCount)}';

  @override
  String full(int exerciseCount) => 'Completa · ${_exercises(exerciseCount)}';

  static String _exercises(int count) => count == 1 ? '1 exercício' : '$count exercícios';
}

class _VersionStringsEn extends VersionStrings {
  const _VersionStringsEn() : super._();

  @override
  String get title => 'Workout version';

  @override
  String short(int exerciseCount) => 'Short · ${_exercises(exerciseCount)}';

  @override
  String medium(int exerciseCount) => 'Medium · ${_exercises(exerciseCount)}';

  @override
  String full(int exerciseCount) => 'Full · ${_exercises(exerciseCount)}';

  static String _exercises(int count) => count == 1 ? '1 exercise' : '$count exercises';
}
