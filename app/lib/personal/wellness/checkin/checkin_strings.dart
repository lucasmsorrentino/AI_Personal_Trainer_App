/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/l10n/personal_locale.dart';

/// Texts of the pre-workout check-in, in Portuguese and English. See
/// `lib/personal/l10n/README.md`.
abstract class CheckInStrings {
  factory CheckInStrings.of(BuildContext context) =>
      localized(context, pt: const _CheckInStringsPt(), en: const _CheckInStringsEn());

  const CheckInStrings._();

  String get title;
  String get sleep;
  String get sleepLow;
  String get sleepHigh;
  String get energy;
  String get energyLow;
  String get energyHigh;
  String get save;
  String get saveFailed;

  /// The summary under the title once saved. A null answer is left out; for
  /// [pains], null is not answered and 0 is no pain.
  String saved({int? sleep, int? energy, int? pains});
}

class _CheckInStringsPt extends CheckInStrings {
  const _CheckInStringsPt() : super._();

  @override
  String get title => 'Check-in (opcional)';

  @override
  String get sleep => 'Sono';

  @override
  String get sleepLow => 'péssimo';

  @override
  String get sleepHigh => 'ótimo';

  @override
  String get energy => 'Energia';

  @override
  String get energyLow => 'sem energia';

  @override
  String get energyHigh => 'cheio de energia';

  @override
  String get save => 'Salvar check-in';

  @override
  String get saveFailed => 'Não foi possível salvar o check-in.';

  @override
  String saved({int? sleep, int? energy, int? pains}) {
    final parts = [
      if (sleep != null) 'sono $sleep',
      if (energy != null) 'energia $energy',
      if (pains != null)
        if (pains == 0)
          'sem dor'
        else if (pains == 1)
          'com dor'
        else
          'com $pains dores',
    ];
    return 'Check-in salvo: ${parts.join(', ')}';
  }
}

class _CheckInStringsEn extends CheckInStrings {
  const _CheckInStringsEn() : super._();

  @override
  String get title => 'Check-in (optional)';

  @override
  String get sleep => 'Sleep';

  @override
  String get sleepLow => 'awful';

  @override
  String get sleepHigh => 'great';

  @override
  String get energy => 'Energy';

  @override
  String get energyLow => 'no energy';

  @override
  String get energyHigh => 'full of energy';

  @override
  String get save => 'Save check-in';

  @override
  String get saveFailed => 'Could not save the check-in.';

  @override
  String saved({int? sleep, int? energy, int? pains}) {
    final parts = [
      if (sleep != null) 'sleep $sleep',
      if (energy != null) 'energy $energy',
      if (pains != null)
        if (pains == 0)
          'no pain'
        else if (pains == 1)
          'pain'
        else
          '$pains pains',
    ];
    return 'Check-in saved: ${parts.join(', ')}';
  }
}
