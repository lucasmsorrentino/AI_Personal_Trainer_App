/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

/// Textos do resultado de uma tentativa de login, em português e em inglês.
/// Ver o `README.md` desta pasta.
abstract class LoginFeedbackStrings {
  factory LoginFeedbackStrings.of(BuildContext context) => localized(
    context,
    pt: const _LoginFeedbackStringsPt(),
    en: const _LoginFeedbackStringsEn(),
  );

  const LoginFeedbackStrings._();

  /// O servidor recusou o usuário ou a senha (resposta 400 do login).
  String get wrongCredentials;

  /// O servidor bloqueou o login depois de muitas tentativas erradas
  /// (resposta 429). Os 30 minutos são fixos: o app não tem como ler a
  /// espera que o servidor usa.
  String get lockedOut;

  /// A tentativa de número [number], contado desde que a tela de login abriu,
  /// e a hora [time] em que ela foi feita, no fuso do aparelho (HH:MM:SS).
  String attemptAt(int number, DateTime time);
}

/// `HH:MM:SS` de [time] no fuso do aparelho.
String _hoursMinutesSeconds(DateTime time) {
  final local = time.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(local.hour)}:${two(local.minute)}:${two(local.second)}';
}

class _LoginFeedbackStringsPt extends LoginFeedbackStrings {
  const _LoginFeedbackStringsPt() : super._();

  @override
  String get wrongCredentials => 'Usuário ou senha incorretos.';

  @override
  String get lockedOut =>
      'O servidor bloqueou o login depois de muitas tentativas erradas. '
      'Espere 30 minutos antes de tentar de novo.';

  @override
  String attemptAt(int number, DateTime time) =>
      'Tentativa $number · ${_hoursMinutesSeconds(time)}';
}

class _LoginFeedbackStringsEn extends LoginFeedbackStrings {
  const _LoginFeedbackStringsEn() : super._();

  @override
  String get wrongCredentials => 'Wrong username or password.';

  @override
  String get lockedOut =>
      'The server blocked login after too many wrong attempts. '
      'Wait 30 minutes before trying again.';

  @override
  String attemptAt(int number, DateTime time) => 'Attempt $number · ${_hoursMinutesSeconds(time)}';
}
