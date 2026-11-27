/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';

/// Texts of the rest of the exercise screen (RF-04), per
/// `lib/personal/l10n/README.md`.
abstract class RestStrings {
  factory RestStrings.of(BuildContext context) =>
      RestStrings.forLocale(Localizations.localeOf(context));

  factory RestStrings.forLocale(Locale locale) =>
      locale.languageCode == 'pt' ? const _RestStringsPt() : const _RestStringsEn();

  const RestStrings._();

  /// What the bar of a transition rest says.
  String get transitionLabel;

  /// Title of the notice that the rest is over.
  String get restEndedTitle;

  /// Name of the notification channel of the notices, as the system shows it.
  String get noticeChannelName;
}

class _RestStringsPt extends RestStrings {
  const _RestStringsPt() : super._();

  @override
  String get transitionLabel => 'Transição para o próximo exercício';

  @override
  String get restEndedTitle => 'Descanso terminado';

  @override
  String get noticeChannelName => 'Avisos do treino';
}

class _RestStringsEn extends RestStrings {
  const _RestStringsEn() : super._();

  @override
  String get transitionLabel => 'Transition to the next exercise';

  @override
  String get restEndedTitle => 'Rest ended';

  @override
  String get noticeChannelName => 'Workout notices';
}
