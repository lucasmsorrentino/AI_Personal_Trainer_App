/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

import 'package:flutter/widgets.dart';
import 'package:wger/personal/l10n/personal_locale.dart';
import 'package:wger/personal/wellness/data/wellness_models.dart';

/// Texts of the pain field, in Portuguese and English. See
/// `lib/personal/l10n/README.md`.
abstract class PainStrings {
  factory PainStrings.of(BuildContext context) =>
      localized(context, pt: const _PainStringsPt(), en: const _PainStringsEn());

  const PainStrings._();

  String get notAnswered;
  String get noPain;
  String get withPain;
  String get intensity;
  String get region;
  String get side;
  String get note;
  String get addAnother;
  String get remove;

  String regionName(BodyRegion region);
  String sideName(BodySide side);
}

class _PainStringsPt extends PainStrings {
  const _PainStringsPt() : super._();

  @override
  String get notAnswered => 'Não respondido';

  @override
  String get noPain => 'Sem dor';

  @override
  String get withPain => 'Com dor';

  @override
  String get intensity => 'Intensidade';

  @override
  String get region => 'Onde';

  @override
  String get side => 'Lado';

  @override
  String get note => 'Observação (opcional)';

  @override
  String get addAnother => 'Adicionar outra dor';

  @override
  String get remove => 'Remover';

  @override
  String regionName(BodyRegion region) => switch (region) {
    BodyRegion.neck => 'Pescoço',
    BodyRegion.shoulder => 'Ombro',
    BodyRegion.elbow => 'Cotovelo',
    BodyRegion.wristHand => 'Punho ou mão',
    BodyRegion.thoracicSpine => 'Meio das costas',
    BodyRegion.lumbarSpine => 'Lombar',
    BodyRegion.hip => 'Quadril',
    BodyRegion.knee => 'Joelho',
    BodyRegion.ankleFoot => 'Tornozelo ou pé',
  };

  @override
  String sideName(BodySide side) => switch (side) {
    BodySide.left => 'Esquerdo',
    BodySide.right => 'Direito',
    BodySide.both => 'Os dois',
  };
}

class _PainStringsEn extends PainStrings {
  const _PainStringsEn() : super._();

  @override
  String get notAnswered => 'Not answered';

  @override
  String get noPain => 'No pain';

  @override
  String get withPain => 'With pain';

  @override
  String get intensity => 'Intensity';

  @override
  String get region => 'Where';

  @override
  String get side => 'Side';

  @override
  String get note => 'Note (optional)';

  @override
  String get addAnother => 'Add another pain';

  @override
  String get remove => 'Remove';

  @override
  String regionName(BodyRegion region) => switch (region) {
    BodyRegion.neck => 'Neck',
    BodyRegion.shoulder => 'Shoulder',
    BodyRegion.elbow => 'Elbow',
    BodyRegion.wristHand => 'Wrist or hand',
    BodyRegion.thoracicSpine => 'Mid back',
    BodyRegion.lumbarSpine => 'Lower back',
    BodyRegion.hip => 'Hip',
    BodyRegion.knee => 'Knee',
    BodyRegion.ankleFoot => 'Ankle or foot',
  };

  @override
  String sideName(BodySide side) => switch (side) {
    BodySide.left => 'Left',
    BodySide.right => 'Right',
    BodySide.both => 'Both',
  };
}
