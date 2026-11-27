/*
 * Personal fork of wger Workout Manager <https://github.com/wger-project>.
 *
 * Free software under the GNU Affero General Public License, version 3 or
 * (at your option) any later version. See the LICENSE file.
 */

/// Where a pain is, same list as the profile on the Coach service. [wire] is
/// the text stored in the measurement's `extra_data`.
enum BodyRegion {
  neck('pescoco'),
  shoulder('ombro'),
  elbow('cotovelo'),
  wristHand('punho_mao'),
  thoracicSpine('coluna_toracica'),
  lumbarSpine('coluna_lombar'),
  hip('quadril'),
  knee('joelho'),
  ankleFoot('tornozelo_pe');

  final String wire;
  const BodyRegion(this.wire);
}

/// Which side of the body a pain is on. [wire] is the stored text.
enum BodySide {
  left('esquerdo'),
  right('direito'),
  both('ambos');

  final String wire;
  const BodySide(this.wire);
}

/// One pain the person reported. [intensity] is 1 to 10 and [note] has at
/// most 100 characters; the repository refuses anything else.
class Pain {
  final int intensity;
  final BodyRegion region;
  final BodySide side;
  final String note;

  const Pain({
    required this.intensity,
    required this.region,
    required this.side,
    this.note = '',
  });
}

/// The pre-workout check-in (RF-07). A null field is "not answered"; a null
/// [pains] is "not answered" and an empty one is "no pain".
class CheckIn {
  final int? sleep;
  final int? energy;
  final List<Pain>? pains;

  const CheckIn({this.sleep, this.energy, this.pains});
}

/// The closing of the session (RF-08). See [CheckIn] for the null rules.
class Closing {
  final int? effort;
  final List<Pain>? pains;

  const Closing({this.effort, this.pains});
}
