/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';

/// Texts of the execution timer of a set in seconds (RF-05), per
/// `lib/personal/l10n/README.md`.
abstract class ExerciseTimerStrings {
  factory ExerciseTimerStrings.of(BuildContext context) =>
      ExerciseTimerStrings.forLocale(Localizations.localeOf(context));

  factory ExerciseTimerStrings.forLocale(Locale locale) => locale.languageCode == 'pt'
      ? const _ExerciseTimerStringsPt()
      : const _ExerciseTimerStringsEn();

  const ExerciseTimerStrings._();

  /// Over the countdown of the five seconds before a side starts.
  String get getReady;

  /// Over the countdown of the five seconds between the two sides.
  String get switchSide;

  /// Which side is being counted, [side] of [total].
  String sideOf(int side, int total);

  /// Tooltip of the button that starts the timer.
  String get start;

  /// Tooltip of the button that stops the timer.
  String get stop;

  /// Title of the notice that the time is up.
  String get noticeTitle;
}

class _ExerciseTimerStringsPt extends ExerciseTimerStrings {
  const _ExerciseTimerStringsPt() : super._();

  @override
  String get getReady => 'Prepare-se';

  @override
  String get switchSide => 'Troque de lado';

  @override
  String sideOf(int side, int total) => 'Lado $side de $total';

  @override
  String get start => 'Iniciar a contagem';

  @override
  String get stop => 'Parar a contagem';

  @override
  String get noticeTitle => 'Tempo!';
}

class _ExerciseTimerStringsEn extends ExerciseTimerStrings {
  const _ExerciseTimerStringsEn() : super._();

  @override
  String get getReady => 'Get ready';

  @override
  String get switchSide => 'Switch sides';

  @override
  String sideOf(int side, int total) => 'Side $side of $total';

  @override
  String get start => 'Start the timer';

  @override
  String get stop => 'Stop the timer';

  @override
  String get noticeTitle => 'Time!';
}
